import hashlib
import json
import uuid
from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.database import get_db
from app.models.models import (
    Cart, CartItem, Dish, Order, OrderConfirmation, OrderItem,
    OrderStatusHistory, Restaurant, User,
)
from app.services.delivery import calculate_eta, calculate_order_preparation_minutes
from app.services.safety import validate_dish_for_user
from statistics import median
from app.core.config import settings


router = APIRouter()


class CartAddRequest(BaseModel):
    dish_id: str
    quantity: int = Field(default=1, ge=1, le=100)


class CartQuantityRequest(BaseModel):
    quantity: int = Field(ge=1, le=100)


class PlaceRequest(BaseModel):
    confirmation_id: str
    high_value_confirmed: bool = False


def get_cart(db: Session, user: User) -> Cart:
    cart = db.query(Cart).filter(Cart.user_id == user.id).order_by(Cart.id).first()
    if cart is None:
        cart = Cart(user_id=user.id)
        db.add(cart)
        db.commit()
        db.refresh(cart)
    return cart


def cart_snapshot(cart: Cart):
    return [{"dish_id": item.dish_id, "quantity": item.quantity} for item in sorted(cart.items, key=lambda i: i.dish_id)]


def fingerprint(snapshot):
    return hashlib.sha256(json.dumps(snapshot, sort_keys=True).encode()).hexdigest()


def get_profile(user: User):
    if user.profile is None:
        raise HTTPException(status_code=400, detail="User profile is required")
    return user.profile


def validate_cart(db: Session, user: User):
    cart = get_cart(db, user)
    if not cart.items:
        raise HTTPException(status_code=400, detail="Cart is empty")
    snapshot = cart_snapshot(cart)
    restaurants = set()
    total = 0.0
    profile = get_profile(user)
    validated = []
    for item in cart.items:
        dish = db.get(Dish, item.dish_id)
        if dish is None:
            raise HTTPException(status_code=400, detail=f"Dish {item.dish_id} no longer exists")
        restaurant = db.get(Restaurant, dish.restaurant_id)
        if restaurant is None or not restaurant.is_open:
            raise HTTPException(status_code=400, detail=f"Restaurant {dish.restaurant_id} is closed or unavailable")
        validate_dish_for_user(dish, profile)
        restaurants.add(dish.restaurant_id)
        total += dish.price * item.quantity
        validated.append((item, dish))
    if len(restaurants) != 1:
        raise HTTPException(status_code=400, detail="Cart items must belong to a single restaurant")
    restaurant = db.get(Restaurant, next(iter(restaurants)))
    return cart, snapshot, validated, restaurant, total


@router.get("/api/restaurants")
def search_restaurants(
    city: str | None = None,
    cuisine: str | None = None,
    min_rating: float | None = None,
    price_band: int | None = None,
    open_only: bool | None = None,
    vegetarian: bool | None = None,
    max_eta: int | None = None,
    delivery_lat: float | None = None,
    delivery_lng: float | None = None,
    db: Session = Depends(get_db),
):
    query = db.query(Restaurant)
    if city:
        query = query.filter(Restaurant.city.ilike(city))
    if cuisine:
        query = query.filter(Restaurant.cuisine.ilike(cuisine))
    if min_rating is not None:
        query = query.filter(Restaurant.rating >= min_rating)
    if price_band is not None:
        query = query.filter(Restaurant.price_band == price_band)
    if open_only:
        query = query.filter(Restaurant.is_open.is_(True))
    results = []
    for restaurant in query.all():
        dishes = db.query(Dish).filter(Dish.restaurant_id == restaurant.id).all()
        if vegetarian is True and not any(d.veg_type == "veg" for d in dishes):
            continue
        preparations = [d.prep_minutes or 0 for d in dishes]
        representative_prep = int(median(preparations)) if preparations else 0
        eta = calculate_eta(representative_prep, restaurant.lat, restaurant.lng, delivery_lat, delivery_lng)
        if max_eta is not None and (eta is None or eta > max_eta):
            continue
        results.append({
            "id": restaurant.id, "name": restaurant.name, "city": restaurant.city,
            "cuisine": restaurant.cuisine, "rating": restaurant.rating,
            "price_band": restaurant.price_band, "is_open": restaurant.is_open,
            "representative_eta_minutes": eta,
            "delivery_eta_minutes": eta,
            "eta_type": "representative_search_estimate",
        })
    return results


