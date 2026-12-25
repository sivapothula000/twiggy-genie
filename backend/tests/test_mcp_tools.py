import asyncio

from app.mcp_server.server import mcp


def test_eight_mcp_tools_are_registered():
    async def names():
        tools = await mcp.list_tools()
        return [tool.name for tool in tools]

    assert set(asyncio.run(names())) >= {
        "search_restaurants",
        "get_menu",
        "add_to_cart",
        "view_cart",
        "preview_order",
        "place_order",
        "track_order",
        "cancel_order",
    }
