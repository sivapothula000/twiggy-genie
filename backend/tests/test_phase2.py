from fastapi.testclient import TestClient
from datetime import datetime as real_datetime, timedelta, timezone
import app.api.commerce as commerce
from datetime import datetime, timedelta, timezone
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.database import Base
from app.models.models import Order, OrderStatusHistory
from app.services.lifecycle import advance_due_orders
from app.services.delivery import calculate_eta, calculate_order_preparation_minutes


def headers(token):
    return {"Authorization": f"Bearer {token}"}


def eval_token(client, diet="veg", allergens=None, budget=5000):
    response = client.post("/api/eval/token", json={
        "diet": diet,
        "allergens": allergens or [],
        "city": "Bengaluru",
        "budget": budget,
    })
    assert response.status_code == 200
    token = response.json()["token"]
    client.put("/api/profile", headers=headers(token), json={
        "delivery_latitude": 12.9716,
        "delivery_longitude": 77.5946,
    })
    return token


def test_restaurant_search_and_menu_filters(client: TestClient):
    response = client.get("/api/restaurants", params={
        "city": "Bengaluru", "open_only": True,
        "delivery_lat": 12.9716, "delivery_lng": 77.5946,
    })
    assert response.status_code == 200
    assert response.json()
    assert all(r["city"] == "Bengaluru" for r in response.json())
    menu = client.get("/api/restaurants/R001/menu")
    assert menu.status_code == 200
    assert menu.json()
    assert client.get("/api/restaurants/NOT-A-RESTAURANT/menu").status_code == 404


def test_restaurant_filters_and_dish_detail(client: TestClient):
    cuisine = client.get("/api/restaurants", params={"cuisine": "South Indian"})
    assert cuisine.status_code == 200
    assert cuisine.json()
    assert all(r["cuisine"] == "South Indian" for r in cuisine.json())
    closed = client.get("/api/restaurants", params={"open_only": True})
    assert closed.status_code == 200
    assert all(r["is_open"] for r in closed.json())
    assert client.get("/api/dishes/D0001").status_code == 200
    assert client.get("/api/dishes/NOT-A-DISH").status_code == 404


def test_cart_add_update_remove_and_totals(client: TestClient):
    token = eval_token(client)
    added = client.post("/api/cart/items", headers=headers(token), json={"dish_id": "D0001", "quantity": 2})
    assert added.status_code == 200
    assert added.json()["total"] == 686
    cart = client.get("/api/cart", headers=headers(token))
    assert cart.status_code == 200
    item_id = cart.json()["items"][0]["item_id"]
    updated = client.put(f"/api/cart/items/{item_id}", headers=headers(token), json={"quantity": 3})
    assert updated.status_code == 200
    assert updated.json()["total"] == 1029
    removed = client.delete(f"/api/cart/items/{item_id}", headers=headers(token))
    assert removed.status_code == 200


def test_cart_cross_user_isolation(client: TestClient):
    first = eval_token(client)
    second = eval_token(client)
    assert client.post("/api/cart/items", headers=headers(first), json={"dish_id": "D0001", "quantity": 1}).status_code == 200
    first_cart = client.get("/api/cart", headers=headers(first)).json()
    second_cart = client.get("/api/cart", headers=headers(second)).json()
    assert first_cart["items"]
    assert second_cart["items"] == []


def test_diet_restrictions(client: TestClient):
    veg = eval_token(client, "veg")
    assert client.post("/api/cart/items", headers=headers(veg), json={"dish_id": "D0002", "quantity": 1}).status_code == 400
    egg = eval_token(client, "eggetarian")
    assert client.post("/api/cart/items", headers=headers(egg), json={"dish_id": "D0002", "quantity": 1}).status_code == 400
    jain = eval_token(client, "jain")
    assert client.post("/api/cart/items", headers=headers(jain), json={"dish_id": "D0001", "quantity": 1}).status_code == 400


def test_allergen_and_missing_allergen_information(client: TestClient):
    allergic = eval_token(client, "veg", ["peanut"])
    # D0001 has an empty allergen list, which is treated as unknown for an allergic user.
    assert client.post("/api/cart/items", headers=headers(allergic), json={"dish_id": "D0001", "quantity": 1}).status_code == 400


def test_preview_place_tracking_and_cancel(client: TestClient):
    token = eval_token(client)
    assert client.post("/api/cart/items", headers=headers(token), json={"dish_id": "D0001", "quantity": 1}).status_code == 200
    preview = client.post("/api/orders/preview", headers=headers(token))
    assert preview.status_code == 200
    confirmation = preview.json()["confirmation_id"]
    placed = client.post("/api/orders/place", headers=headers(token), json={"confirmation_id": confirmation})
    assert placed.status_code == 200
    order_id = placed.json()["order_id"]
    tracked = client.get(f"/api/orders/{order_id}", headers=headers(token))
    assert tracked.status_code == 200
    cancelled = client.post(f"/api/orders/{order_id}/cancel", headers=headers(token))
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "CANCELLED"


