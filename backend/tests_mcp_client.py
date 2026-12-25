import asyncio
import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client


async def main():
    async with httpx.AsyncClient() as rest:
        response = await rest.post(
            "http://127.0.0.1:8000/api/eval/token",
            json={"diet": "veg", "allergens": [], "city": "Bengaluru", "budget": 500},
        )
        response.raise_for_status()
        token = response.json()["token"]
        await rest.put(
            "http://127.0.0.1:8000/api/profile",
            headers={"Authorization": f"Bearer {token}"},
            json={"delivery_latitude": 12.9716, "delivery_longitude": 77.5946},
        )

    http = httpx.AsyncClient(headers={
        "Authorization": f"Bearer {token}",
        "Accept": "application/json, text/event-stream",
    })
    async with streamable_http_client("http://127.0.0.1:8000/mcp/", http_client=http) as (read, write, _):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools = await session.list_tools()
            print([tool.name for tool in tools.tools])
            result = await session.call_tool("search_restaurants", {"city": "Bengaluru"})
            print("search_restaurants", len(result.content))
            result = await session.call_tool("get_menu", {"restaurant_id": "R001"})
            print("get_menu", len(result.content))
            result = await session.call_tool("add_to_cart", {"dish_id": "D0001", "quantity": 1})
            print("add_to_cart", result.isError)
            result = await session.call_tool("view_cart", {})
            print("view_cart", result.isError)
            preview = await session.call_tool("preview_order", {})
            print("preview_order", preview.isError)
            confirmation_text = preview.content[0].text
            import json
            confirmation = json.loads(confirmation_text)
            placed = await session.call_tool("place_order", {
                "confirmation_id": confirmation["confirmation_id"],
                "high_value_confirmed": False,
            })
            print("place_order", placed.isError)
            placed_data = json.loads(placed.content[0].text)
            tracked = await session.call_tool("track_order", {"order_id": placed_data["order_id"]})
            print("track_order", tracked.isError)
            cancelled = await session.call_tool("cancel_order", {"order_id": placed_data["order_id"]})
            print("cancel_order", cancelled.isError)


if __name__ == "__main__":
    asyncio.run(main())
