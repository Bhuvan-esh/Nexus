import re
import unicodedata
from typing import Optional
from app.core.constants import (
    KANNADA_RANGE_START,
    KANNADA_RANGE_END,
    KANNADA_VIRAMA,
    KANNADA_ANUSVARA,
    KANNADA_VISARGA,
    ZWJ,
    ZWNJ,
)

class KannadaNormalizer:
    """
    Unicode Normalizer specifically engineered for Kannada and Indic text processing.
    Handles NFC normalization, ZWJ/ZWNJ sanitization, Kannada diacritic ordering,
    and whitespace/homoglyph cleanup.
    """

    HOMOGLYPH_MAP = {
        "‘": "'",
        "’": "'",
        "“": '"',
        "”": '"',
        "–": "-",
        "—": "-",
        "…": "...",
        "\u00A0": " ",  # Non-breaking space
        "\u2000": " ",  # En quad
        "\u2001": " ",  # Em quad
        "\u2002": " ",  # En space
        "\u2003": " ",  # Em space
        "\u2004": " ",  # Three-per-em space
        "\u2005": " ",  # Four-per-em space
        "\u2006": " ",  # Six-per-em space
        "\u2007": " ",  # Figure space
        "\u2008": " ",  # Punctuation space
        "\u2009": " ",  # Thin space
        "\u200A": " ",  # Hair space
        "\u202F": " ",  # Narrow no-break space
        "\u3000": " ",  # Ideographic space
    }

    MULTIPLE_SPACES_RE = re.compile(r"[ \t]+")

    @classmethod
    def is_kannada_char(cls, char: str) -> bool:
        """Checks if a single character falls into the Unicode Kannada block."""
        if not char:
            return False
        return KANNADA_RANGE_START <= ord(char) <= KANNADA_RANGE_END

    @classmethod
    def sanitize_zero_width_chars(cls, text: str) -> str:
        """
        Removes invalid ZWJ/ZWNJ characters.
        ZWJ / ZWNJ are only preserved in Kannada when directly preceded by a Virama (Halant).
        """
        result = []
        i = 0
        n = len(text)
        while i < n:
            ch = text[i]
            if ch in (ZWJ, ZWNJ):
                if i > 0 and text[i - 1] == KANNADA_VIRAMA:
                    result.append(ch)
            else:
                result.append(ch)
            i += 1
        return "".join(result)

    @classmethod
    def fix_diacritic_ordering(cls, text: str) -> str:
        """
        Ensures Kannada anusvara (U+0C82) and visarga (U+0C83) do not precede virama.
        """
        text = re.sub(f"([{KANNADA_ANUSVARA}{KANNADA_VISARGA}]){KANNADA_VIRAMA}", KANNADA_VIRAMA, text)
        return text

    @classmethod
    def replace_homoglyphs(cls, text: str) -> str:
        """Replaces stylistic punctuation and atypical spaces with standardized equivalents."""
        for src, target in cls.HOMOGLYPH_MAP.items():
            if src in text:
                text = text.replace(src, target)
        return text

    @classmethod
    def normalize(cls, text: Optional[str]) -> str:
        """
        Full normalization pipeline:
        1. Unicode NFC composition
        2. Homoglyph and stylistic space replacement
        3. Zero-width character sanitization
        4. Diacritic re-ordering
        5. Whitespace and newline normalization
        """
        if not text:
            return ""

        # Step 1: Unicode NFC Normalization
        normalized = unicodedata.normalize("NFC", text)

        # Step 2: Replace homoglyphs and unicode spaces
        normalized = cls.replace_homoglyphs(normalized)

        # Step 3: Sanitize zero-width joiners/non-joiners
        normalized = cls.sanitize_zero_width_chars(normalized)

        # Step 4: Fix misplaced diacritics
        normalized = cls.fix_diacritic_ordering(normalized)

        # Step 5: Clean each line, collapse spaces, and join non-empty lines with \n
        cleaned_lines = []
        for line in normalized.splitlines():
            line_clean = cls.MULTIPLE_SPACES_RE.sub(" ", line).strip()
            if line_clean:
                cleaned_lines.append(line_clean)

        return "\n".join(cleaned_lines)
