from fastapi import HTTPException
from threading import RLock
from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError

from app.api.commerce import (
    CartAddRequest,
    CartQuantityRequest,
    PlaceRequest,
    add_cart_item,
    get_cart,
    cancel_order,
    get_cart_api,
    get_order,
    place_order,
    preview_order,
    restaurant_menu,
    search_restaurants,
)
from app.database import SessionLocal
from app.mcp_server.dependencies import current_mcp_user
from app.models.models import Dish, Restaurant
from app.services.safety import validate_dish_for_user
from mcp.server.transport_security import TransportSecuritySettings


mcp = FastMCP(
    "Twiggy Genie",
    instructions="Use preview_order before place_order. All tools require a valid Bearer token.",
    streamable_http_path="/",
    stateless_http=True,
    transport_security=TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=[
            "localhost",
            "localhost:*",
            "127.0.0.1",
            "127.0.0.1:*",
            "twiggy-genie-api-eg0v.onrender.com",
            "twiggy-genie-api-eg0v.onrender.com:*",
        ],
        allowed_origins=[
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "http://localhost:5174",
            "http://127.0.0.1:5174",
            "https://twiggy-genie-lovat-two.vercel.app",
        ],
    ),
)

mutation_lock = RLock()


def session_for_tool():
    return SessionLocal()


def tool_error(exc: Exception):
    if isinstance(exc, HTTPException):
        raise ToolError(exc.detail)
    raise ToolError(str(exc))


@mcp.tool(
    name="search_restaurants",
    description="Search real restaurants. Optional customer coordinates come from the authenticated profile.",
)
def search_restaurants_tool(
    city: str,
    cuisine: str | None = None,
    minimum_rating: float | None = None,
    price_band: int | None = None,
    vegetarian_only: bool | None = None,
    maximum_eta_minutes: int | None = None,
):
    db = session_for_tool()
    try:
        user = current_mcp_user(db)
        profile = user.profile
        lat = profile.delivery_latitude if profile else None
        lng = profile.delivery_longitude if profile else None
        return search_restaurants(
            city=city, cuisine=cuisine, min_rating=minimum_rating, price_band=price_band,
            vegetarian=vegetarian_only, max_eta=maximum_eta_minutes,
            delivery_lat=lat, delivery_lng=lng, db=db,
        )
    except Exception as exc:
        tool_error(exc)
    finally:
        db.close()


@mcp.tool(
    name="get_menu",
    description="Get actual dishes for a restaurant, optionally filtered.",
)
def get_menu_tool(
    restaurant_id: str,
    vegetarian: bool | None = None,
    jain_friendly: bool | None = None,
    spice_level: int | None = None,
    allergens: list[str] | None = None,
    maximum_price: float | None = None,
):
    db = session_for_tool()
    try:
        current_mcp_user(db)
        return restaurant_menu(
            restaurant_id=restaurant_id, vegetarian=vegetarian, jain_friendly=jain_friendly,
            spice_level=spice_level, allergens=allergens or [], max_price=maximum_price, db=db,
        )
    except Exception as exc:
        tool_error(exc)
    finally:
        db.close()


@mcp.tool(
    name="add_to_cart",
    description="Increment a real database dish quantity in the authenticated user's cart. quantity is an increment, not an absolute final quantity. Use update_cart_item for an absolute final quantity.",
)
def add_to_cart_tool(dish_id: str, quantity: int = 1):
    with mutation_lock:
        db = session_for_tool()
        try:
            user = current_mcp_user(db)
            return add_cart_item(CartAddRequest(dish_id=dish_id, quantity=quantity), db=db, user=user)
        except Exception as exc:
            tool_error(exc)
        finally:
            db.close()


