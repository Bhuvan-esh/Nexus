from typing import Optional, Dict, Any
from fastapi import Header, HTTPException, status
from app.core.security import decode_access_token
from app.db.database import db

async def get_optional_user(authorization: Optional[str] = Header(None)) -> Optional[Dict[str, Any]]:
    """Returns the authenticated user dict if a valid Bearer token is provided; otherwise returns None."""
    if not authorization or not authorization.startswith("Bearer "):
        return None

    token = authorization.split(" ", 1)[1]
    payload = decode_access_token(token)
    if not payload or not payload.get("sub"):
        return None

    user = await db.fetch_one("SELECT * FROM users WHERE id = ?", (payload["sub"],))
    if not user or not user.get("is_active"):
        return None

    return user

async def get_current_user(authorization: Optional[str] = Header(None)) -> Dict[str, Any]:
    """Requires a valid Bearer token. Raises 401 Unauthorized if invalid or missing."""
    user = await get_optional_user(authorization)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials or user inactive",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user
