import asyncio

from fastapi.testclient import TestClient

import app.api.agent as agent_api


def auth(token):
    return {"Authorization": f"Bearer {token}"}


def test_agent_requires_authentication(client: TestClient):
    response = client.post("/api/agent/chat", json={"message": "Find vegetarian food"})
    assert response.status_code == 401


def test_agent_mcp_unavailable_is_safe(client: TestClient, monkeypatch):
    signup = client.post("/api/auth/signup", json={
        "name": "Agent Tester", "email": "agent@example.com", "password": "password123",
    })

    async def unavailable(_):
        raise agent_api.MCPUnavailable("offline")

    monkeypatch.setattr(agent_api, "discover_mcp_tools", unavailable)
    response = client.post(
        "/api/agent/chat",
        headers=auth(signup.json()["token"]),
        json={"message": "Find vegetarian food"},
    )
    assert response.status_code == 503
    assert "MCP" in response.json()["detail"]


def test_agent_mocked_tool_loop(client: TestClient, monkeypatch):
    signup = client.post("/api/auth/signup", json={
        "name": "Agent Tester", "email": "agent-loop@example.com", "password": "password123",
    })
    token = signup.json()["token"]
    tool_names = ["search_restaurants", "get_menu", "add_to_cart", "view_cart", "preview_order",
                  "place_order", "track_order", "cancel_order", "update_cart_item", "remove_cart_item"]

    async def discover(_):
        return [{"type": "function", "function": {"name": name, "description": name, "parameters": {"type": "object"}}}
                for name in tool_names]

    calls = []

    async def llm(messages, tools):
        if not calls:
            calls.append("search")
            return {"content": None, "tool_calls": [{
                "id": "call-1",
                "function": {"name": "search_restaurants", "arguments": '{"city":"Bengaluru"}'},
            }]}
        return {"content": "I found the real restaurant results.", "tool_calls": []}

    async def invoke(_, name, arguments):
        return [{"id": "R001", "name": "Real restaurant"}]

    monkeypatch.setattr(agent_api, "discover_mcp_tools", discover)
    monkeypatch.setattr(agent_api, "llm_chat", llm)
    monkeypatch.setattr(agent_api, "invoke_mcp_tool", invoke)

    response = client.post(
        "/api/agent/chat",
        headers=auth(token),
        json={"message": "Find vegetarian food"},
    )
    assert response.status_code == 200
    assert response.json()["conversation_id"]
    assert response.json()["tool_trace"][0]["tool"] == "search_restaurants"


def test_eight_mcp_tools_still_registered():
    from app.mcp_server.server import mcp

    async def names():
        return [tool.name for tool in await mcp.list_tools()]

    names = asyncio.run(names())
    assert set(names) >= {
        "search_restaurants", "get_menu", "add_to_cart", "view_cart",
        "preview_order", "place_order", "track_order", "cancel_order",
    }
