"""Whitespace and casing normalization for English input."""

import re


def normalize_text(text: str) -> str:
    """Lowercase text, collapse repeated whitespace, and tidy punctuation gaps."""
    normalized = " ".join(text.lower().split())
    normalized = re.sub(r"\s+([,!?;:.])", r"\1", normalized)
    normalized = re.sub(r"([(\[{])\s+", r"\1", normalized)
    normalized = re.sub(r"\s+([)\]}])", r"\1", normalized)
    return normalized
