from fastapi.testclient import TestClient
from datetime import datetime, timedelta, timezone
from jose import jwt
from app.core.config import settings
from app.core.security import hash_password, verify_password


def auth_header(token):
    return {"Authorization": f"Bearer {token}"}


def test_signup_login_and_invalid_credentials(client: TestClient):
    signup = client.post("/api/auth/signup", json={"name": "Test User", "email": "test@example.com", "password": "password123"})
    assert signup.status_code == 200
    token = signup.json()["token"]
    assert client.get("/api/auth/me", headers=auth_header(token)).status_code == 200

    login = client.post("/api/auth/login", json={"email": "test@example.com", "password": "password123"})
    assert login.status_code == 200
    assert client.post("/api/auth/login", json={"email": "test@example.com", "password": "wrong"}).status_code == 401


def test_auth_failures(client: TestClient):
    assert client.get("/api/profile").status_code == 401
    assert client.get("/api/profile", headers={"Authorization": "Bearer invalid"}).status_code == 401


def test_expired_and_malformed_subject_tokens_are_rejected(client: TestClient):
    expired = jwt.encode(
        {"sub": "1", "exp": datetime.now(timezone.utc) - timedelta(minutes=1)},
        settings.jwt_secret,
        algorithm=settings.jwt_algorithm,
    )
    malformed = jwt.encode(
        {"sub": "not-an-integer", "exp": datetime.now(timezone.utc) + timedelta(minutes=5)},
        settings.jwt_secret,
        algorithm=settings.jwt_algorithm,
    )
    assert client.get("/api/profile", headers=auth_header(expired)).status_code == 401
    assert client.get("/api/profile", headers=auth_header(malformed)).status_code == 401


def test_password_hashing_is_one_way_and_verifiable():
    password_hash = hash_password("correct-password")
    assert password_hash != "correct-password"
    assert password_hash.startswith("$2")
    assert verify_password("correct-password", password_hash)
    assert not verify_password("wrong-password", password_hash)


def test_login_treats_sql_injection_text_as_data(client: TestClient):
    response = client.post("/api/auth/login", json={
        "email": "' OR 1=1--",
        "password": "anything",
    })
    assert response.status_code == 422


def test_eval_token_and_profile_update(client: TestClient):
    response = client.post("/api/eval/token", json={
        "diet": "veg",
        "allergens": ["peanut"],
        "city": "Bengaluru",
        "budget": 500,
    })
    assert response.status_code == 200
    token = response.json()["token"]
    profile = client.get("/api/profile", headers=auth_header(token))
    assert profile.status_code == 200
    assert profile.json()["city"] == "Bengaluru"
    updated = client.put("/api/profile", headers=auth_header(token), json={
        "delivery_address": "Test address",
        "default_budget": 450,
    })
    assert updated.status_code == 200
    assert updated.json()["delivery_address"] == "Test address"


def test_eval_requests_create_distinct_users(client: TestClient):
    payload = {"diet": "jain", "allergens": [], "city": "Pune", "budget": 300}
    first = client.post("/api/eval/token", json=payload)
    second = client.post("/api/eval/token", json=payload)
    assert first.status_code == second.status_code == 200
    assert first.json()["token"] != second.json()["token"]


def test_evaluation_profiles_are_isolated(client: TestClient):
    first = client.post("/api/eval/token", json={
        "diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500,
    })
    second = client.post("/api/eval/token", json={
        "diet": "nonveg", "allergens": ["shellfish"], "city": "Mumbai", "budget": 700,
    })
    first_profile = client.get("/api/profile", headers=auth_header(first.json()["token"])).json()
    second_profile = client.get("/api/profile", headers=auth_header(second.json()["token"])).json()
    assert first_profile["city"] == "Bengaluru"
    assert second_profile["city"] == "Mumbai"
    assert first_profile["allergens"] != second_profile["allergens"]


def test_evaluation_supported_diets_and_invalid_inputs(client: TestClient):
    for diet in ("jain", "nonveg", "eggetarian"):
        response = client.post("/api/eval/token", json={
            "diet": diet, "allergens": [], "city": "Pune", "budget": 300,
        })
        assert response.status_code == 200
        profile = client.get("/api/profile", headers=auth_header(response.json()["token"]))
        assert profile.status_code == 200
        assert profile.json()["diet"] == diet

    assert client.post("/api/eval/token", json={
        "diet": "vegan", "allergens": [], "city": "Pune", "budget": 300,
    }).status_code == 422
    assert client.post("/api/eval/token", json={
        "diet": "veg", "allergens": [], "city": "Pune", "budget": 0,
    }).status_code == 422
    assert client.post("/api/eval/token", json={
        "diet": "veg", "allergens": [], "city": "Pune",
    }).status_code == 422


def test_profile_persistence_and_cross_user_isolation(client: TestClient):
    first = client.post("/api/eval/token", json={
        "diet": "veg", "allergens": [], "city": "Bengaluru", "budget": 500,
    }).json()["token"]
    second = client.post("/api/eval/token", json={
        "diet": "nonveg", "allergens": [], "city": "Mumbai", "budget": 700,
    }).json()["token"]
    update = client.put("/api/profile", headers=auth_header(first), json={
        "delivery_address": "First user's address",
        "delivery_latitude": 12.9716,
        "delivery_longitude": 77.5946,
    })
    assert update.status_code == 200
    assert client.get("/api/profile", headers=auth_header(first)).json()["delivery_address"] == "First user's address"
    assert client.get("/api/profile", headers=auth_header(second)).json()["delivery_address"] is None
    assert client.put("/api/profile", headers=auth_header(first), json={
        "delivery_latitude": 91,
    }).status_code == 422
