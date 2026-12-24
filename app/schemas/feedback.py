import time
from enum import Enum
from typing import Optional, Dict, Any
from pydantic import BaseModel, Field

class FeedbackType(str, Enum):
    ACCEPTED_ALTERNATIVE = "accepted_alternative"
    MANUAL_CORRECTION = "manual_correction"
    REJECTION = "rejection"

class FeedbackRequest(BaseModel):
    input_text: str = Field(..., min_length=1, max_length=1000, description="Original input text or token")
    predicted_text: str = Field(..., description="System's primary transliteration output")
    corrected_text: str = Field(..., min_length=1, max_length=1000, description="User's intended/corrected Kannada text")
    feedback_type: FeedbackType = Field(default=FeedbackType.MANUAL_CORRECTION, description="Type of feedback submitted")
    category_hint: Optional[str] = Field(None, description="Optional domain or ToC category hint (e.g. 'geography/districts')")
    session_id: Optional[str] = Field(None, description="Session ID of the submitting client")
    user_id: Optional[str] = Field(None, description="Optional user ID if authenticated")

    model_config = {
        "json_schema_extra": {
            "example": {
                "input_text": "bengaluru",
                "predicted_text": "ಬೆಂಗಳುರು",
                "corrected_text": "ಬೆಂಗಳೂರು",
                "feedback_type": "manual_correction",
                "category_hint": "geography/districts",
                "session_id": "sess-user-001"
            }
        }
    }

class FeedbackResponse(BaseModel):
    status: str = Field("quarantined", description="Processing state of submitted feedback")
    tracking_id: str = Field(..., description="Unique event tracking ID in quarantine log")
    message: str = Field("Feedback quarantined safely for background verification and ToC slot placement.")
    timestamp: float = Field(default_factory=time.time)
