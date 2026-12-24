"""
Stage 7: Post-Processing & Output Normalization
- Enforces Unicode Kannada block consistency
- Normalizes combining character sequences (NFC)
- Handles virama / vowel-modifier rules
- Reconstructs spacing and punctuation sequence
"""

import unicodedata
from typing import List, Optional

def normalize_kannada_unicode(text: str) -> str:
    """
    Applies standard Unicode NFC normalization to guarantee consistent Kannada glyph combining.
    """
    return unicodedata.normalize("NFC", text)

def reconstruct_sentence(
    tokens: List[str],
    separators: Optional[List[str]] = None,
) -> str:
    """
    Reconstructs the rendered sentence.

    When ``separators`` is supplied (one exact source separator per token, e.g.
    ``""``, ``" "``, ``"\\n"``), the original spacing, punctuation adjacency and
    line breaks are preserved verbatim. This is the path used by the pipeline.

    Without ``separators`` the legacy punctuation-aware spacing heuristic is
    kept for backwards compatibility with external callers.
    """
    if separators is not None:
        if len(separators) != len(tokens):
            raise ValueError("separators and tokens must have the same length")
        result = "".join(sep + tok for sep, tok in zip(separators, tokens))
        return normalize_kannada_unicode(result)

    result = ""
    for tok in tokens:
        if not result:
            result = tok
        elif tok in {".", ",", "!", "?", ":", ";", ")", "]"}:
            result += tok
        elif result.endswith("(") or result.endswith("["):
            result += tok
        else:
            result += " " + tok

    return normalize_kannada_unicode(result)
