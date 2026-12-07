from collections import defaultdict
from typing import Dict, Set, Tuple, Optional, Any, List
from app.pipeline.preprocessor.normalizer import KannadaNormalizer
from app.pipeline.structural_intelligence.rule_based.validator import PhoneticValidator
from app.pipeline.structural_intelligence.rule_based.phonetic_rules import ALL_VYANJANAS
from app.pipeline.preprocessor.transliteration_base import BaseTransliterationEngine

class QuarantineValidator:
    """
    Background Validation Worker Engine.
    Processes quarantined user corrections through three strict gates:
    Gate A: Phonetic and orthographic sanity check.
    Gate B: Multi-user consensus threshold gating.
    Gate C: STAIR Table of Contents slot resolution.
    """

    def __init__(self, consensus_threshold: int = 2):
        self.consensus_threshold = consensus_threshold
        # Map: (input_token, corrected_token) -> Set[session_id]
        self._consensus_registry: Dict[Tuple[str, str], Set[str]] = defaultdict(set)

    def validate_phonetic_sanity(self, input_text: str, corrected_text: str) -> Tuple[bool, str]:
        """
        Gate A:
        1. Ensures the correction is valid, non-empty Kannada text with clean orthography.
        2. Rejects spam or arbitrary text that bears no phonetic similarity to input.
        """
        norm_corrected = KannadaNormalizer.normalize(corrected_text)
        if not norm_corrected:
            return False, "Correction is empty or whitespace"

        # Check orthographic legality
        is_ortho_valid, violations = PhoneticValidator.validate_orthography(norm_corrected)
        if not is_ortho_valid:
            return False, f"Illegal orthography: {', '.join(violations)}"

        # Phonetic correlation check: compare consonant skeletal structures
        base_trans = BaseTransliterationEngine.transliterate_word(input_text)
        if base_trans:
            base_cons = [ch for ch in base_trans if ch in ALL_VYANJANAS]
            corr_cons = [ch for ch in norm_corrected if ch in ALL_VYANJANAS]

            if base_cons and corr_cons:
                overlap = len(set(base_cons) & set(corr_cons)) / max(len(set(base_cons)), len(set(corr_cons)))
                first_match = base_cons[0] == corr_cons[0]

                if not first_match and overlap < 0.35:
                    return False, "Phonetic disconnect between input and correction (possible vandalism/spam)"

        return True, "Passed phonetic sanity check"

    def record_and_check_consensus(self, input_text: str, corrected_text: str, session_id: Optional[str]) -> Tuple[bool, int]:
        """
        Gate B:
        Requires at least `consensus_threshold` distinct sessions confirming the exact correction.
        """
        key = (input_text.strip().lower(), KannadaNormalizer.normalize(corrected_text))
        sess = session_id or "default_user"
        self._consensus_registry[key].add(sess)

        count = len(self._consensus_registry[key])
        has_reached_consensus = count >= self.consensus_threshold
        return has_reached_consensus, count

    def resolve_toc_slot(self, input_text: str, corrected_text: str, category_hint: Optional[str] = None) -> str:
        """
        Gate C:
        Resolves the exact hierarchical path in the STAIR ToC tree where this entity belongs.
        """
        if category_hint and "/" in category_hint:
            return category_hint.strip("/")

        # Infer category based on known heuristics
        input_lower = input_text.lower()
        if any(w in input_lower for w in ("halli", "pura", "nagara", "ooru", "district", "city")):
            return "geography/places/verified"
        if any(w in input_lower for w in ("habba", "utsava", "pooje")):
            return "culture/festivals/verified"

        # Default safe lexical namespace
        return "lexicon/general/user_verified"

    def process_quarantine_event(self, event: Dict[str, Any]) -> Dict[str, Any]:
        """
        Processes a single quarantined event through all three gates.
        """
        input_text = event.get("input_text", "")
        corrected_text = event.get("corrected_text", "")
        session_id = event.get("session_id", None)
        category_hint = event.get("category_hint", None)

        # Gate A: Phonetic Sanity
        sanity_ok, sanity_msg = self.validate_phonetic_sanity(input_text, corrected_text)
        if not sanity_ok:
            return {
                "status": "rejected",
                "gate": "phonetic_sanity",
                "reason": sanity_msg,
                "event": event
            }

        # Gate B: Consensus Gating
        consensus_reached, count = self.record_and_check_consensus(input_text, corrected_text, session_id)
        if not consensus_reached:
            return {
                "status": "pending_consensus",
                "current_count": count,
                "required": self.consensus_threshold,
                "event": event
            }

        # Gate C: ToC Slot Placement
        toc_slot = self.resolve_toc_slot(input_text, corrected_text, category_hint)

        return {
            "status": "approved",
            "toc_slot": toc_slot,
            "input_text": input_text,
            "canonical_kannada": KannadaNormalizer.normalize(corrected_text),
            "event": event
        }

quarantine_validator = QuarantineValidator(consensus_threshold=2)
