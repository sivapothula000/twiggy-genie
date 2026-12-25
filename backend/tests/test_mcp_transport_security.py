from mcp.server.transport_security import TransportSecurityMiddleware

from app.mcp_server.server import mcp


def security_settings():
    return mcp.settings.transport_security


def test_production_host_is_allowed():
    middleware = TransportSecurityMiddleware(security_settings())
    assert middleware._validate_host("twiggy-genie-api-eg0v.onrender.com")
    assert middleware._validate_host("twiggy-genie-api-eg0v.onrender.com:443")


def test_unapproved_host_is_rejected():
    middleware = TransportSecurityMiddleware(security_settings())
    assert not middleware._validate_host("unapproved.example")


def test_local_hosts_are_allowed():
    middleware = TransportSecurityMiddleware(security_settings())
    assert middleware._validate_host("localhost")
    assert middleware._validate_host("127.0.0.1")


def test_vercel_origin_is_allowed():
    middleware = TransportSecurityMiddleware(security_settings())
    assert middleware._validate_origin("https://twiggy-genie-lovat-two.vercel.app")
