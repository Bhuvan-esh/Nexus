from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field
from app.core.constants import ConfidenceTier, ActionTier, LanguageCode

class TransliterationCandidate(BaseModel):
    text: str = Field(..., description="Candidate transliterated string")
    confidence: float = Field(..., ge=0.0, le=1.0, description="Calibrated confidence score between 0.0 and 1.0")
    source: str = Field("base", description="Engines supporting the candidate, joined with '+' (phonetic, prism, stair)")
    features: Optional[Dict[str, float]] = Field(None, description="Per-engine fusion features P (phonetic), L (STAIR), X (PRISM)")
    fused_score: Optional[float] = Field(None, description="Weighted fusion score used for ranking")


class WordResult(BaseModel):
    index: int = Field(..., description="Index of the token in `tokens`")
    source: str = Field(..., description="Original input word (preserved exactly)")
    kannada: str = Field(..., description="Selected Kannada spelling (source text if nothing could be generated)")
    confidence: float = Field(..., ge=0.0, le=1.0)
    confidence_tier: ConfidenceTier
    alternatives: List[TransliterationCandidate] = Field(default_factory=list)
    features: Dict[str, float] = Field(default_factory=dict)
    sources: List[str] = Field(default_factory=list)
    provenance: Dict[str, Any] = Field(default_factory=dict)
    pronunciation: Dict[str, Any] = Field(default_factory=dict, description="Engine 1 diagnostics (G2P source, phonemes)")
    ambiguous: bool = Field(False, description="True when the runner-up is close to the selected spelling")
    warnings: List[str] = Field(default_factory=list)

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
    words: List[WordResult] = Field(default_factory=list, description="Per-word results with ranked alternatives and provenance")
    engines: Dict[str, Any] = Field(default_factory=dict, description="Availability of the phonetic, PRISM and STAIR engines")
    warnings: List[str] = Field(default_factory=list)
    cache_hit: Optional[bool] = Field(None, description="True when served from the response cache")

class HealthResponse(BaseModel):
    status: str = "ok"
    version: str
    environment: str
    services: Dict[str, str] = Field(default_factory=dict)
