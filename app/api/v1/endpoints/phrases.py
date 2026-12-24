import uuid
from datetime import datetime, timezone
from typing import List, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, status
from app.db.database import db
from app.api.deps import get_current_user
from app.schemas.chat import SavedPhraseCreate, SavedPhraseResponse

router = APIRouter(prefix="/phrases", tags=["Saved Phrases"])

@router.post("", response_model=SavedPhraseResponse, status_code=status.HTTP_201_CREATED)
async def save_phrase(
    payload: SavedPhraseCreate,
    current_user: Dict[str, Any] = Depends(get_current_user)
):
    """Saves a favorite transliterated phrase for the authenticated user."""
    phrase_id = str(uuid.uuid4())
    now_str = datetime.now(timezone.utc).isoformat()

    await db.execute(
        """
        INSERT INTO saved_phrases (id, user_id, kannada_text, english_text, category, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (phrase_id, current_user["id"], payload.kannada_text, payload.english_text, payload.category or "general", now_str)
    )

    return SavedPhraseResponse(
        id=phrase_id,
        user_id=current_user["id"],
        kannada_text=payload.kannada_text,
        english_text=payload.english_text,
        category=payload.category or "general",
        created_at=now_str
    )

@router.get("", response_model=List[SavedPhraseResponse])
async def get_saved_phrases(current_user: Dict[str, Any] = Depends(get_current_user)):
    """Retrieves all saved phrases for the current user."""
    rows = await db.fetch_all(
        "SELECT * FROM saved_phrases WHERE user_id = ? ORDER BY created_at DESC",
        (current_user["id"],)
    )
    return [
        SavedPhraseResponse(
            id=str(r["id"]),
            user_id=str(r["user_id"]),
            kannada_text=r["kannada_text"],
            english_text=r["english_text"],
            category=r.get("category", "general"),
            created_at=str(r["created_at"])
        )
        for r in rows
    ]

@router.delete("/{phrase_id}", status_code=status.HTTP_200_OK)
async def delete_phrase(
    phrase_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user)
):
    """Deletes a saved phrase owned by the user."""
    row = await db.fetch_one("SELECT * FROM saved_phrases WHERE id = ? AND user_id = ?", (phrase_id, current_user["id"]))
    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Saved phrase not found or unauthorized."
        )

    await db.execute("DELETE FROM saved_phrases WHERE id = ?", (phrase_id,))
    return {"status": "success", "message": "Phrase deleted successfully."}
