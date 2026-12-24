import uuid
from datetime import datetime, timezone
from typing import List, Optional, Dict, Any
from fastapi import APIRouter, Depends, Query, status
from app.db.database import db
from app.api.deps import get_optional_user
from app.schemas.chat import ChatMessageCreate, ChatMessageResponse

router = APIRouter(prefix="/history", tags=["Chat History"])

@router.post("", response_model=ChatMessageResponse, status_code=status.HTTP_201_CREATED)
async def save_chat_message(
    payload: ChatMessageCreate,
    current_user: Optional[Dict[str, Any]] = Depends(get_optional_user)
):
    """Persists a transliteration chat message for either an authenticated user or guest session."""
    msg_id = str(uuid.uuid4())
    now_str = datetime.now(timezone.utc).isoformat()
    user_id = current_user["id"] if current_user else None

    await db.execute(
        """
        INSERT INTO chat_history (id, user_id, session_id, input_text, transliterated_text, confidence, confidence_tier, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (msg_id, user_id, payload.session_id, payload.input_text, payload.transliterated_text, payload.confidence, payload.confidence_tier, now_str)
    )

    return ChatMessageResponse(
        id=msg_id,
        user_id=user_id,
        session_id=payload.session_id,
        input_text=payload.input_text,
        transliterated_text=payload.transliterated_text,
        confidence=payload.confidence,
        confidence_tier=payload.confidence_tier,
        created_at=now_str
    )

@router.get("", response_model=List[ChatMessageResponse])
async def get_chat_history(
    session_id: Optional[str] = Query(None),
    limit: int = Query(50, ge=1, le=200),
    current_user: Optional[Dict[str, Any]] = Depends(get_optional_user)
):
    """Retrieves chat history ordered by most recent first."""
    if current_user:
        rows = await db.fetch_all(
            "SELECT * FROM chat_history WHERE user_id = ? ORDER BY created_at DESC LIMIT ?",
            (current_user["id"], limit)
        )
    elif session_id:
        rows = await db.fetch_all(
            "SELECT * FROM chat_history WHERE session_id = ? ORDER BY created_at DESC LIMIT ?",
            (session_id, limit)
        )
    else:
        rows = []

    return [
        ChatMessageResponse(
            id=str(r["id"]),
            user_id=r.get("user_id"),
            session_id=r.get("session_id"),
            input_text=r["input_text"],
            transliterated_text=r["transliterated_text"],
            confidence=r.get("confidence", 1.0),
            confidence_tier=r.get("confidence_tier", "high"),
            created_at=str(r["created_at"])
        )
        for r in rows
    ]

@router.delete("", status_code=status.HTTP_200_OK)
async def clear_chat_history(
    session_id: Optional[str] = Query(None),
    current_user: Optional[Dict[str, Any]] = Depends(get_optional_user)
):
    """Clears history for the current authenticated user or guest session."""
    if current_user:
        await db.execute("DELETE FROM chat_history WHERE user_id = ?", (current_user["id"],))
    elif session_id:
        await db.execute("DELETE FROM chat_history WHERE session_id = ?", (session_id,))
    return {"status": "success", "message": "History cleared successfully."}
