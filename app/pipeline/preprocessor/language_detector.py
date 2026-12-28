import re
from dataclasses import dataclass
from typing import Any, Dict, List, Tuple
from app.core.constants import (
    LanguageCode,
    KANNADA_RANGE_START,
    KANNADA_RANGE_END,
)


@dataclass(frozen=True)
class TokenLanguageProfile:
    """Token-level language summary of one tokenized input.

    Routing is decided per token, not per text: Kannada-script words are
    always preserved, Latin-script words are always transliterated, and
    protected spans (numbers, URLs, e-mails, punctuation) pass through. A
    Kannada sentence containing English names is therefore ``CODE_MIXED`` and
    its English words still reach the transliteration engines.
    """

    language: LanguageCode
    confidence: float
    kannada_words: int
    latin_words: int
    protected_tokens: int

    @property
    def needs_transliteration(self) -> bool:
        return self.latin_words > 0

    def as_dict(self) -> Dict[str, Any]:
        return {
            "language": self.language.value,
            "confidence": self.confidence,
            "kannada_words": self.kannada_words,
            "latin_words": self.latin_words,
            "protected_tokens": self.protected_tokens,
        }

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

    # ------------------------------------------------------------------
    # Token-level identification (used for routing)
    # ------------------------------------------------------------------

    @classmethod
    def latin_word_language(cls, word: str) -> LanguageCode:
        """Best-effort label of one Latin-script word: romanized Kannada or English.

        Informational only: both readings are generated by the phonetic engine,
        so the label never decides whether a word is transliterated.
        """
        lower = word.lower()
        if lower in cls.KANGLISH_MARKERS:
            return LanguageCode.ROMANIZED_KANNADA
        if lower in cls.ENGLISH_STOPWORDS:
            return LanguageCode.ENGLISH
        if any(lower.endswith(s) and len(lower) > len(s) + 2 for s in cls.KANGLISH_SUFFIXES):
            return LanguageCode.ROMANIZED_KANNADA
        return LanguageCode.ENGLISH

    @classmethod
    def profile_tokens(cls, tokens: List[Dict[str, Any]], text: str = "") -> TokenLanguageProfile:
        """Label every word token (``token["lang"]``) and summarize the input.

        * Kannada words only            -> ``KANNADA`` (input preserved)
        * Latin words only              -> text-level ``detect`` (English / romanized Kannada)
        * Kannada and Latin words       -> ``CODE_MIXED`` (Latin words transliterated)
        * no words (numbers, punctuation) -> ``UNKNOWN``
        """
        kannada = latin = protected = 0
        for token in tokens:
            if token.get("type") == "whitespace":
                continue
            if token.get("type") != "word" or not token.get("transliterable", False):
                protected += 1
                continue
            if token.get("script") == "kn":
                token["lang"] = LanguageCode.KANNADA.value
                kannada += 1
            elif token.get("script") == "latn":
                token["lang"] = cls.latin_word_language(token["value"]).value
                latin += 1
        if kannada and latin:
            # Confidence reflects how clearly both scripts are present.
            share = min(kannada, latin) / (kannada + latin)
            return TokenLanguageProfile(LanguageCode.CODE_MIXED, round(0.85 + 0.15 * min(1.0, 2 * share), 2),
                                        kannada, latin, protected)
        if kannada:
            language, confidence = cls.detect(text) if text else (LanguageCode.KANNADA, 1.0)
            if language != LanguageCode.KANNADA:
                language, confidence = LanguageCode.KANNADA, 0.9
            return TokenLanguageProfile(language, confidence, kannada, latin, protected)
        if latin:
            language, confidence = cls.detect(text) if text else (LanguageCode.ENGLISH, 0.5)
            if language in (LanguageCode.KANNADA, LanguageCode.CODE_MIXED, LanguageCode.UNKNOWN):
                language, confidence = LanguageCode.ENGLISH, 0.5
            return TokenLanguageProfile(language, confidence, kannada, latin, protected)
        return TokenLanguageProfile(LanguageCode.UNKNOWN, 0.0, kannada, latin, protected)