def test_confirmation_security_and_reuse(client: TestClient):
    token = eval_token(client)
    assert client.post("/api/cart/items", headers=headers(token), json={"dish_id": "D0001", "quantity": 1}).status_code == 200
    assert client.post("/api/orders/place", headers=headers(token), json={"confirmation_id": "missing"}).status_code == 404
    preview = client.post("/api/orders/preview", headers=headers(token))
    confirmation = preview.json()["confirmation_id"]
    assert client.post("/api/orders/place", headers=headers(token), json={"confirmation_id": confirmation}).status_code == 200
    assert client.post("/api/orders/place", headers=headers(token), json={"confirmation_id": confirmation}).status_code == 409


def test_cart_change_after_preview(client: TestClient):
    token = eval_token(client)
    assert client.post("/api/cart/items", headers=headers(token), json={"dish_id": "D0001", "quantity": 1}).status_code == 200
    preview = client.post("/api/orders/preview", headers=headers(token))
    cart = client.get("/api/cart", headers=headers(token)).json()
    item_id = cart["items"][0]["item_id"]
    client.put(f"/api/cart/items/{item_id}", headers=headers(token), json={"quantity": 2})
    placed = client.post("/api/orders/place", headers=headers(token), json={
        "confirmation_id": preview.json()["confirmation_id"],
    })
    assert placed.status_code == 409


def test_cross_user_order_access(client: TestClient):
    token = eval_token(client)
    other = eval_token(client)
    assert client.post("/api/cart/items", headers=headers(token), json={"dish_id": "D0001", "quantity": 1}).status_code == 200
    preview = client.post("/api/orders/preview", headers=headers(token))
    placed = client.post("/api/orders/place", headers=headers(token), json={"confirmation_id": preview.json()["confirmation_id"]})
    order_id = placed.json()["order_id"]
    assert client.get(f"/api/orders/{order_id}", headers=headers(other)).status_code == 403


def test_lifecycle_persistence(client: TestClient):
    token = eval_token(client)
    assert client.post("/api/cart/items", headers=headers(token), json={"dish_id": "D0001", "quantity": 1}).status_code == 200
    preview = client.post("/api/orders/preview", headers=headers(token))
    placed = client.post("/api/orders/place", headers=headers(token), json={"confirmation_id": preview.json()["confirmation_id"]})
    order_id = placed.json()["order_id"]
    advanced = client.post(f"/api/orders/{order_id}/advance", headers=headers(token))
    assert advanced.status_code == 200
    assert advanced.json()["status"] == "ACCEPTED"


def test_high_value_confirmation_requirement(client: TestClient):
    token = eval_token(client)
    # 10 x 343 = 3430
    assert client.post("/api/cart/items", headers=headers(token), json={"dish_id": "D0001", "quantity": 10}).status_code == 200
    preview = client.post("/api/orders/preview", headers=headers(token))
    assert preview.status_code == 200
    assert preview.json()["high_value_confirmation_required"] is True
    place = client.post("/api/orders/place", headers=headers(token), json={
        "confirmation_id": preview.json()["confirmation_id"],
        "high_value_confirmed": False,
    })
    assert place.status_code == 400


def test_expired_confirmation(client: TestClient, monkeypatch):
    token = eval_token(client)
    assert client.post("/api/cart/items", headers=headers(token), json={"dish_id": "D0001", "quantity": 1}).status_code == 200

    class FrozenDateTime(real_datetime):
        current = real_datetime(2026, 1, 1, tzinfo=timezone.utc)

        @classmethod
        def now(cls, tz=None):
            value = cls.current
            return value if tz else value.replace(tzinfo=None)

    monkeypatch.setattr(commerce, "datetime", FrozenDateTime)
    preview = client.post("/api/orders/preview", headers=headers(token))
    assert preview.status_code == 200
    FrozenDateTime.current = FrozenDateTime.current + timedelta(minutes=16)
    placed = client.post("/api/orders/place", headers=headers(token), json={
        "confirmation_id": preview.json()["confirmation_id"],
    })
    assert placed.status_code == 410


def test_closed_restaurant_rejected(client: TestClient):
    token = eval_token(client)
    response = client.post("/api/cart/items", headers=headers(token), json={"dish_id": "D0301", "quantity": 1})
    assert response.status_code == 400


def test_eta_uses_selected_quantities():
    class Dish:
        prep_minutes = 10

    class Item:
        quantity = 2

    assert calculate_order_preparation_minutes([(Item(), Dish())]) == 10
    assert calculate_eta(10, 0, 0, 0, 0) == 10


def test_persistent_lifecycle_advances_without_duplicates(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'lifecycle.db'}")
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    db = Session()
    try:
        order = Order(
            user_id=1,
            total=100,
            status="PLACED",
            next_transition_at=datetime.now(timezone.utc) - timedelta(seconds=1),
        )
        db.add(order)
        db.commit()
        db.refresh(order)
        assert advance_due_orders(db) == 1
        db.refresh(order)
        assert order.status == "ACCEPTED"
        assert db.query(OrderStatusHistory).filter(
            OrderStatusHistory.order_id == order.id,
            OrderStatusHistory.status == "ACCEPTED",
        ).count() == 1
        assert advance_due_orders(db) == 0
    finally:
        db.close()
