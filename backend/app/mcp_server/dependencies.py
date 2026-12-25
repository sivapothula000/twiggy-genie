from fastapi import HTTPException
from jose import JWTError, jwt
from sqlalchemy.orm import Session

from app.core.config import settings
from app.database import SessionLocal
from app.models.models import User
from app.mcp_server.auth import authenticated_user_id


def authenticate_bearer(authorization: str | None) -> int:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Missing bearer token")
    token = authorization[7:].strip()
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
        subject = payload.get("sub")
        user_id = int(subject)
    except (JWTError, TypeError, ValueError):
        raise HTTPException(status_code=401, detail="Invalid or expired bearer token")
    db = SessionLocal()
    try:
        if db.get(User, user_id) is None:
            raise HTTPException(status_code=401, detail="Invalid token subject")
    finally:
        db.close()
    return user_id


def current_mcp_user(db: Session) -> User:
    user_id = authenticated_user_id.get()
    if user_id is None:
        raise ValueError("MCP request is not authenticated")
    user = db.get(User, user_id)
    if user is None:
        raise ValueError("Authenticated user no longer exists")
    return user
