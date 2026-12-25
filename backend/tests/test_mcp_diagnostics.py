import logging

from app.services.agent import flatten_exception_group, log_mcp_exception, sanitize_mcp_diagnostic


def test_nested_exception_group_flattening():
    nested = ExceptionGroup(
        "outer",
        [
            RuntimeError("leaf one"),
            ExceptionGroup("inner", [ValueError("leaf two")]),
        ],
    )
    leaves = flatten_exception_group(nested)
    assert [type(leaf).__name__ for leaf in leaves] == ["RuntimeError", "ValueError"]


def test_mcp_diagnostic_redacts_secrets():
    message = (
        "Authorization: Bearer jwt-token "
        "api_key=secret-key password=hunter2 "
        "postgresql://user:password@db.example/twiggy"
    )
    sanitized = sanitize_mcp_diagnostic(message)
    assert "jwt-token" not in sanitized
    assert "secret-key" not in sanitized
    assert "hunter2" not in sanitized
    assert "password@db.example" not in sanitized
    assert "<redacted>" in sanitized


def test_mcp_exception_logging_uses_sanitized_traceback(caplog):
    exc = RuntimeError(
        "Authorization: Bearer jwt-secret-value api_key=provider-secret "
        "postgresql://user:password@db.example/twiggy"
    )
    with caplog.at_level("ERROR", logger="twiggy.mcp"):
        log_mcp_exception("tool discovery", exc)
    output = caplog.text
    assert "jwt-secret-value" not in output
    assert "provider-secret" not in output
    assert "password@db.example" not in output
