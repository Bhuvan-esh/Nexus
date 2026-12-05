"""Stage 4: English grapheme-to-phoneme (G2P) pronunciation analysis.

Pronunciation sources, in priority order:

1. CMU Pronouncing Dictionary (via the ``cmudict`` package).
2. ``g2p-en`` neural G2P for words missing from CMUdict.
3. A small, explicitly approximate letter-to-sound fallback so the pipeline
   still produces phonemes when the optional packages are unavailable.

The output is an ARPAbet phoneme sequence (for example ``["HH", "AH0", "L",
"OW1"]``).  Stress digits are preserved because the phoneme-to-Kannada stage
uses them as *one* input to its documented vowel-length conventions; stress is
not treated as a guaranteed predictor of Kannada length.

This module deliberately does not contain a hardcoded word -> phoneme cache.
The only dictionary is CMUdict, and provenance is reported for every result.
"""

from __future__ import annotations

import re
import threading
import unicodedata
from dataclasses import dataclass
from functools import lru_cache
from typing import Iterable, Sequence

# ---------------------------------------------------------------------------
# ARPAbet inventory
# ---------------------------------------------------------------------------

ARPABET_CONSONANTS = frozenset(
    {
        "B", "CH", "D", "DH", "F", "G", "HH", "JH", "K", "L", "M", "N",
        "NG", "P", "R", "S", "SH", "T", "TH", "V", "W", "Y", "Z", "ZH",
    }
)

ARPABET_VOWELS = frozenset(
    {
        "AA", "AE", "AH", "AO", "AW", "AY", "EH", "ER", "EY",
        "IH", "IY", "OW", "OY", "UH", "UW",
    }
)

_STRESS_RE = re.compile(r"^(AA|AE|AH|AO|AW|AY|EH|ER|EY|IH|IY|OW|OY|UH|UW)([012])?$")


def is_arpabet(token: str) -> bool:
    """Return True when *token* is a valid ARPAbet consonant or vowel."""
    if token in ARPABET_CONSONANTS:
        return True
    return bool(_STRESS_RE.match(token))


def strip_stress(token: str) -> str:
    """Return the ARPAbet base symbol without its stress digit."""
    return token[:-1] if token and token[-1].isdigit() else token


# ---------------------------------------------------------------------------
# Result type
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Pronunciation:
    """A pronunciation result with explicit provenance.

    ``phonemes`` is the primary pronunciation.  ``alternatives`` contains any
    additional CMUdict pronunciations, preserved rather than silently dropped.
    ``source`` is one of ``"cmudict"``, ``"g2p-en"``, ``"rule-based"`` or
    ``"fallback"``.
    """

    word: str
    phonemes: tuple[str, ...]
    source: str
    alternatives: tuple[tuple[str, ...], ...] = ()
    note: str = ""

    @property
    def has_phonemes(self) -> bool:
        return bool(self.phonemes)

    @property
    def is_approximate(self) -> bool:
        return self.source in {"rule-based", "fallback"}


# ---------------------------------------------------------------------------
# CMUdict
# ---------------------------------------------------------------------------

_CMUDICT_LOCK = threading.Lock()
_CMUDICT_MISSING = object()


@lru_cache(maxsize=1)
def _load_cmudict():
    """Load CMUdict once.  Return a sentinel if the package is unavailable."""
    try:
        import cmudict  # type: ignore

        return cmudict.dict()
    except Exception:
        return _CMUDICT_MISSING


def _clean_word(word: str) -> str:
    """Normalize a single word for dictionary/G2P lookup.

    Curly apostrophes are standardized, accents are decomposed to their base
    Latin letters, and surrounding punctuation is removed.  Apostrophes and
    hyphens are retained because they occur inside valid English tokens.
    """
    if not word:
        return ""
    decomposed = unicodedata.normalize("NFKD", word)
    without_marks = "".join(
        char for char in decomposed if not unicodedata.combining(char)
    )
    cleaned = without_marks.strip().lower()
    cleaned = cleaned.replace("\u2019", "'").replace("\u2018", "'")
    cleaned = re.sub(r"[^a-z'\-]", "", cleaned)
    return cleaned


def _cmudict_entries(word: str) -> tuple[tuple[str, ...], ...]:
    """Return all CMUdict pronunciations for *word*, or an empty tuple."""
    dictionary = _load_cmudict()
    if dictionary is _CMUDICT_MISSING or not word:
        return ()

    candidates = [word]
    if word.endswith("'s"):
        candidates.append(word[:-2])
    if "'" in word:
        candidates.append(word.replace("'", ""))

    for key in candidates:
        entries = dictionary.get(key)
        if entries:
            unique: list[tuple[str, ...]] = []
            seen: set[tuple[str, ...]] = set()
            for entry in entries:
                phonemes = tuple(token for token in entry if is_arpabet(token))
                if phonemes and phonemes not in seen:
                    seen.add(phonemes)
                    unique.append(phonemes)
            if unique:
                return tuple(unique)
    return ()


