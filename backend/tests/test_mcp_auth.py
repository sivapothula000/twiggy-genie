from fastapi.testclient import TestClient
from jose import jwt
from datetime import datetime, timedelta, timezone

from app.core.config import settings


def test_mcp_missing_bearer_is_rejected(client: TestClient):
    response = client.post("/mcp/")
    assert response.status_code == 401


def test_mcp_invalid_bearer_is_rejected(client: TestClient):
    response = client.post("/mcp/", headers={"Authorization": "Bearer invalid"})
    assert response.status_code == 401


def test_mcp_expired_bearer_is_rejected(client: TestClient):
    token = jwt.encode(
        {"sub": "1", "exp": datetime.now(timezone.utc) - timedelta(minutes=1)},
        settings.jwt_secret,
        algorithm=settings.jwt_algorithm,
    )
    response = client.post("/mcp/", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 401
