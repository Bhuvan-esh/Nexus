from typing import List, Dict, Any, Tuple
from app.core.constants import (
    ConfidenceTier,
    ActionTier,
    THRESHOLD_HIGH,
    THRESHOLD_MEDIUM,
)
from app.schemas.response import TransliterationCandidate
from app.pipeline.postprocessor.confidence_scorer import ConfidenceScorer

class VerificationRouter:
    """
    Verification and Action Routing Engine.
    Triages transliteration results into High, Medium, or Low confidence tiers,
    and assigns the corresponding routing action (Accept, Alternatives, Manual Verification).
    """

    @classmethod
    def route(cls, fused_candidates: List[Dict[str, Any]]) -> Tuple[str, float, ConfidenceTier, ActionTier, List[TransliterationCandidate]]:
        """
        Routes fused candidates into verified tiers.
        Returns: (primary_text, calibrated_confidence, confidence_tier, action_tier, alternatives)
        """
        if not fused_candidates:
            return "", 0.10, ConfidenceTier.LOW, ActionTier.MANUAL_VERIFICATION, []

        top_cand = fused_candidates[0]
        primary_text = top_cand["text"]
        primary_confidence = ConfidenceScorer.calibrate(top_cand)

        # Calibrate and prepare alternative candidates (up to top 3 alternatives)
        alternatives: List[TransliterationCandidate] = []
        for cand in fused_candidates[1:4]:
            alt_conf = ConfidenceScorer.calibrate(cand)
            source_label = "+".join(cand.get("sources", ["fused"]))
            alternatives.append(
                TransliterationCandidate(
                    text=cand["text"],
                    confidence=alt_conf,
                    source=source_label
                )
            )

        # Assign Confidence & Action Tiers
        if primary_confidence >= THRESHOLD_HIGH:
            conf_tier = ConfidenceTier.HIGH
            action = ActionTier.ACCEPT
        elif primary_confidence >= THRESHOLD_MEDIUM:
            conf_tier = ConfidenceTier.MEDIUM
            action = ActionTier.ALTERNATIVES
        else:
            conf_tier = ConfidenceTier.LOW
            action = ActionTier.MANUAL_VERIFICATION

        return primary_text, primary_confidence, conf_tier, action, alternatives