@router.get("/api/restaurants/{restaurant_id}/menu")
def restaurant_menu(
    restaurant_id: str,
    vegetarian: bool | None = None,
    jain_friendly: bool | None = None,
    spice_level: int | None = None,
    allergens: list[str] = Query(default=[]),
    max_price: float | None = None,
    db: Session = Depends(get_db),
):
    restaurant = db.get(Restaurant, restaurant_id)
    if restaurant is None:
        raise HTTPException(status_code=404, detail="Restaurant not found")
    query = db.query(Dish).filter(Dish.restaurant_id == restaurant_id)
    if jain_friendly is not None:
        query = query.filter(Dish.jain_friendly.is_(jain_friendly))
    if spice_level is not None:
        query = query.filter(Dish.spice_level == spice_level)
    if max_price is not None:
        query = query.filter(Dish.price <= max_price)
    dishes = query.all()
    excluded = {a.lower() for a in allergens}
    results = []
    for dish in dishes:
        if vegetarian is True and dish.veg_type != "veg":
            continue
        if vegetarian is False and dish.veg_type == "veg":
            continue
        if excluded & {str(a).lower() for a in (dish.allergens or [])}:
            continue
        results.append({
            "id": dish.id, "name": dish.name, "restaurant_id": dish.restaurant_id,
            "veg_type": dish.veg_type, "jain_friendly": dish.jain_friendly,
            "spice_level": dish.spice_level, "allergens": dish.allergens,
            "price": dish.price, "prep_minutes": dish.prep_minutes, "rating": dish.rating,
        })
    return results


@router.get("/api/dishes/{dish_id}")
def dish_detail(dish_id: str, db: Session = Depends(get_db)):
    dish = db.get(Dish, dish_id)
    if dish is None:
        raise HTTPException(status_code=404, detail="Dish not found")
    return {
        "id": dish.id, "name": dish.name, "restaurant_id": dish.restaurant_id,
        "veg_type": dish.veg_type, "jain_friendly": dish.jain_friendly,
        "spice_level": dish.spice_level, "allergens": dish.allergens,
        "price": dish.price, "prep_minutes": dish.prep_minutes, "rating": dish.rating,
    }


