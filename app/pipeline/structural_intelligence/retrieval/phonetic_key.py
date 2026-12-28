"""Script-independent consonant skeletons for English and Kannada words.

Both scripts are reduced to a coarse sequence of consonant classes (vowels,
h/w/y glides and doubled letters dropped; voicing kept; dental/retroflex and
s/sh/ṣ merged). The skeleton is deliberately crude and independent of the
NEXUS phonetic engine, so it can be used

* to decide whether a Kannada word attested next to an English gloss is a
  transliteration (similar skeleton) or a translation (unrelated skeleton),
  without biasing that decision towards the phonetic engine's own output, and
* as a fuzzy retrieval key in STAIR.
"""

from __future__ import annotations

import re

KANNADA_CLASS = {
    **dict.fromkeys("ಕಖ", "K"), **dict.fromkeys("ಗಘ", "G"), **dict.fromkeys("ಙಞಣನಂ", "N"),
    **dict.fromkeys("ಚಛ", "C"), **dict.fromkeys("ಜಝ", "J"), **dict.fromkeys("ಟಠತಥ", "T"),
    **dict.fromkeys("ಡಢದಧ", "D"), **dict.fromkeys("ಪ", "P"), **dict.fromkeys("ಫ", "F"),
    **dict.fromkeys("ಬಭ", "B"), **dict.fromkeys("ಮ", "M"), **dict.fromkeys("ರಱ", "R"),
    **dict.fromkeys("ಲಳೞ", "L"), **dict.fromkeys("ವ", "V"), **dict.fromkeys("ಶಷಸ", "S"),
    "ೃ": "R", "ಋ": "R",
}

# English graphemes, longest first.
ENGLISH_RULES: tuple[tuple[str, str], ...] = (
    ("tch", "C"), ("sch", "SK"), ("ch", "C"), ("sh", "S"), ("ph", "F"), ("th", "T"),
    ("ck", "K"), ("qu", "KV"), ("gh", ""), ("kn", "N"), ("wr", "R"), ("ng", "NG"),
    ("x", "KS"), ("q", "K"), ("k", "K"), ("g", "G"), ("j", "J"), ("t", "T"), ("d", "D"),
    ("n", "N"), ("p", "P"), ("f", "F"), ("b", "B"), ("m", "M"), ("r", "R"), ("l", "L"),
    ("v", "V"), ("s", "S"), ("z", "S"),
)
_SOFT = set("eiy")


def english_skeleton(word: str) -> str:
    w = re.sub(r"[^a-z]", "", word.lower())
    out: list[str] = []
    i = 0
    while i < len(w):
        if w[i] == "c":
            out.append("S" if i + 1 < len(w) and w[i + 1] in _SOFT else "K")
            i += 1
            continue
        if w[i] == "g" and i + 1 < len(w) and w[i + 1] in _SOFT and not w.startswith("gh", i):
            out.append("J")
            i += 1
            continue
        if w[i] == "w" and i + 1 < len(w) and w[i + 1] in "aeiou":
            out.append("V")
            i += 1
            continue
        for grapheme, cls in ENGLISH_RULES:
            if w.startswith(grapheme, i):
                out.extend(cls)
                i += len(grapheme)
                break
        else:
            i += 1  # vowels, h, w, y
    return _squash(out)


def kannada_skeleton(word: str) -> str:
    return _squash([KANNADA_CLASS[ch] for ch in word if ch in KANNADA_CLASS])


def _squash(classes: list[str]) -> str:
    # Merge M into N (anusvara is written for both) and drop doubled classes.
    merged = ["N" if c == "M" else c for c in classes]
    out: list[str] = []
    for c in merged:
        if not out or out[-1] != c:
            out.append(c)
    return "".join(out)


def _levenshtein(a: str, b: str) -> int:
    previous = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        current = [i]
        for j, cb in enumerate(b, 1):
            current.append(min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + (ca != cb)))
        previous = current
    return previous[-1]


def skeleton_similarity(english: str, kannada: str) -> float:
    """1 - normalized edit distance between the two skeletons, in [0, 1]."""
    a, b = english_skeleton(english), kannada_skeleton(kannada)
    if not a and not b:
        return 1.0
    if not a or not b:
        return 0.0
    return 1.0 - _levenshtein(a, b) / max(len(a), len(b))


# ---------------------------------------------------------------------------
# Rough vowel-aware romanization (used for short words, whose consonant
# skeletons are too small to be discriminative: know -> N matches ನಿಮ್ಮ -> N).
# ---------------------------------------------------------------------------

_KN_CONSONANT_LATIN = {
    "ಕ": "k", "ಖ": "k", "ಗ": "g", "ಘ": "g", "ಙ": "n", "ಚ": "ch", "ಛ": "ch", "ಜ": "j", "ಝ": "j",
    "ಞ": "n", "ಟ": "t", "ಠ": "t", "ಡ": "d", "ಢ": "d", "ಣ": "n", "ತ": "t", "ಥ": "th", "ದ": "d",
    "ಧ": "d", "ನ": "n", "ಪ": "p", "ಫ": "f", "ಬ": "b", "ಭ": "b", "ಮ": "m", "ಯ": "y", "ರ": "r",
    "ಱ": "r", "ಲ": "l", "ವ": "v", "ಶ": "sh", "ಷ": "sh", "ಸ": "s", "ಹ": "h", "ಳ": "l",
}
_KN_VOWEL_LATIN = {
    "ಅ": "a", "ಆ": "a", "ಇ": "i", "ಈ": "i", "ಉ": "u", "ಊ": "u", "ಋ": "ru", "ಎ": "e", "ಏ": "e",
    "ಐ": "ai", "ಒ": "o", "ಓ": "o", "ಔ": "au",
}
_KN_MATRA_LATIN = {
    "ಾ": "a", "ಿ": "i", "ೀ": "i", "ು": "u", "ೂ": "u", "ೃ": "ru", "ೆ": "e", "ೇ": "e",
    "ೈ": "ai", "ೊ": "o", "ೋ": "o", "ೌ": "au",
}


def kannada_romanized(word: str) -> str:
    out: list[str] = []
    pending_inherent = False
    for ch in word:
        if ch in _KN_CONSONANT_LATIN:
            if pending_inherent:
                out.append("a")
            out.append(_KN_CONSONANT_LATIN[ch])
            pending_inherent = True
        elif ch in _KN_MATRA_LATIN:
            out.append(_KN_MATRA_LATIN[ch])
            pending_inherent = False
        elif ch == "\u0CCD":  # virama
            pending_inherent = False
        elif ch in _KN_VOWEL_LATIN:
            if pending_inherent:
                out.append("a")
            out.append(_KN_VOWEL_LATIN[ch])
            pending_inherent = False
        elif ch == "\u0C82":
            if pending_inherent:
                out.append("a")
            out.append("n")
            pending_inherent = False
    if pending_inherent:
        out.append("a")
    return "".join(out)


def romanized_similarity(english: str, kannada: str) -> float:
    a = re.sub(r"[^a-z]", "", english.lower())
    b = kannada_romanized(kannada)
    if not a or not b:
        return 0.0
    return 1.0 - _levenshtein(a, b) / max(len(a), len(b))


def is_plausible_transliteration(english: str, kannada: str, threshold: float = 0.7) -> bool:
    """Engine-independent plausibility: consonant skeletons must match, and for
    short skeletons (<= 2 classes) the vowel-aware romanization must also be close."""
    if skeleton_similarity(english, kannada) < threshold:
        return False
    if len(english_skeleton(english)) <= 2 and romanized_similarity(english, kannada) < 0.3:
        return False
    return True
