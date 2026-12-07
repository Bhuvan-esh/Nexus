import re
from typing import Dict, Tuple
from app.core.constants import (
    LanguageCode,
    KANNADA_RANGE_START,
    KANNADA_RANGE_END,
)

class LanguageDetector:
    """
    Ultra-low-latency, rule & heuristic-based Language and Script Detector.
    Classifies text into:
    - KANNADA ('kn')
    - ROMANIZED_KANNADA ('kn-Latn')
    - ENGLISH ('en')
    - CODE_MIXED ('mixed')
    """

    # Common Romanized Kannada phoneme clusters, grammatical markers, and frequent words
    KANGLISH_MARKERS = {
        # Pronouns & interrogatives
        "naanu", "neenu", "naavu", "neevu", "yaaru", "yaavudu", "enu", "elli", "hege", "yaake",
        # Common greetings & discourse
        "namaskara", "namaste", "dhanyavada", "shubhadina", "houdu", "illa", "alla",
        # Common verbs & aspect markers
        "aayitha", "agide", "beku", "beda", "barutte", "baralla", "madu", "madi", "nodi", "heli",
        "ide", "ideya", "iddira", "hegiddeera", "oota", "neeru", "mane", "ooru", "kelasa",
        "kannada", "karnataka", "bengaluru", "bengalurinalli", "swalpa", "thumba", "tumba",
    }

    # Morphological suffix patterns in Romanized Kannada (e.g. -annu, -alli, -inda, -ge, -kke, -odhu, -utte)
    KANGLISH_SUFFIXES = (
        "annu", "alli", "inda", "ge", "kke", "odhu", "odu", "utte", "uthu", "thaare", "dare",
        "idde", "iddare", "anthe", "ante", "aagi", "agi", "amma", "appa", "annayya"
    )

    # Standard English stopwords
    ENGLISH_STOPWORDS = {
        "the", "be", "to", "of", "and", "a", "in", "that", "have", "i", "it", "for", "not",
        "on", "with", "he", "as", "you", "do", "at", "this", "but", "his", "by", "from",
        "they", "we", "say", "her", "she", "or", "an", "will", "my", "one", "all", "would",
        "there", "their", "what", "so", "up", "out", "if", "about", "who", "get", "which",
        "go", "me", "when", "make", "can", "like", "time", "no", "just", "him", "know", "take"
    }

    @classmethod
    def analyze_script_distribution(cls, text: str) -> Dict[str, float]:
        """Calculates script proportions across Unicode categories."""
        kn_count = 0
        latn_count = 0
        total_letters = 0

        for ch in text:
            if ch.isalpha():
                total_letters += 1
                code = ord(ch)
                if KANNADA_RANGE_START <= code <= KANNADA_RANGE_END:
                    kn_count += 1
                elif "a" <= ch.lower() <= "z":
                    latn_count += 1

        if total_letters == 0:
            return {"kn_ratio": 0.0, "latn_ratio": 0.0, "total_letters": 0}

        return {
            "kn_ratio": kn_count / total_letters,
            "latn_ratio": latn_count / total_letters,
            "total_letters": total_letters,
        }

    @classmethod
    def detect(cls, text: str) -> Tuple[LanguageCode, float]:
        """
        Detects language and returns (LanguageCode, confidence 0.0-1.0).
        """
        if not text or not text.strip():
            return LanguageCode.UNKNOWN, 0.0

        dist = cls.analyze_script_distribution(text)
        kn_ratio = dist["kn_ratio"]
        latn_ratio = dist["latn_ratio"]
        total_letters = dist["total_letters"]

        if total_letters == 0:
            return LanguageCode.UNKNOWN, 0.0

        # Scenario 1: Predominantly Kannada Unicode Script
        if kn_ratio >= 0.80:
            return LanguageCode.KANNADA, round(min(1.0, kn_ratio), 2)

        # Scenario 2: Code-mixed with Kannada script and Latin
        if kn_ratio >= 0.20 and latn_ratio >= 0.20:
            return LanguageCode.CODE_MIXED, 0.85

        # Scenario 3: Pure or Predominantly Latin Script -> Disambiguate English vs. Romanized Kannada
        if latn_ratio >= 0.70:
            words = [w.lower() for w in re.findall(r"\b[a-zA-Z]+\b", text)]
            if not words:
                return LanguageCode.ENGLISH, 0.50

            kanglish_score = 0
            english_score = 0

            for word in words:
                # Direct match check
                if word in cls.KANGLISH_MARKERS:
                    kanglish_score += 2.0
                elif any(word.endswith(suffix) and len(word) > len(suffix) + 2 for suffix in cls.KANGLISH_SUFFIXES):
                    kanglish_score += 1.0

                if word in cls.ENGLISH_STOPWORDS:
                    english_score += 1.5

            total_score = kanglish_score + english_score
            if total_score == 0:
                # Fallback heuristic: check phonotactics
                # Dravidian Romanizations frequently have vowel-ended words (a, e, i, o, u)
                vowel_ended = sum(1 for w in words if w[-1] in "aeiou")
                if vowel_ended / len(words) > 0.60:
                    return LanguageCode.ROMANIZED_KANNADA, 0.65
                return LanguageCode.ENGLISH, 0.60

            if kanglish_score > english_score:
                conf = min(0.95, 0.60 + (kanglish_score / (total_score + 1)) * 0.35)
                return LanguageCode.ROMANIZED_KANNADA, round(conf, 2)
            else:
                conf = min(0.95, 0.60 + (english_score / (total_score + 1)) * 0.35)
                return LanguageCode.ENGLISH, round(conf, 2)

        return LanguageCode.UNKNOWN, 0.30
