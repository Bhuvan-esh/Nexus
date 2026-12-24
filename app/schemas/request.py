from typing import Optional, List
from pydantic import BaseModel, Field

class TransliterationRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=5000, description="Raw input text to process")
    source_language: Optional[str] = Field(None, description="Optional explicit language hint (e.g. 'kn-Latn', 'kn', 'en')")
    target_language: str = Field("kn", description="Target language code, default 'kn'")
    session_id: Optional[str] = Field(None, description="Optional client/session identifier for context tracking")

    model_config = {
        "json_schema_extra": {
            "example": {
                "text": "namaskara karnataka",
                "source_language": "kn-Latn",
                "target_language": "kn",
                "session_id": "sess-user-001"
            }
        }
    }

class BatchTransliterationRequest(BaseModel):
    texts: List[str] = Field(..., min_items=1, max_items=100, description="List of texts to transliterate in batch")
    source_language: Optional[str] = None
    target_language: str = "kn"
