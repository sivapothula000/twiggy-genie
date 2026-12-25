import json
import re
import uuid
import asyncio
from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.database import get_db
from app.models.models import AgentConversation, User
from app.services.agent import MCPUnavailable, discover_mcp_tools, invoke_mcp_tool, llm_chat


router = APIRouter()
ALLOWED_APPROVAL = re.compile(r"\b(approve|confirmed|yes|place it|go ahead)\b", re.I)


class AgentChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    conversation_id: str | None = Field(default=None, max_length=100)


def get_conversation(db: Session, user: User, conversation_id: str | None):
    if conversation_id:
        conversation = db.query(AgentConversation).filter(
            AgentConversation.conversation_id == conversation_id,
            AgentConversation.user_id == user.id,
        ).first()
        if conversation:
            return conversation
    conversation = AgentConversation(
        user_id=user.id,
        conversation_id=uuid.uuid4().hex,
        history=[],
    )
    db.add(conversation)
    db.commit()
    db.refresh(conversation)
    return conversation


@router.post("/api/agent/chat")
async def agent_chat(
    payload: AgentChatRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    authorization = request.headers.get("authorization")
    token = authorization.split(" ", 1)[1] if authorization and authorization.lower().startswith("bearer ") else None
    if not token:
        raise HTTPException(status_code=401, detail="Bearer token required")

    conversation = get_conversation(db, user, payload.conversation_id)
    history = list(conversation.history or [])
    history.append({"role": "user", "content": payload.message})

    try:
        openai_tools = await discover_mcp_tools(token)
    except MCPUnavailable as exc:
        raise HTTPException(status_code=503, detail=f"MCP service unavailable: {exc}") from exc

    allowed = {tool["function"]["name"] for tool in openai_tools}
    required = {"search_restaurants", "get_menu", "add_to_cart", "view_cart", "preview_order",
                "place_order", "track_order", "cancel_order"}
    if not required.issubset(allowed):
        raise HTTPException(status_code=503, detail="MCP server did not expose all required tools")

    system = {
        "role": "system",
        "content": (
            "You are Twiggy Genie, a food-ordering assistant. Use MCP tools for real data and actions. "
            "Never invent tool results or prices. Ask a clarification for ambiguous requests. "
            "Never invent dish IDs: use only IDs returned by get_menu or view_cart. "
            "Before changing a cart quantity, call view_cart and use the exact returned dish_id and item quantity. "
            "'Make it N' means set final quantity to N; 'add N more' means add N to the current quantity. "
            "Use update_cart_item(dish_id, quantity) for an absolute final quantity. "
            "add_to_cart(dish_id, quantity) only increments; use remove_cart_item(dish_id) to remove. "
            "Before place_order, preview_order must have been called and the user must explicitly approve. "
            "Do not accept or invent user IDs; authentication is already enforced."
        ),
    }
    messages = [system] + history[-20:]
    trace = []
    final_content = ""
    tool_budget = 8
    tool_invocations = 0
    mutation_lock = asyncio.Lock()
    seen_mutations = set()

    for _ in range(6):
        assistant = await llm_chat(messages, openai_tools)
        tool_calls = assistant.get("tool_calls") or []
        if not tool_calls:
            final_content = assistant.get("content") or ""
            break

        assistant_message = {
            "role": "assistant",
            "content": assistant.get("content"),
            "tool_calls": tool_calls,
        }
        if assistant.get("extra_content"):
            assistant_message["extra_content"] = assistant["extra_content"]
        messages.append(assistant_message)
        for call in tool_calls:
            name = call.get("function", {}).get("name")
            raw_arguments = call.get("function", {}).get("arguments", "{}")
            try:
                arguments = json.loads(raw_arguments) if isinstance(raw_arguments, str) else raw_arguments
            except json.JSONDecodeError:
                trace.append({"tool": name, "arguments": raw_arguments, "error": "Malformed tool arguments"})
                messages.append({"role": "tool", "tool_call_id": call.get("id"), "content": "Malformed tool arguments"})
                continue

            if name not in required:
                trace.append({"tool": name, "arguments": arguments, "error": "Unknown MCP tool"})
                messages.append({"role": "tool", "tool_call_id": call.get("id"), "content": "Unknown MCP tool"})
                continue

            if name == "place_order":
                confirmation = arguments.get("confirmation_id")
                if not conversation.pending_confirmation_id or confirmation != conversation.pending_confirmation_id:
                    trace.append({"tool": name, "arguments": arguments, "error": "Preview and explicit approval required"})
                    messages.append({"role": "tool", "tool_call_id": call.get("id"), "content": "Preview and explicit approval required"})
                    continue
                if not ALLOWED_APPROVAL.search(payload.message):
                    trace.append({"tool": name, "arguments": arguments, "error": "Explicit approval required"})
                    messages.append({"role": "tool", "tool_call_id": call.get("id"), "content": "Explicit approval required"})
                    continue

            mutating = name in ("add_to_cart", "update_cart_item", "remove_cart_item", "place_order", "cancel_order")
            mutation_key = (name, json.dumps(arguments, sort_keys=True, default=str))
            if mutating and mutation_key in seen_mutations:
                trace.append({"tool": name, "arguments": arguments, "error": "Duplicate mutation suppressed"})
                messages.append({"role": "tool", "tool_call_id": call.get("id"), "content": "Duplicate mutation suppressed"})
                continue
            if mutating:
                seen_mutations.add(mutation_key)

            if mutating:
                await mutation_lock.acquire()

            if tool_invocations >= tool_budget:
                trace.append({"tool": name, "arguments": arguments, "error": "Tool budget exhausted"})
                messages.append({"role": "tool", "tool_call_id": call.get("id"), "content": "Tool budget exhausted"})
                if mutating:
                    mutation_lock.release()
                continue

            if name == "add_to_cart" and isinstance(arguments.get("dish_id"), str):
                arguments["dish_id"] = arguments["dish_id"].strip()
                if not arguments["dish_id"]:
                    trace.append({"tool": name, "arguments": arguments, "error": "dish_id is required"})
                    messages.append({"role": "tool", "tool_call_id": call.get("id"), "content": "dish_id is required"})
                    mutation_lock.release()
                    continue

            tool_invocations += 1
            try:
                result = await invoke_mcp_tool(token, name, arguments)
            except Exception as exc:
                error = str(exc)
                trace.append({"tool": name, "arguments": arguments, "error": error})
                messages.append({"role": "tool", "tool_call_id": call.get("id"), "content": f"Tool error: {error}"})
            else:
                trace.append({"tool": name, "arguments": arguments, "result": result})
                messages.append({"role": "tool", "tool_call_id": call.get("id"), "content": json.dumps(result, default=str)})
                if name == "preview_order" and isinstance(result, dict):
                    conversation.pending_confirmation_id = result.get("confirmation_id")
                    db.commit()
            finally:
                if mutating:
                    mutation_lock.release()

    else:
        final_content = "I reached the tool-calling limit before completing the request."

    history.append({"role": "assistant", "content": final_content})
    conversation.history = history[-20:]
    db.commit()
    return {
        "conversation_id": conversation.conversation_id,
        "message": final_content,
        "tool_trace": trace,
        "pending_confirmation_id": conversation.pending_confirmation_id,
    }
