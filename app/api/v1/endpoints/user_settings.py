import json
from datetime import datetime, timezone
from typing import Dict, Any
from fastapi import APIRouter, Depends, Body, status
from app.db.database import db
from app.api.deps import get_current_user

router = APIRouter(prefix="/settings", tags=["User Settings"])

@router.get("")
async def get_settings(current_user: Dict[str, Any] = Depends(get_current_user)):
    """Retrieves user settings stored in database, or default settings."""
    row = await db.fetch_one("SELECT settings_json FROM user_settings WHERE user_id = ?", (current_user["id"],))
    if row and row.get("settings_json"):
        try:
            return json.loads(row["settings_json"])
        except Exception:
            pass
    return {
        "theme": "dark",
        "keyboard_layout": "kannada_standard",
        "auto_transliterate": True,
        "sound_effects": False,
        "confidence_threshold": 0.85
    }

@router.post("", status_code=status.HTTP_200_OK)
async def save_settings(
    settings_payload: Dict[str, Any] = Body(...),
    current_user: Dict[str, Any] = Depends(get_current_user)
):
    """Saves user settings into database."""
    now_str = datetime.now(timezone.utc).isoformat()
    json_str = json.dumps(settings_payload)

    existing = await db.fetch_one("SELECT user_id FROM user_settings WHERE user_id = ?", (current_user["id"],))
    if existing:
        await db.execute(
            "UPDATE user_settings SET settings_json = ?, updated_at = ? WHERE user_id = ?",
            (json_str, now_str, current_user["id"])
        )
    else:
        await db.execute(
            "INSERT INTO user_settings (user_id, settings_json, updated_at) VALUES (?, ?, ?)",
            (current_user["id"], json_str, now_str)
        )

    return {"status": "success", "message": "Settings saved successfully."}