@router.post("/api/cart/items")
def add_cart_item(payload: CartAddRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    dish = db.get(Dish, payload.dish_id)
    if dish is None:
        raise HTTPException(status_code=404, detail="Dish not found")
    restaurant = db.get(Restaurant, dish.restaurant_id)
    if restaurant is None or not restaurant.is_open:
        raise HTTPException(status_code=400, detail="Restaurant is closed")
    validate_dish_for_user(dish, get_profile(user))
    cart = get_cart(db, user)
    item = next((i for i in cart.items if i.dish_id == dish.id), None)
    if item:
        item.quantity += payload.quantity
    else:
        item = CartItem(dish_id=dish.id, quantity=payload.quantity)
        cart.items.append(item)
    db.flush()
    total = sum(db.get(Dish, i.dish_id).price * i.quantity for i in cart.items)
    budget = get_profile(user).default_budget
    if budget is not None and total > budget:
        db.rollback()
        raise HTTPException(status_code=400, detail=f"Cart exceeds default budget of ₹{budget:g}")
    db.commit()
    db.refresh(cart)
    return {"items": cart_snapshot(cart), "subtotal": total, "total": total}


@router.get("/api/cart")
def get_cart_api(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    cart = get_cart(db, user)
    subtotal = sum(db.get(Dish, i.dish_id).price * i.quantity for i in cart.items)
    profile = get_profile(user)
    budget = profile.default_budget
    eta = None
    if cart.items:
        dish_items = [(i, db.get(Dish, i.dish_id)) for i in cart.items]
        restaurant_ids = {dish.restaurant_id for _, dish in dish_items if dish is not None}
        if len(restaurant_ids) == 1:
            restaurant = db.get(Restaurant, next(iter(restaurant_ids)))
            prep = calculate_order_preparation_minutes(dish_items)
            eta = calculate_eta(prep, restaurant.lat, restaurant.lng,
                                profile.delivery_latitude, profile.delivery_longitude)
    return {
        "items": [{"item_id": i.id, "dish_id": i.dish_id, "quantity": i.quantity,
                   "unit_price": db.get(Dish, i.dish_id).price} for i in cart.items],
        "subtotal": subtotal, "total": subtotal,
        "budget": budget, "budget_exceeded": budget is not None and subtotal > budget,
        "actual_cart_eta_minutes": eta,
        "eta_type": "actual_selected_cart_estimate",
    }


@router.put("/api/cart/items/{item_id}")
def update_cart_item(item_id: int, payload: CartQuantityRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    cart = get_cart(db, user)
    item = next((i for i in cart.items if i.id == item_id), None)
    if item is None:
        raise HTTPException(status_code=404, detail="Cart item not found")
    item.quantity = payload.quantity
    validate_dish_for_user(db.get(Dish, item.dish_id), get_profile(user))
    db.flush()
    total = sum(db.get(Dish, i.dish_id).price * i.quantity for i in cart.items)
    budget = get_profile(user).default_budget
    if budget is not None and total > budget:
        db.rollback()
        raise HTTPException(status_code=400, detail=f"Cart exceeds default budget of ₹{budget:g}")
    db.commit()
    return {"item_id": item_id, "quantity": payload.quantity, "subtotal": total, "total": total}


@router.delete("/api/cart/items/{item_id}")
def delete_cart_item(item_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    cart = get_cart(db, user)
    item = next((i for i in cart.items if i.id == item_id), None)
    if item is None:
        raise HTTPException(status_code=404, detail="Cart item not found")
    db.delete(item)
    db.commit()
    return {"deleted": item_id}


@router.post("/api/orders/preview")
def preview_order(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    cart, snapshot, validated, restaurant, total = validate_cart(db, user)
    profile = get_profile(user)
    prep = calculate_order_preparation_minutes(validated)
    eta = calculate_eta(prep, restaurant.lat, restaurant.lng, profile.delivery_latitude, profile.delivery_longitude)
    confirmation_code = uuid.uuid4().hex
    expires = datetime.now(timezone.utc) + timedelta(minutes=15)
    confirmation = OrderConfirmation(
        user_id=user.id, confirmation_code=confirmation_code, cart_snapshot=snapshot,
        cart_fingerprint=fingerprint(snapshot), total=total, delivery_eta_minutes=eta,
        expires_at=expires,
    )
    db.add(confirmation)
    db.commit()
    db.refresh(confirmation)
    return {
        "confirmation_id": confirmation_code,
        "items": [{"dish_id": i.dish_id, "quantity": i.quantity} for i in cart.items],
        "restaurant": {"id": restaurant.id, "name": restaurant.name},
        "total": total, "delivery_eta_minutes": eta,
        "eta_type": "actual_selected_cart_estimate",
        "eta_calculation": "quantity-weighted preparation time + haversine travel time",
        "expires_at": expires.isoformat(), "high_value_confirmation_required": total > 2000,
    }


@router.post("/api/orders/place")
def place_order(payload: PlaceRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    confirmation = db.query(OrderConfirmation).filter(
        OrderConfirmation.confirmation_code == payload.confirmation_id
    ).first()
    if confirmation is None:
        raise HTTPException(status_code=404, detail="Invalid confirmation ID")
    if confirmation.user_id != user.id:
        raise HTTPException(status_code=403, detail="Confirmation belongs to another user")
    if confirmation.used:
        raise HTTPException(status_code=409, detail="Confirmation has already been used")
    if confirmation.expires_at <= datetime.now(timezone.utc):
        raise HTTPException(status_code=410, detail="Confirmation has expired")

    cart, snapshot, validated, restaurant, total = validate_cart(db, user)
    if fingerprint(snapshot) != confirmation.cart_fingerprint:
        raise HTTPException(status_code=409, detail="Cart has changed after preview")
    if abs(total - confirmation.total) > 0.01:
        raise HTTPException(status_code=409, detail="Cart prices changed after preview")
    if total > 2000 and not payload.high_value_confirmed:
        raise HTTPException(status_code=400, detail="Additional confirmation required for orders above ₹2000")

    order = Order(user_id=user.id, total=total, status="PLACED", delivery_eta_minutes=confirmation.delivery_eta_minutes,
                  confirmation_id=confirmation.confirmation_code,
                  next_transition_at=datetime.now(timezone.utc) + timedelta(seconds=settings.order_transition_seconds))
    db.add(order)
    db.flush()
    for item, dish in validated:
        db.add(OrderItem(order_id=order.id, dish_id=dish.id, quantity=item.quantity, price=dish.price))
    db.add(OrderStatusHistory(order_id=order.id, status="PLACED"))
    confirmation.used = True
    confirmation.order_id = order.id
    db.flush()
    for item in list(cart.items):
        db.delete(item)
    db.commit()
    db.refresh(order)
    return {"order_id": order.id, "status": order.status, "total": order.total}


@router.get("/api/orders")
def list_orders(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    orders = db.query(Order).filter(Order.user_id == user.id).order_by(Order.id.desc()).all()
    return [{
        "order_id": o.id, "status": o.status, "total": o.total,
        "delivery_eta_minutes": o.delivery_eta_minutes,
    } for o in orders]


@router.get("/api/orders/{order_id}")
def get_order(order_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    order = db.get(Order, order_id)
    if order is None:
        raise HTTPException(status_code=404, detail="Order not found")
    if order.user_id != user.id:
        raise HTTPException(status_code=403, detail="Order belongs to another user")
    return {
        "order_id": order.id, "status": order.status, "total": order.total,
        "delivery_eta_minutes": order.delivery_eta_minutes,
        "items": [{"dish_id": i.dish_id, "quantity": i.quantity, "price": i.price} for i in order.items],
    }


@router.post("/api/orders/{order_id}/advance")
def advance_order(order_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    order = db.get(Order, order_id)
    if order is None:
        raise HTTPException(status_code=404, detail="Order not found")
    if order.user_id != user.id:
        raise HTTPException(status_code=403, detail="Order belongs to another user")
    sequence = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]
    index = sequence.index(order.status) if order.status in sequence else -1
    if index < 0 or index == len(sequence) - 1:
        raise HTTPException(status_code=409, detail="Order lifecycle cannot be advanced")
    order.status = sequence[index + 1]
    db.add(OrderStatusHistory(order_id=order.id, status=order.status))
    if order.status == "DELIVERED":
        order.next_transition_at = None
    else:
        order.next_transition_at = datetime.now(timezone.utc) + timedelta(seconds=settings.order_transition_seconds)
    db.commit()
    return {"order_id": order.id, "status": order.status}


@router.post("/api/orders/{order_id}/cancel")
def cancel_order(order_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    order = db.get(Order, order_id)
    if order is None:
        raise HTTPException(status_code=404, detail="Order not found")
    if order.user_id != user.id:
        raise HTTPException(status_code=403, detail="Order belongs to another user")
    if order.status not in ("PLACED", "ACCEPTED"):
        raise HTTPException(status_code=409, detail=f"Order cannot be cancelled from {order.status}")
    order.status = "CANCELLED"
    db.add(OrderStatusHistory(order_id=order.id, status="CANCELLED"))
    db.commit()
    return {"order_id": order.id, "status": order.status}
