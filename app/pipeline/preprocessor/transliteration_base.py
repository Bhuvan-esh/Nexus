import re
from typing import List, Tuple, Dict
from app.core.constants import KANNADA_VIRAMA, KANNADA_ANUSVARA, KANNADA_VISARGA

class BaseTransliterationEngine:
    """
    Deterministic Phonetic Transliteration Engine (Roman / Latin -> Kannada Script).
    Implements a greedy longest-prefix phonetic parser supporting ITRANS and Baraha-like schemes,
    with an embedded fast-lookup table for high-frequency vocabulary.
    """

    # Common high-frequency words for instantaneous zero-ambiguity transliteration
    COMMON_WORDS = {
        "kannada": "ಕನ್ನಡ",
        "karnataka": "ಕರ್ನಾಟಕ",
        "bengaluru": "ಬೆಂಗಳೂರು",
        "namaskara": "ನಮಸ್ಕಾರ",
        "swalpa": "ಸ್ವಲ್ಪ",
        "tumba": "ತುಂಬಾ",
        "thumba": "ತುಂಬಾ",
        "hegiddeera": "ಹೇಗಿದ್ದೀರಾ",
        "oota": "ಊಟ",
        "neeru": "ನೀರು",
        "mane": "ಮನೆ",
        "ooru": "ಊರು",
        "kelasa": "ಕೆಲಸ",
        "dhanyavada": "ಧನ್ಯವಾದ",
        "shubhadina": "ಶುಭದಿನ",
    }

    # Independent Vowels (ಸ್ವರಗಳು)
    INDEPENDENT_VOWELS = {
        "a": "\u0C85",    # ಅ
        "aa": "\u0C86",   # ಆ
        "A": "\u0C86",    # ಆ
        "i": "\u0C87",    # ಇ
        "ee": "\u0C88",   # ಈ
        "ii": "\u0C88",   # ಈ
        "I": "\u0C88",    # ಈ
        "u": "\u0C89",    # ಉ
        "oo": "\u0C8A",   # ಊ
        "uu": "\u0C8A",   # ಊ
        "U": "\u0C8A",    # ಊ
        "ru": "\u0C8B",   # ಋ
        "Ru": "\u0C8B",   # ಋ
        "e": "\u0C8E",    # ಎ (Short)
        "E": "\u0C8F",    # ಏ (Long)
        "ai": "\u0C90",   # ಐ
        "o": "\u0C92",    # ಒ (Short)
        "O": "\u0C93",    # ಓ (Long)
        "au": "\u0C94",   # ಔ
        "ou": "\u0C94",   # ಔ
    }

    # Dependent Vowel Signs (ಮಾತ್ರೆಗಳು)
    DEPENDENT_MATRAS = {
        "a": "",          # Inherent vowel
        "aa": "\u0CBE",   # ಾ
        "A": "\u0CBE",    # ಾ
        "i": "\u0CBF",    # ಿ
        "ee": "\u0CC0",   # ೀ
        "ii": "\u0CC0",   # ೀ
        "I": "\u0CC0",    # ೀ
        "u": "\u0CC1",    # ು
        "uu": "\u0CC2",   # ೂ
        "oo": "\u0CC2",   # ೂ
        "U": "\u0CC2",    # ೂ
        "ru": "\u0CC3",   # ೃ
        "Ru": "\u0CC3",   # ೃ
        "e": "\u0CC6",    # ೆ (Short)
        "E": "\u0CC7",    # ೇ (Long)
        "ai": "\u0CC8",   # ೈ
        "o": "\u0CCA",    # ೊ (Short)
        "O": "\u0CCB",    # ೋ (Long)
        "au": "\u0CCC",   # ೌ
        "ou": "\u0CCC",   # ೌ
    }

    # Consonants (ವ್ಯಂಜನಗಳು - bare consonant without inherent vowel)
    CONSONANTS = {
        "k": "\u0C95",    # ಕ
        "kh": "\u0C96",   # ಖ
        "g": "\u0C97",    # ಗ
        "gh": "\u0C98",   # ಘ
        "ng": "\u0C99",   # ಙ
        "ch": "\u0C9A",   # ಚ
        "chh": "\u0C9B",  # ಛ
        "Ch": "\u0C9B",   # ಛ
        "c": "\u0C9A",    # ಚ
        "j": "\u0C9C",    # ಜ
        "jh": "\u0C9D",   # ಝ
        "ny": "\u0C9E",   # ಞ
        "T": "\u0C9F",    # ಟ (Retroflex)
        "Th": "\u0CA0",   # ಠ
        "D": "\u0CA1",    # ಡ
        "Dh": "\u0CA2",   # ಢ
        "N": "\u0CA3",    # ಣ
        "t": "\u0CA4",    # ತ (Dental)
        "th": "\u0CA5",   # ಥ
        "d": "\u0CA6",    # ದ
        "dh": "\u0CA7",   # ಧ
        "n": "\u0CA8",    # ನ
        "p": "\u0CAB",    # ಪ
        "ph": "\u0CAC",   # ಫ
        "f": "\u0CAC",    # ಫ
        "b": "\u0CAD",    # ಬ
        "bh": "\u0CAE",   # ಭ
        "m": "\u0CAF",    # ಮ
        "y": "\u0CB0",    # ಯ
        "r": "\u0CB1",    # ರ
        "l": "\u0CB2",    # ಲ
        "v": "\u0CB5",    # ವ
        "w": "\u0CB5",    # ವ
        "sh": "\u0CB6",   # ಶ
        "Sh": "\u0CB7",   # ಷ
        "ss": "\u0CB7",   # ಷ
        "s": "\u0CB8",    # ಸ
        "h": "\u0CB9",    # ಹ
        "L": "\u0CB3",    # ಳ
        "ld": "\u0CB3",   # ಳ
        "ll": "\u0CB3",   # ಳ
    }

    _SORTED_VOWELS = sorted(INDEPENDENT_VOWELS.keys(), key=lambda x: -len(x))
    _SORTED_MATRAS = sorted(DEPENDENT_MATRAS.keys(), key=lambda x: -len(x))
    _SORTED_CONSONANTS = sorted(CONSONANTS.keys(), key=lambda x: -len(x))

    @classmethod
    def transliterate_word(cls, word: str) -> str:
        """
        Transliterates a single Romanized Kannada word into native Kannada script.
        """
        if not word:
            return ""

        lower_w = word.lower()
        if lower_w in cls.COMMON_WORDS:
            return cls.COMMON_WORDS[lower_w]

        output: List[str] = []
        i = 0
        n = len(word)

        while i < n:
            # 1. Match Consonant cluster or single consonant
            matched_consonant = None
            for c_key in cls._SORTED_CONSONANTS:
                if word.startswith(c_key, i):
                    matched_consonant = c_key
                    break

            if matched_consonant:
                i += len(matched_consonant)
                consonant_char = cls.CONSONANTS[matched_consonant]

                # Check if followed by vowel/matra
                matched_matra = None
                for m_key in cls._SORTED_MATRAS:
                    if word.startswith(m_key, i):
                        matched_matra = m_key
                        break

                if matched_matra:
                    i += len(matched_matra)
                    matra_char = cls.DEPENDENT_MATRAS[matched_matra]
                    output.append(f"{consonant_char}{matra_char}")
                else:
                    # No vowel follows: check if conjunct formation
                    if i < n and any(word.startswith(c, i) for c in cls._SORTED_CONSONANTS):
                        output.append(f"{consonant_char}{KANNADA_VIRAMA}")
                    else:
                        output.append(consonant_char)
                continue

            # 2. Match Independent Vowel
            matched_vowel = None
            for v_key in cls._SORTED_VOWELS:
                if word.startswith(v_key, i):
                    matched_vowel = v_key
                    break

            if matched_vowel:
                i += len(matched_vowel)
                output.append(cls.INDEPENDENT_VOWELS[matched_vowel])
                continue

            # 3. Fallback for untransliterable characters
            output.append(word[i])
            i += 1

        res = "".join(output)
        res = re.sub(f"{KANNADA_VIRAMA}+", KANNADA_VIRAMA, res)
        return res

    @classmethod
    def transliterate(cls, text: str) -> str:
        """
        Transliterates a full sentence while preserving whitespace and punctuation.
        """
        if not text:
            return ""

        words_and_spaces = re.findall(r"\w+|\W+", text)
        result = []
        for piece in words_and_spaces:
            if piece.isalnum():
                result.append(cls.transliterate_word(piece))
            else:
                result.append(piece)

        return "".join(result)
