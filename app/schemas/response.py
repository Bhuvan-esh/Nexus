from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field
from app.core.constants import ConfidenceTier, ActionTier, LanguageCode

class TransliterationCandidate(BaseModel):
    text: str = Field(..., description="Candidate transliterated string")
    confidence: float = Field(..., ge=0.0, le=1.0, description="Calibrated confidence score between 0.0 and 1.0")
    source: str = Field("base", description="Engine producing candidate (base, rule, attention, stair, fused)")

class TransliterationResponse(BaseModel):
    input_text: str = Field(..., description="Original raw input text")
    normalized_text: str = Field(..., description="Cleaned and Unicode NFC normalized input")
    detected_language: LanguageCode = Field(..., description="Detected language code")
    language_confidence: float = Field(..., description="Language classification confidence")
    primary_output: str = Field(..., description="Best candidate transliteration output")
    confidence: float = Field(..., ge=0.0, le=1.0, description="Confidence of primary candidate")
    confidence_tier: ConfidenceTier = Field(..., description="Confidence classification tier (high, medium, low)")
    action: ActionTier = Field(..., description="Recommended routing action (accept, alternatives, manual_verification)")
    alternatives: List[TransliterationCandidate] = Field(default_factory=list, description="Ordered fallback candidates")
    tokens: List[Dict[str, Any]] = Field(default_factory=list, description="Extracted tokens with Akshara segmentation")
    latency_ms: float = Field(..., description="End-to-end processing latency in milliseconds")

class HealthResponse(BaseModel):
    status: str = "ok"
    version: str
    environment: str
    services: Dict[str, str] = Field(default_factory=dict)
