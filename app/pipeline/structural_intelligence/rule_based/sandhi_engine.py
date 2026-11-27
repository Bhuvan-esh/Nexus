from typing import Optional, Tuple, Dict, Any
from app.core.constants import KANNADA_VIRAMA
from app.pipeline.structural_intelligence.rule_based.phonetic_rules import (
    SWARA_TO_MATRA,
    MATRA_TO_SWARA,
    ALL_SWARAS,
    ALL_MATRAS,
)

class SandhiEngine:
    """
    Morphophonological Sandhi analyzer and synthesizer for Kannada.
    Supports Lopa, Aagama, and Aadesha Sandhi transformations.
    """

    # Vowels triggering Ya-karagama vs Va-karagama
    YA_AAGAMA_TRIGGERS = {"ಇ", "ಈ", "ಎ", "ಏ", "ಐ", "\u0CBF", "\u0CC0", "\u0CC6", "\u0CC7", "\u0CC8"}
    VA_AAGAMA_TRIGGERS = {"ಅ", "ಆ", "ಉ", "ಊ", "ಋ", "ಒ", "ಓ", "ಔ", "\u0CBE", "\u0CC1", "\u0CC2", "\u0CC3", "\u0CCA", "\u0CCB", "\u0CCC"}

    # Aadesha transformations (ಕ/ತ/ಪ -> ಗ/ದ/ಬ)
    AADESHA_MAP = {
        "ಕ": "ಗ",
        "ತ": "ದ",
        "ಪ": "ಬ",
    }

    @classmethod
    def apply_lopa_sandhi(cls, p1_consonant: str, p1_vowel: str, p2_vowel: str, p2_remainder: str) -> Optional[str]:
        """
        Lopa Sandhi: First vowel drops, second vowel joins first consonant base.
        E.g., ಮಾತ(ಉ) + ಇಲ್ಲ -> ಮಾತ(್) + ಇ + ಲ್ಲ = ಮಾತಿಲ್ಲ
        """
        matra = SWARA_TO_MATRA.get(p2_vowel, "")
        return f"{p1_consonant}{matra}{p2_remainder}"

    @classmethod
    def apply_aagama_sandhi(cls, p1_full: str, last_vowel: str, p2_vowel: str, p2_remainder: str) -> Optional[str]:
        """
        Aagama Sandhi: 'ಯ' or 'ವ' is inserted between the two vowels.
        E.g., ಮನೆ + ಅನ್ನು -> ಮನೆಯನ್ನು (ಯ-ಕಾರಾಗಮ)
              ಮರ + ಅನ್ನು -> ಮರವನ್ನು (ವ-ಕಾರಾಗಮ)
        """
        aagama_char = "ಯ" if last_vowel in cls.YA_AAGAMA_TRIGGERS else "ವ"
        matra = SWARA_TO_MATRA.get(p2_vowel, "")
        return f"{p1_full}{aagama_char}{matra}{p2_remainder}"

    @classmethod
    def apply_aadesha_sandhi(cls, p1_full: str, p2_initial_consonant: str, p2_remainder: str) -> Optional[str]:
        """
        Aadesha Sandhi: ಕ, ತ, ಪ in second word become ಗ, ದ, ಬ.
        E.g., ಮಳೆ + ಕಾಲ -> ಮಳೆಗಾಲ
              ಬೆಟ್ಟ + ತಾವರೆ -> ಬೆಟ್ಟದಾವರೆ
              ಕಣ್ + ಪನಿ -> ಕಣ್ಬನಿ
        """
        if p2_initial_consonant in cls.AADESHA_MAP:
            new_consonant = cls.AADESHA_MAP[p2_initial_consonant]
            return f"{p1_full}{new_consonant}{p2_remainder}"
        return None

    @classmethod
    def synthesize_compound(cls, word1: str, word2: str, rule: str = "auto") -> Dict[str, Any]:
        """
        Synthesizes two Kannada words into a compound word using grammatical Sandhi rules.
        """
        if not word1 or not word2:
            return {"result": word1 + word2, "sandhi": "none"}

        # Extract last phoneme of word1
        last_char = word1[-1]
        p2_initial = word2[0]
        p2_remainder = word2[1:]

        # Case 1: Word 2 starts with Swara (Vowel) -> Lopa or Aagama Sandhi
        if p2_initial in ALL_SWARAS:
            if rule in ("auto", "aagama"):
                res = cls.apply_aagama_sandhi(word1, last_char, p2_initial, p2_remainder)
                return {"result": res, "sandhi": "aagama"}
            elif rule == "lopa":
                # Strip last matra from word1 if any
                p1_base = word1[:-1] if last_char in ALL_MATRAS else word1
                res = cls.apply_lopa_sandhi(p1_base, last_char, p2_initial, p2_remainder)
                return {"result": res, "sandhi": "lopa"}

        # Case 2: Word 2 starts with Vyanjana (Consonant) -> Aadesha Sandhi check
        if p2_initial in cls.AADESHA_MAP:
            res = cls.apply_aadesha_sandhi(word1, p2_initial, p2_remainder)
            if res:
                return {"result": res, "sandhi": "aadesha"}

        return {"result": word1 + word2, "sandhi": "prakruti"}
