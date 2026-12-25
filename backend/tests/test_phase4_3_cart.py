from fastapi.testclient import TestClient


def headers(token):
    return {"Authorization": f"Bearer {token}"}


def eval_token(client):
    response = client.post("/api/eval/token", json={
        "diet": "veg", "allergens": [], "city": "Bengaluru", "budget": 5000,
    })
    assert response.status_code == 200
    return response.json()["token"]


def test_mcp_wrong_dish_id_is_rejected(client: TestClient):
    token = eval_token(client)
    response = client.post("/api/cart/items", headers=headers(token), json={
        "dish_id": "D04907", "quantity": 1,
    })
    assert response.status_code == 404


def test_quantity_adjustment_is_final_value_via_rest(client: TestClient):
    token = eval_token(client)
    assert client.post("/api/cart/items", headers=headers(token), json={
        "dish_id": "D0001", "quantity": 3,
    }).status_code == 200
    cart = client.get("/api/cart", headers=headers(token)).json()
    item_id = cart["items"][0]["item_id"]
    updated = client.put(f"/api/cart/items/{item_id}", headers=headers(token), json={"quantity": 2})
    assert updated.status_code == 200
    cart = client.get("/api/cart", headers=headers(token)).json()
    assert cart["items"][0]["quantity"] == 2
    assert cart["total"] == 686
