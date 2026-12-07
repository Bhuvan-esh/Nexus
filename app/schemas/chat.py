from typing import Optional, List
from pydantic import BaseModel

class ChatMessageCreate(BaseModel):
    input_text: str
    transliterated_text: str
    confidence: Optional[float] = 1.0
    confidence_tier: Optional[str] = "high"
    session_id: Optional[str] = None

class ChatMessageResponse(BaseModel):
    id: str
    user_id: Optional[str] = None
    session_id: Optional[str] = None
    input_text: str
    transliterated_text: str
    confidence: Optional[float] = 1.0
    confidence_tier: Optional[str] = "high"
    created_at: str

class SavedPhraseCreate(BaseModel):
    kannada_text: str
    english_text: str
    category: Optional[str] = "general"

class SavedPhraseResponse(BaseModel):
    id: str
    user_id: str
    kannada_text: str
    english_text: str
    category: str
    created_at: str
