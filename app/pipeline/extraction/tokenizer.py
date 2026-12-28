import re
from typing import List, Dict, Any
from app.core.constants import (
    KANNADA_VIRAMA,
    KANNADA_ANUSVARA,
    KANNADA_VISARGA,
    ZWJ,
    ZWNJ,
)

class AksharaTokenizer:
    """
    Orthographic Syllable (Akshara) and Entity Tokenizer for Kannada and Romanized text.
    Correctly segments complex Indic consonant conjuncts (ottakshara), matras, and modifiers.
    """

    # Unicode ranges
    # Kannada Independent Vowels: U+0C85 - U+0C94, U+0CE0, U+0CE1
    VOWEL_PATTERN = r"[\u0C85-\u0C94\u0CE0\u0CE1]"
    # Kannada Consonants: U+0C95 - U+0CB9, U+0CDE
    CONSONANT_PATTERN = r"[\u0C95-\u0CB9\u0CDE]"
    # Kannada Dependent Vowel Signs (Matras): U+0CBE - U+0CCC, U+0CD5, U+0CD6, U+0CE2, U+0CE3
    MATRA_PATTERN = r"[\u0CBE-\u0CCC\u0CD5\u0CD6\u0CE2\u0CE3]"
    # Modifiers: Anusvara & Visarga
    MODIFIER_PATTERN = f"[{KANNADA_ANUSVARA}{KANNADA_VISARGA}]"
    # Virama (Halant)
    VIRAMA_PATTERN = f"{KANNADA_VIRAMA}(?:[{ZWJ}{ZWNJ}])?"

    # Regex for a complete Kannada Akshara:
    # 1. Consonant (+ Virama + Consonant)* (+ Matra)? (+ Modifier)?
    # 2. Independent Vowel (+ Modifier)?
    # 3. Isolated Virama / Chillu / Other
    KANNADA_AKSHARA_REGEX = re.compile(
        f"(?:"
        f"(?:{CONSONANT_PATTERN}(?:{VIRAMA_PATTERN}{CONSONANT_PATTERN})*(?:{MATRA_PATTERN})?(?:{MODIFIER_PATTERN})?)"
        f"|(?:{VOWEL_PATTERN}(?:{MODIFIER_PATTERN})?)"
        f"|[\u0C80-\u0CFF]"
        f")"
    )

    # Named Entity / Non-transliterable tokens regex: URLs, Emails, Numbers, Mentions
    # URLs and e-mail addresses end before trailing sentence punctuation
    # ("https://x.com," keeps the comma outside the protected span).
    URL_REGEX = r"(?:https?://|www\.)\S*[^\s.,;:!?)\]}'\"]"
    EMAIL_REGEX = r"[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+(?:\.[a-zA-Z0-9-]+)+"
    NUMBER_REGEX = r"\b\d+(?:[\.,]\d+)*\b"
    PUNCT_REGEX = r"[^\w\s\u0C80-\u0CFF]"

    ENTITY_REGEX = re.compile(
        f"(?P<url>{URL_REGEX})|"
        f"(?P<email>{EMAIL_REGEX})|"
        f"(?P<number>{NUMBER_REGEX})|"
        f"(?P<punct>{PUNCT_REGEX})"
    )

    EMBEDDED_ENTITY_REGEX = re.compile(f"(?P<url>{URL_REGEX})|(?P<email>{EMAIL_REGEX})")

    # Word pieces inside a whitespace-free chunk: Latin words (with internal
    # apostrophes), Kannada runs, numbers, or single other characters.
    PIECE_REGEX = re.compile(
        r"[A-Za-z]+(?:['\u2019][A-Za-z]+)*|[\u0C80-\u0CFF\u200c\u200d]+|\d+(?:[.,]\d+)*|[^\sA-Za-z\d\u0C80-\u0CFF]|[^\s]"
    )

    @classmethod
    def tokenize_aksharas(cls, kannada_word: str) -> List[str]:
        """
        Splits a single Kannada word into its constituent orthographic syllables (Aksharas).
        E.g. 'ನಮಸ್ಕಾರ' -> ['ನ', 'ಮ', 'ಸ್ಕಾ', 'ರ']
        """
        if not kannada_word:
            return []
        return cls.KANNADA_AKSHARA_REGEX.findall(kannada_word)

    @classmethod
    def tokenize_text(cls, text: str) -> List[Dict[str, Any]]:
        """
        Tokenizes an entire sentence or document into structured tokens:
        Marks each token as 'word', 'number', 'url', 'email', 'punct', or 'whitespace',
        and breaks native Kannada words into aksharas.
        """
        tokens: List[Dict[str, Any]] = []
        if not text:
            return tokens

        # Tokenize by splitting into words and non-word characters
        raw_tokens = re.findall(r"\S+|\s+", text)

        for raw in raw_tokens:
            if raw.isspace():
                tokens.append({"type": "whitespace", "value": raw})
                continue

            # URLs / e-mails embedded in a chunk with surrounding punctuation:
            # protect them and tokenize the rest of the chunk normally.
            embedded = cls.EMBEDDED_ENTITY_REGEX.search(raw)
            if embedded and not cls.ENTITY_REGEX.fullmatch(raw):
                before, entity, after = raw[: embedded.start()], embedded.group(0), raw[embedded.end():]
                if before:
                    tokens.extend(cls.tokenize_text(before))
                tokens.append({"type": embedded.lastgroup, "value": entity, "transliterable": False})
                if after:
                    tokens.extend(cls.tokenize_text(after))
                continue

            # Check if it matches an entity
            entity_match = cls.ENTITY_REGEX.fullmatch(raw)
            if entity_match:
                kind = entity_match.lastgroup or "entity"
                tokens.append({"type": kind, "value": raw, "transliterable": False})
                continue

            # Split punctuation off words ("Hello," -> "Hello" + ","); the pieces
            # concatenate back to the original chunk, so spacing is preserved.
            for piece in cls.PIECE_REGEX.findall(raw):
                if cls.ENTITY_REGEX.fullmatch(piece):
                    kind = cls.ENTITY_REGEX.fullmatch(piece).lastgroup or "entity"
                    tokens.append({"type": kind, "value": piece, "transliterable": False})
                elif any("\u0C80" <= ch <= "\u0CFF" for ch in piece):
                    tokens.append({
                        "type": "word",
                        "script": "kn",
                        "value": piece,
                        "aksharas": cls.tokenize_aksharas(piece),
                        "transliterable": True,
                    })
                else:
                    tokens.append({
                        "type": "word",
                        "script": "latn",
                        "value": piece,
                        "transliterable": True,
                    })

        return tokens
