import json
import logging
import re
import traceback
from typing import Any

import httpx
from fastapi import HTTPException
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

from app.core.config import settings


class MCPUnavailable(RuntimeError):
    pass


logger = logging.getLogger("twiggy.mcp")

SENSITIVE_PATTERNS = (
    (re.compile(r"(?i)(authorization\s*[:=]\s*bearer\s+)[^\s,\]\)}]+"), r"\1<redacted>"),
    (re.compile(r"(?i)(bearer\s+)[A-Za-z0-9._~+/=-]+"), r"\1<redacted>"),
    (re.compile(r"(?i)(api[_-]?key|token|password|secret)\s*[:=]\s*[^\s,\]\)}]+"), r"\1=<redacted>"),
    (re.compile(r"(?i)(postgres(?:ql)?(?:\+[^:]*)?://)[^@\s]+@[^\s]+"), r"\1<redacted>@<redacted>"),
)


def sanitize_mcp_diagnostic(message: Any) -> str:
    sanitized = str(message or "")
    for pattern, replacement in SENSITIVE_PATTERNS:
        sanitized = pattern.sub(replacement, sanitized)
    return sanitized[:1000]


def flatten_exception_group(exc: BaseException) -> list[BaseException]:
    if isinstance(exc, BaseExceptionGroup):
        leaves = []
        for child in exc.exceptions:
            leaves.extend(flatten_exception_group(child))
        return leaves or [exc]
    return [exc]


def log_mcp_exception(operation: str, exc: BaseException) -> list[str]:
    leaves = flatten_exception_group(exc)
    diagnostics = []
    for index, leaf in enumerate(leaves, start=1):
        message = sanitize_mcp_diagnostic(leaf)
        diagnostics.append(f"{type(leaf).__name__}: {message}")
        traceback_text = sanitize_mcp_diagnostic(
            "".join(traceback.format_exception(type(leaf), leaf, leaf.__traceback__))
        )
        logger.error(
            "MCP %s exception leaf %d type=%s message=%s traceback=%s",
            operation,
            index,
            type(leaf).__name__,
            message,
            traceback_text,
        )
    return diagnostics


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
    logger.info("MCP tool discovery starting url=%s", sanitize_mcp_diagnostic(settings.mcp_url))
    async with httpx.AsyncClient(headers=headers, timeout=10) as client:
        try:
            async with streamable_http_client(settings.mcp_url, http_client=client) as (read, write, _):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    tools = await session.list_tools()
                    logger.info("MCP tool discovery succeeded count=%d", len(tools.tools))
                    return [mcp_tool_to_openai(tool) for tool in tools.tools]
        except BaseException as exc:
            log_mcp_exception("tool discovery", exc)
            raise MCPUnavailable("MCP service unavailable") from exc


async def invoke_mcp_tool(token: str, name: str, arguments: dict):
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json, text/event-stream",
    }
    logger.info("MCP tool invocation starting tool=%s", name)
    async with httpx.AsyncClient(headers=headers, timeout=15) as client:
        try:
            async with streamable_http_client(settings.mcp_url, http_client=client) as (read, write, _):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    result = await session.call_tool(name, arguments)
                    logger.info("MCP tool invocation completed tool=%s is_error=%s", name, result.isError)
                    return parse_mcp_text(result)
        except MCPUnavailable:
            raise
        except BaseException as exc:
            log_mcp_exception(f"tool invocation ({name})", exc)
            raise MCPUnavailable("MCP tool execution failed") from exc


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
