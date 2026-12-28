from typing import Annotated, Optional, List
from pydantic import BaseModel, Field

from app.core.config import settings

# One request text: 1..NEXUS_MAX_INPUT_CHARS characters (validated per batch item too).
RequestText = Annotated[str, Field(min_length=1, max_length=settings.MAX_INPUT_CHARS)]

class TransliterationRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=settings.MAX_INPUT_CHARS, description="Raw input text to process (original whitespace and Kannada text are preserved)")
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
    texts: List[RequestText] = Field(..., min_length=1, max_length=settings.MAX_BATCH_ITEMS, description="Texts to transliterate in order")
    source_language: Optional[str] = None
    target_language: str = "kn"
