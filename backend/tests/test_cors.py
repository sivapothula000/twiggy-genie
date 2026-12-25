from fastapi.testclient import TestClient
from app.core.config import Settings


ORIGIN = "http://localhost:5174"
VERCEL_ORIGIN = "https://twiggy-genie-lovat-two.vercel.app"
UNAPPROVED_ORIGIN = "https://not-twiggy.example"


def test_agent_chat_preflight_from_frontend(client: TestClient):
    response = client.options(
        "/api/agent/chat",
        headers={
            "Origin": ORIGIN,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "authorization,content-type",
        },
    )
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == ORIGIN
    assert "POST" in response.headers["access-control-allow-methods"]


def test_eval_token_preflight_from_frontend(client: TestClient):
    response = client.options(
        "/api/eval/token",
        headers={
            "Origin": ORIGIN,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "authorization,content-type",
        },
    )
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == ORIGIN
    assert "POST" in response.headers["access-control-allow-methods"]


def test_vercel_preflight_for_auth_endpoints(client: TestClient):
    for path in ("/api/eval/token", "/api/auth/signup"):
        response = client.options(
            path,
            headers={
                "Origin": VERCEL_ORIGIN,
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "authorization,content-type",
            },
        )
        assert response.status_code == 200
        assert response.headers["access-control-allow-origin"] == VERCEL_ORIGIN
        assert "POST" in response.headers["access-control-allow-methods"]


def test_unapproved_origin_is_not_allowed(client: TestClient):
    response = client.options(
        "/api/eval/token",
        headers={
            "Origin": UNAPPROVED_ORIGIN,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        },
    )
    assert "access-control-allow-origin" not in response.headers


def test_cors_override_preserves_vercel_origin(monkeypatch):
    monkeypatch.setenv(
        "CORS_ORIGINS",
        " https://example.com , http://localhost:3000 ",
    )
    configured = Settings()
    assert "https://twiggy-genie-lovat-two.vercel.app" in configured.allowed_cors_origins
    assert "https://example.com" in configured.allowed_cors_origins
    assert "*" not in configured.allowed_cors_origins


def test_cors_error_response_from_vercel_origin(client: TestClient):
    response = client.get(
        "/api/profile",
        headers={"Origin": VERCEL_ORIGIN},
    )
    assert response.status_code == 401
    assert response.headers.get("access-control-allow-origin") == VERCEL_ORIGIN
