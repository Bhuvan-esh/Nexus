import re
from typing import List, Dict, Any, Tuple
from app.core.constants import KANNADA_VIRAMA, KANNADA_ANUSVARA, KANNADA_VISARGA
from app.pipeline.extraction.tokenizer import AksharaTokenizer
from app.pipeline.structural_intelligence.rule_based.phonetic_rules import (
    ALL_SWARAS,
    ALL_MATRAS,
    ALL_VYANJANAS,
    ASPIRATION_MAP,
    REVERSE_ASPIRATION_MAP,
    VOWEL_LENGTHENING_MAP,
    REVERSE_VOWEL_LENGTHENING_MAP,
)

class PhoneticValidator:
    """
    Phonetic and Morphological Validation Engine for Kannada tokens and transliteration candidates.
    Evaluates phonological plausibility and enumerates valid orthographic candidate variations.
    """

    # Illegal or anomalous character sequences in standard Kannada orthography
    ILLEGAL_PATTERNS = [
        re.compile(f"{KANNADA_VIRAMA}{{2,}}"),                 # Double virama: ್್
        re.compile(f"[{KANNADA_ANUSVARA}{KANNADA_VISARGA}]{{2,}}"), # Double modifier: ಂಂ or ಃಃ
        re.compile(f"^{KANNADA_VIRAMA}"),                       # Word-initial virama: ್...
        re.compile(f"[{''.join(ALL_MATRAS)}]{KANNADA_VIRAMA}"),  # Matra followed by virama: ಾ್
    ]

    @classmethod
    def validate_orthography(cls, word: str) -> Tuple[bool, List[str]]:
        """
        Validates whether a Kannada word strictly adheres to orthographic formation rules.
        Returns (is_valid, list_of_violations).
        """
        if not word:
            return False, ["empty_string"]

        violations: List[str] = []
        for pat in cls.ILLEGAL_PATTERNS:
            if pat.search(word):
                violations.append(f"illegal_sequence: {pat.pattern}")

        # Akshara-level sanity
        aksharas = AksharaTokenizer.tokenize_aksharas(word)
        if not aksharas and any("\u0C80" <= ch <= "\u0CFF" for ch in word):
            violations.append("failed_akshara_decomposition")

        return len(violations) == 0, violations

    @classmethod
    def generate_phonetic_variants(cls, base_kannada: str) -> List[str]:
        """
        Derives plausible phonetic variants by systematically toggling:
        1. Vowel length (Hrasva <-> Deergha: e.g., ೆ <-> ೇ, ಿ <-> ೀ, ು <-> ೂ)
        2. Consonant aspiration (Alpaprana <-> Mahaprana: e.g., ಕ <-> ಖ, ಗ <-> ಘ)
        """
        variants = set()
        if not base_kannada:
            return []

        # 1. Toggle vowel lengths
        for short_v, long_v in VOWEL_LENGTHENING_MAP.items():
            if short_v in base_kannada:
                variants.add(base_kannada.replace(short_v, long_v))
            if long_v in base_kannada:
                variants.add(base_kannada.replace(long_v, short_v))

        # 2. Toggle aspiration
        for alpa, maha in ASPIRATION_MAP.items():
            if alpa in base_kannada:
                variants.add(base_kannada.replace(alpa, maha, 1))
            if maha in base_kannada:
                variants.add(base_kannada.replace(maha, alpa, 1))

        # Filter out invalid orthographies
        valid_variants = [v for v in variants if v != base_kannada and cls.validate_orthography(v)[0]]
        return sorted(valid_variants)

    @classmethod
    def score_candidate(cls, roman_input: str, kannada_candidate: str) -> float:
        """
        Computes a rule-based phonetic validity score (0.0 to 1.0)
        evaluating orthographic correctness and length consistency.
        """
        is_valid, violations = cls.validate_orthography(kannada_candidate)
        if not is_valid:
            return 0.10

        score = 0.90
        # Penalty if disproportionately longer/shorter than Roman token
        len_ratio = len(kannada_candidate) / max(1, len(roman_input))
        if len_ratio > 2.0 or len_ratio < 0.3:
            score -= 0.25

        return max(0.10, min(1.0, round(score, 2)))
