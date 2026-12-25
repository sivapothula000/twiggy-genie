import json
from typing import Any

import httpx
from fastapi import HTTPException
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

from app.core.config import settings


class MCPUnavailable(RuntimeError):
    pass


def mcp_tool_to_openai(tool) -> dict:
    return {
        "type": "function",
        "function": {
            "name": tool.name,
            "description": tool.description or "",
            "parameters": tool.inputSchema,
        },
    }


def parse_mcp_text(result) -> Any:
    if result.isError:
        text = "\n".join(getattr(item, "text", str(item)) for item in result.content)
        raise RuntimeError(text)
    if not result.content:
        return {}
    text_items = [getattr(item, "text", None) for item in result.content]
    text_items = [item for item in text_items if item is not None]
    if len(text_items) == 1:
        try:
            return json.loads(text_items[0])
        except json.JSONDecodeError:
            return text_items[0]
    return [text_items]


async def discover_mcp_tools(token: str):
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json, text/event-stream",
    }
    async with httpx.AsyncClient(headers=headers, timeout=10) as client:
        try:
            async with streamable_http_client(settings.mcp_url, http_client=client) as (read, write, _):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    tools = await session.list_tools()
                    return [mcp_tool_to_openai(tool) for tool in tools.tools]
        except Exception as exc:
            raise MCPUnavailable(str(exc)) from exc


async def invoke_mcp_tool(token: str, name: str, arguments: dict):
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json, text/event-stream",
    }
    async with httpx.AsyncClient(headers=headers, timeout=15) as client:
        try:
            async with streamable_http_client(settings.mcp_url, http_client=client) as (read, write, _):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    result = await session.call_tool(name, arguments)
                    return parse_mcp_text(result)
        except MCPUnavailable:
            raise
        except BaseException as exc:
            if isinstance(exc, BaseExceptionGroup):
                leaves = []
                for leaf in exc.exceptions:
                    leaves.append(str(leaf))
                detail = "; ".join(leaves) or "MCP TaskGroup failed"
            else:
                detail = str(exc)
            raise MCPUnavailable(detail) from exc


async def llm_chat(messages: list[dict], tools: list[dict]) -> dict:
    if not settings.llm_api_key:
        raise HTTPException(status_code=503, detail="LLM_API_KEY is not configured")
    url = f"{settings.llm_base_url.rstrip('/')}/chat/completions"
    headers = {
        "Authorization": f"Bearer {settings.llm_api_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": settings.llm_model,
        "messages": messages,
        "tools": tools,
        "tool_choice": "auto",
        "max_tokens": 1024,
    }
    async with httpx.AsyncClient(timeout=30) as client:
        try:
            response = await client.post(url, headers=headers, json=payload)
            response.raise_for_status()
            return response.json()["choices"][0]["message"]
        except httpx.HTTPStatusError as exc:
            provider_code = None
            provider_message = "Provider request failed"
            try:
                body = exc.response.json()
                error = body.get("error", {})
                provider_code = error.get("code") if isinstance(error, dict) else None
                provider_message = error.get("message") if isinstance(error, dict) and error.get("message") else provider_message
            except Exception:
                pass
            detail = f"LLM provider returned {exc.response.status_code}"
            if provider_code:
                detail += f" ({provider_code})"
            raise HTTPException(status_code=502, detail=detail)
        except Exception as exc:
            raise HTTPException(status_code=502, detail=f"LLM provider unavailable: {exc}") from exc