# ---------------------------------------------------------------------------
# g2p-en fallback
# ---------------------------------------------------------------------------

_G2P_LOCK = threading.Lock()
_G2P_MISSING = object()


@lru_cache(maxsize=1)
def _load_g2p():
    """Load the pretrained g2p-en model once, or return a sentinel."""
    try:
        from g2p_en import G2p  # type: ignore

        return G2p()
    except Exception:
        return _G2P_MISSING


def _g2p_en_pronunciation(word: str) -> tuple[str, ...]:
    """Return phonemes from g2p-en, filtering non-ARPAbet padding tokens."""
    if not word:
        return ()
    model = _load_g2p()
    if model is _G2P_MISSING:
        return ()
    try:
        with _G2P_LOCK:
            raw = model(word)
    except Exception:
        return ()
    phonemes = tuple(token for token in raw if is_arpabet(token))
    return phonemes


# ---------------------------------------------------------------------------
# Rule-based letter-to-sound fallback (approximate, last resort)
# ---------------------------------------------------------------------------

# Longest graphemes first so that "tion" wins over "t" + "ion".
_GRAPHEME_RULES: tuple[tuple[str, tuple[str, ...]], ...] = tuple(
    sorted(
        (
            ("eigh", ("EY1",)),
            ("igh", ("AY1",)),
            ("ough", ("OW1",)),
            ("tion", ("SH", "AH0", "N")),
            ("sion", ("ZH", "AH0", "N")),
            ("tch", ("CH",)),
            ("dge", ("JH",)),
            ("sch", ("S", "K")),
            ("air", ("EH1", "R")),
            ("ear", ("IH1", "R")),
            ("eer", ("IH1", "R")),
            ("oor", ("AO1", "R")),
            ("our", ("AW1", "R")),
            ("sh", ("SH",)),
            ("ch", ("CH",)),
            ("th", ("TH",)),
            ("ph", ("F",)),
            ("wh", ("W",)),
            ("ck", ("K",)),
            ("ng", ("NG",)),
            ("qu", ("K", "W")),
            ("gh", ()),
            ("ee", ("IY1",)),
            ("ea", ("IY1",)),
            ("oo", ("UW1",)),
            ("ou", ("AW1",)),
            ("ow", ("OW1",)),
            ("oi", ("OY1",)),
            ("oy", ("OY1",)),
            ("oa", ("OW1",)),
            ("ai", ("EY1",)),
            ("ay", ("EY1",)),
            ("au", ("AO1",)),
            ("aw", ("AO1",)),
            ("ew", ("Y", "UW1")),
            ("ie", ("IY1",)),
            ("ar", ("AA1", "R")),
            ("er", ("ER1",)),
            ("ir", ("ER1",)),
            ("ur", ("ER1",)),
            ("or", ("AO1", "R")),
        ),
        key=lambda item: len(item[0]),
        reverse=True,
    )
)

_SILENT_STARTS = (
    ("kn", "n"),
    ("wr", "r"),
    ("gn", "n"),
    ("pn", "n"),
    ("ps", "s"),
)

_SILENT_ENDS = (
    ("mb", "m"),
    ("mn", "m"),
)

_SINGLE_CONSONANTS = {
    "b": ("B",),
    "c": ("K",),
    "d": ("D",),
    "f": ("F",),
    "g": ("G",),
    "h": ("HH",),
    "j": ("JH",),
    "k": ("K",),
    "l": ("L",),
    "m": ("M",),
    "n": ("N",),
    "p": ("P",),
    "q": ("K",),
    "r": ("R",),
    "s": ("S",),
    "t": ("T",),
    "v": ("V",),
    "w": ("W",),
    "x": ("K", "S"),
    "z": ("Z",),
}

_SHORT_VOWELS = {
    "a": "AE1",
    "e": "EH1",
    "i": "IH1",
    "o": "AA1",
    "u": "AH1",
}

_LONG_VOWELS = {
    "a": "EY1",
    "e": "IY1",
    "i": "AY1",
    "o": "OW1",
    "u": "UW1",
}


def _has_magic_e(word: str) -> bool:
    """Very small silent-final-e heuristic: vowel + consonant + final e."""
    return (
        len(word) >= 3
        and word.endswith("e")
        and word[-2] not in "aeiou"
        and word[-3] in "aeiou"
    )


