from contextvars import ContextVar

authenticated_user_id: ContextVar[int | None] = ContextVar("mcp_authenticated_user_id", default=None)