@mcp.tool(
    name="update_cart_item",
    description="Set an existing authenticated-user cart item's absolute final quantity. Read view_cart first and use the exact dish_id.",
)
def update_cart_item_tool(dish_id: str, quantity: int):
    if quantity < 1:
        raise ToolError("quantity must be at least 1")
    with mutation_lock:
        db = session_for_tool()
        try:
            user = current_mcp_user(db)
            cart = get_cart(db, user)
            item = next((entry for entry in cart.items if entry.dish_id == dish_id), None)
            if item is None:
                raise HTTPException(status_code=404, detail="Dish is not in the authenticated user's cart")
            dish = db.get(Dish, dish_id)
            if dish is None:
                raise HTTPException(status_code=404, detail="Dish not found")
            restaurant = db.get(Restaurant, dish.restaurant_id)
            if restaurant is None or not restaurant.is_open:
                raise HTTPException(status_code=400, detail="Restaurant is closed")
            validate_dish_for_user(dish, user.profile)
            item.quantity = quantity
            db.commit()
            db.refresh(cart)
            return get_cart_api(db=db, user=user)
        except Exception as exc:
            tool_error(exc)
        finally:
            db.close()


@mcp.tool(
    name="remove_cart_item",
    description="Remove an exact dish_id from the authenticated user's cart. Read view_cart first.",
)
def remove_cart_item_tool(dish_id: str):
    with mutation_lock:
        db = session_for_tool()
        try:
            user = current_mcp_user(db)
            cart = get_cart(db, user)
            item = next((entry for entry in cart.items if entry.dish_id == dish_id), None)
            if item is None:
                raise HTTPException(status_code=404, detail="Dish is not in the authenticated user's cart")
            db.delete(item)
            db.commit()
            db.refresh(cart)
            return get_cart_api(db=db, user=user)
        except Exception as exc:
            tool_error(exc)
        finally:
            db.close()


@mcp.tool(name="view_cart", description="View the authenticated user's cart and actual selected-cart ETA.")
def view_cart_tool():
    db = session_for_tool()
    try:
        user = current_mcp_user(db)
        cart = get_cart_api(db=db, user=user)
        for item in cart.get("items", []):
            dish = db.get(Dish, item.get("dish_id"))
            item["dish_name"] = dish.name if dish else None
            item["veg_type"] = dish.veg_type if dish else None
            item["jain_friendly"] = dish.jain_friendly if dish else None
        return cart
    except Exception as exc:
        tool_error(exc)
    finally:
        db.close()


@mcp.tool(
    name="preview_order",
    description="Validate the actual cart and create an expiring confirmation ID. Call this before place_order.",
)
def preview_order_tool():
    db = session_for_tool()
    try:
        user = current_mcp_user(db)
        return preview_order(db=db, user=user)
    except Exception as exc:
        tool_error(exc)
    finally:
        db.close()


@mcp.tool(
    name="place_order",
    description="Place an order only with a valid preview_order confirmation_id. high_value_confirmed is required for totals above ₹2000.",
)
def place_order_tool(confirmation_id: str, high_value_confirmed: bool = False):
    db = session_for_tool()
    try:
        user = current_mcp_user(db)
        return place_order(
            PlaceRequest(confirmation_id=confirmation_id, high_value_confirmed=high_value_confirmed),
            db=db, user=user,
        )
    except Exception as exc:
        tool_error(exc)
    finally:
        db.close()


@mcp.tool(name="track_order", description="Track an order only if it belongs to the authenticated user.")
def track_order_tool(order_id: int):
    db = session_for_tool()
    try:
        user = current_mcp_user(db)
        return get_order(order_id=order_id, db=db, user=user)
    except Exception as exc:
        tool_error(exc)
    finally:
        db.close()


@mcp.tool(name="cancel_order", description="Cancel an owned order if its lifecycle status permits cancellation.")
def cancel_order_tool(order_id: int):
    db = session_for_tool()
    try:
        user = current_mcp_user(db)
        return cancel_order(order_id=order_id, db=db, user=user)
    except Exception as exc:
        tool_error(exc)
    finally:
        db.close()


mcp_http_app = mcp.streamable_http_app()