def _rule_based_g2p(word: str) -> tuple[str, ...]:
    """Approximate ARPAbet pronunciation from spelling.

    This is intentionally modest: it exists only so the pipeline has a
    deterministic last-resort pronunciation when CMUdict and g2p-en are not
    available.  It is not a substitute for a real G2P model and is labelled
    ``rule-based`` in the result provenance.
    """
    cleaned = _clean_word(word).replace("-", "")
    if not cleaned:
        return ()

    for prefix, replacement in _SILENT_STARTS:
        if cleaned.startswith(prefix):
            cleaned = replacement + cleaned[len(prefix) :]
            break

    for suffix, replacement in _SILENT_ENDS:
        if cleaned.endswith(suffix):
            cleaned = cleaned[: -len(suffix)] + replacement
            break

    magic_e = _has_magic_e(cleaned)
    if magic_e:
        cleaned = cleaned[:-1]

    phonemes: list[str] = []
    index = 0
    vowel_count = 0
    while index < len(cleaned):
        remaining = cleaned[index:]
        matched = False

        for grapheme, sounds in _GRAPHEME_RULES:
            if remaining.startswith(grapheme):
                phonemes.extend(sounds)
                if any(strip_stress(sound) in ARPABET_VOWELS for sound in sounds):
                    vowel_count += 1
                index += len(grapheme)
                matched = True
                break
        if matched:
            continue

        char = cleaned[index]
        next_char = cleaned[index + 1] if index + 1 < len(cleaned) else ""
        next_next = cleaned[index + 2] if index + 2 < len(cleaned) else ""

        if char in "aeiou":
            # Magic-e: lengthen the vowel immediately before the final
            # consonant that was removed above.
            if magic_e and index + 2 == len(cleaned) and next_char not in "aeiou":
                sound = _LONG_VOWELS[char]
            elif char == "y":
                sound = "AY1"
            else:
                sound = _SHORT_VOWELS[char]
            phonemes.append(sound)
            vowel_count += 1
        elif char == "y":
            if index == len(cleaned) - 1:
                phonemes.append("IY0")
                vowel_count += 1
            elif next_char in "aeiou":
                phonemes.append("Y")
            else:
                phonemes.append("IH1")
                vowel_count += 1
        elif char == "c" and next_char in "eiy":
            phonemes.append("S")
        elif char == "g" and next_char in "eiy":
            phonemes.append("JH")
        elif char in _SINGLE_CONSONANTS:
            phonemes.extend(_SINGLE_CONSONANTS[char])
        # Unknown characters are skipped rather than invented.

        index += 1

    # Assign a deterministic, clearly approximate stress pattern: first vowel
    # stressed, remaining vowels unstressed.  The phoneme-to-Kannada stage
    # treats stress as one signal among several, not as ground truth.
    normalized: list[str] = []
    seen_vowel = False
    for token in phonemes:
        base = strip_stress(token)
        if base in ARPABET_VOWELS:
            if not seen_vowel:
                normalized.append(base + "1")
                seen_vowel = True
            else:
                normalized.append(base + "0")
        else:
            normalized.append(token)
    return tuple(normalized)


def rule_based_pronunciation(word: str) -> tuple[str, ...]:
    """Public wrapper for the approximate rule-based fallback."""
    return _rule_based_g2p(word)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


@lru_cache(maxsize=8192)
def pronounce(word: str) -> Pronunciation:
    """Return the best available pronunciation for one English word.

    CMUdict is preferred.  If the word is absent, g2p-en is used.  If that is
    unavailable or returns no usable phonemes, the approximate rule-based
    fallback is used.  The result always records its provenance.
    """
    cleaned = _clean_word(word)
    if not cleaned:
        return Pronunciation(
            word=cleaned,
            phonemes=(),
            source="fallback",
            note="empty or non-Latin word",
        )

    entries = _cmudict_entries(cleaned)
    if entries:
        primary = entries[0]
        alternatives = entries[1:]
        note = (
            f"{len(entries)} CMUdict pronunciations; first used"
            if alternatives
            else ""
        )
        return Pronunciation(
            word=cleaned,
            phonemes=primary,
            source="cmudict",
            alternatives=alternatives,
            note=note,
        )

    g2p_phonemes = _g2p_en_pronunciation(cleaned)
    if g2p_phonemes:
        return Pronunciation(
            word=cleaned,
            phonemes=g2p_phonemes,
            source="g2p-en",
            note="word not in CMUdict; g2p-en fallback used",
        )

    rule_phonemes = _rule_based_g2p(cleaned)
    if rule_phonemes:
        return Pronunciation(
            word=cleaned,
            phonemes=rule_phonemes,
            source="rule-based",
            note="approximate letter-to-sound fallback",
        )

    return Pronunciation(
        word=cleaned,
        phonemes=(),
        source="fallback",
        note="no pronunciation source produced phonemes",
    )


def analyze_pronunciation(word: str) -> tuple[list[str], str]:
    """Backward-compatible stage-4 helper.

    Returns ``(phonemes, note)`` exactly like the previous implementation, but
    the phonemes now come from the real G2P engine and the note includes the
    provenance.
    """
    result = pronounce(word)
    phoneme_text = " ".join(result.phonemes) if result.phonemes else "no phonemes"
    note = f"{phoneme_text} ({result.source})"
    if result.note:
        note = f"{note}; {result.note}"
    return list(result.phonemes), note


def clear_pronunciation_cache() -> None:
    """Clear the per-word cache (used by tests and configuration reloads)."""
    pronounce.cache_clear()
