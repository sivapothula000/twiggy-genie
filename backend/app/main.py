from contextlib import asynccontextmanager
from fastapi import FastAPI
from app.api.auth import router
from app.api.commerce import router as commerce_router
from app.api.agent import router as agent_router
from app.core.config import settings
from app.database import engine
from app.database import Base
from app.database import SessionLocal
from app.models import models as _models
from app.services.seed import seed_database
from sqlalchemy import text
import sqlite3
import asyncio
from app.services.lifecycle import advance_due_orders
from app.mcp_server.server import mcp, mcp_http_app
from app.mcp_server.auth import authenticated_user_id
from app.mcp_server.dependencies import authenticate_bearer
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware


def migrate_phase2(db_engine):
    if db_engine.dialect.name != "sqlite":
        return
    path = db_engine.url.database
    conn = sqlite3.connect(path)
    try:
        order_cols = {r[1] for r in conn.execute("PRAGMA table_info(orders)").fetchall()}
        for statement in (
            "ALTER TABLE orders ADD COLUMN delivery_eta_minutes INTEGER",
            "ALTER TABLE orders ADD COLUMN confirmation_id VARCHAR(100)",
            "ALTER TABLE orders ADD COLUMN next_transition_at DATETIME",
        ):
            col = next((c for c in ("delivery_eta_minutes", "confirmation_id", "next_transition_at") if c in statement), "")
            if col not in order_cols:
                conn.execute(statement)
        conf_cols = {r[1] for r in conn.execute("PRAGMA table_info(order_confirmations)").fetchall()} if conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='order_confirmations'"
        ).fetchone() else set()
        required = {"user_id", "cart_snapshot", "cart_fingerprint", "total", "expires_at"}
        if conf_cols and not required.issubset(conf_cols):
            conn.execute("ALTER TABLE order_confirmations RENAME TO order_confirmations_phase1")
    finally:
        conn.close()


def copy_phase1_confirmations(db_engine):
    if db_engine.dialect.name != "sqlite":
        return
    conn = sqlite3.connect(db_engine.url.database)
    try:
        exists = conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='order_confirmations_phase1'").fetchone()
        if not exists:
            return
        rows = conn.execute(
            "SELECT c.id,c.order_id,c.confirmation_code,o.user_id,o.total FROM order_confirmations_phase1 c JOIN orders o ON o.id=c.order_id"
        ).fetchall()
        for row in rows:
            conn.execute(
                "INSERT OR IGNORE INTO order_confirmations "
                "(id,user_id,order_id,confirmation_code,cart_snapshot,cart_fingerprint,total,expires_at,used,created_at) "
                "VALUES (?,?,?,?,?, ?,?,?,?,?)",
                (row[0], row[3], row[1], row[2], "[]", "", row[4], "2099-01-01 00:00:00", 1, "2026-01-01 00:00:00"),
            )
        conn.execute("DROP TABLE order_confirmations_phase1")
        conn.commit()
    finally:
        conn.close()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # FastMCP session managers are single-run objects. Rebuild the mounted MCP
    # application for each FastAPI app lifespan, including TestClient restarts.
    mcp._session_manager = None
    rebuilt_mcp_app = mcp.streamable_http_app()
    for route in app.routes:
        if getattr(route, "path", None) == "/mcp":
            route.app = rebuilt_mcp_app
            break
    migrate_phase2(engine)
    Base.metadata.create_all(bind=engine)
    copy_phase1_confirmations(engine)
    db = SessionLocal()
    try:
        seed_database(db, settings.dataset_dir)
    finally:
        db.close()

    stop = asyncio.Event()

    async def simulator():
        while not stop.is_set():
            db = SessionLocal()
            try:
                advance_due_orders(db)
            finally:
                db.close()
            await asyncio.sleep(min(settings.order_transition_seconds, 5))

    task = asyncio.create_task(simulator())
    async with mcp.session_manager.run():
        yield
        stop.set()
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass


app = FastAPI(title="TWIGGY GENIE", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:5174",
        "http://127.0.0.1:5174",
    ],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.middleware("http")
async def mcp_bearer_auth(request, call_next):
    if request.url.path == "/mcp" or request.url.path.startswith("/mcp/"):
        try:
            user_id = authenticate_bearer(request.headers.get("authorization"))
        except Exception as exc:
            status_code = getattr(exc, "status_code", 401)
            detail = getattr(exc, "detail", "Unauthorized")
            return JSONResponse(status_code=status_code, content={"detail": detail})
        token = authenticated_user_id.set(user_id)
        try:
            return await call_next(request)
        finally:
            authenticated_user_id.reset(token)
    return await call_next(request)


app.include_router(router)
app.include_router(commerce_router)
app.include_router(agent_router)
app.mount("/mcp", mcp_http_app)
