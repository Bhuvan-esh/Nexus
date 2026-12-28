"""Reading of Latin-script Indian words and personal names as Kannada.

English G2P (CMUdict / g2p-en) mispronounces most Indian names ("Priya" ->
P R IY1 AH0 -> ಪ್ರೀಅ). Indian names written in Latin script follow informal
Indian romanization conventions instead ("ee" = ಈ, "th" = ತ, "bh" = ಭ).
This module reads a word under those conventions and returns a small ranked
set of Kannada spellings. Ambiguous letters (e/o length, dental vs.
retroflex t/d, word-final a vs. aa, anusvara vs. n) produce variants with a
penalty; the beam keeps the best ``max_candidates``.

It is a candidate generator only. Choosing between the variants is left to
PRISM (contextual/orthographic plausibility) and STAIR (verified spellings).
"""

from __future__ import annotations

import heapq
import math
import re
from dataclasses import dataclass

VIRAMA = "್"
ANUSVARA = "ಂ"

# Consonants: romanization -> [(kannada letter or cluster, penalty)]
CONSONANTS: dict[str, list[tuple[str, float]]] = {
    "ksh": [("ಕ್ಷ", 0.0)],
    "chh": [("ಛ", 0.0)],
    "kh": [("ಖ", 0.0)],
    "gh": [("ಘ", 0.0)],
    "ch": [("ಚ", 0.0)],
    "jh": [("ಝ", 0.0)],
    "th": [("ತ", 0.0), ("ಥ", 0.9)],
    "dh": [("ಧ", 0.0), ("ದ", 1.0)],
    "ph": [("ಫ", 0.0)],
    "bh": [("ಭ", 0.0)],
    "sh": [("ಶ", 0.0), ("ಷ", 0.8)],
    "zh": [("ಳ", 0.0)],
    "k": [("ಕ", 0.0)],
    "q": [("ಕ", 0.0)],
    "g": [("ಗ", 0.0)],
    "c": [("ಕ", 0.0), ("ಚ", 0.9)],
    "j": [("ಜ", 0.0)],
    "z": [("ಜ", 0.0), ("ಝ", 1.2)],
    "t": [("ತ", 0.0), ("ಟ", 0.6)],
    "d": [("ದ", 0.0), ("ಡ", 0.6)],
    "n": [("ನ", 0.0), ("ಣ", 1.1)],
    "p": [("ಪ", 0.0)],
    "f": [("ಫ", 0.0)],
    "b": [("ಬ", 0.0)],
    "m": [("ಮ", 0.0)],
    "y": [("ಯ", 0.0)],
    "r": [("ರ", 0.0)],
    "l": [("ಲ", 0.0), ("ಳ", 1.0)],
    "v": [("ವ", 0.0)],
    "w": [("ವ", 0.0)],
    "s": [("ಸ", 0.0)],
    "h": [("ಹ", 0.0)],
    "x": [("ಕ್ಸ", 0.0)],
}

# Vowels: romanization -> [(vowel key, penalty)]; keys index the tables below.
VOWELS: dict[str, list[tuple[str, float]]] = {
    "aa": [("aa", 0.0)],
    "ee": [("ii", 0.0)],
    "ii": [("ii", 0.0)],
    "oo": [("uu", 0.0), ("oo", 1.0)],
    "uu": [("uu", 0.0)],
    "ai": [("ai", 0.0)],
    "au": [("au", 0.0)],
    "ou": [("au", 0.0)],
    "a": [("a", 0.0), ("aa", 1.1)],
    "i": [("i", 0.0), ("ii", 1.0)],
    "u": [("u", 0.0), ("uu", 1.0)],
    "e": [("ee", 0.0), ("e", 0.5)],
    "o": [("oo", 0.0), ("o", 0.6)],
}

INDEPENDENT = {
    "a": "ಅ", "aa": "ಆ", "i": "ಇ", "ii": "ಈ", "u": "ಉ", "uu": "ಊ",
    "e": "ಎ", "ee": "ಏ", "ai": "ಐ", "o": "ಒ", "oo": "ಓ", "au": "ಔ",
}
MATRA = {
    "a": "", "aa": "ಾ", "i": "ಿ", "ii": "ೀ", "u": "ು", "uu": "ೂ",
    "e": "ೆ", "ee": "ೇ", "ai": "ೈ", "o": "ೊ", "oo": "ೋ", "au": "ೌ",
}

# Kannada words end in a vowel. Romanized Indian names and place names often drop
# it (Sagar -> ಸಾಗರ, Kovind -> ಕೋವಿಂದ, Basavaraj -> ಬಸವರಾಜ; -ur/-ul place names
# take -u: Kittur -> ಕಿತ್ತೂರು). A word-final consonant therefore also gets the
# inherent vowel and, after r/l, -u as penalized options (virama stays the default).
# Penalties chosen on the train split (eval/candidate_analysis.py), never on dev/test.
FINAL_INHERENT_A_PENALTY = 1.3
FINAL_U_PENALTY = 1.5

_CONSONANT_KEYS = sorted(CONSONANTS, key=len, reverse=True)
_VOWEL_KEYS = sorted(VOWELS, key=len, reverse=True)
_WORD = re.compile(r"^[a-z]+$")
# Consonants before which "n"/"m" is commonly written as anusvara.
_ANUSVARA_CONTEXT = set("kgcjtdpbsh") | {"q", "f", "z", "x"}


@dataclass(frozen=True)
class Unit:
    kind: str  # "C", "V" or "M" (anusvara-capable nasal)
    options: tuple[tuple[str, float], ...]
    latin: str


def _is_vowel_at(word: str, i: int) -> bool:
    return i < len(word) and word[i] in "aeiou"


def parse(word: str) -> list[Unit]:
    """Split a lowercase romanized word into consonant/vowel units."""
    units: list[Unit] = []
    i = 0
    while i < len(word):
        # "y" not followed by a vowel and after a consonant is a vowel (Mysore, Vinay).
        if word[i] == "y" and i > 0 and not _is_vowel_at(word, i + 1) and not _is_vowel_at(word, i - 1):
            units.append(Unit("V", (("ai", 0.0), ("i", 0.8)), "y"))
            i += 1
            continue
        # Consonant + "ri" + consonant may be the vocalic r (Krishna -> ಕೃಷ್ಣ).
        if (
            word.startswith("ri", i)
            and units
            and units[-1].kind == "C"
            and i + 2 < len(word)
            and word[i + 2] not in "aeiouyvw"
        ):
            units.append(Unit("R", (("ರಿ", 0.0), ("ೃ", 0.9)), "ri"))
            i += 2
            continue
        vowel = next((key for key in _VOWEL_KEYS if word.startswith(key, i)), None)
        if vowel:
            options = list(VOWELS[vowel])
            # Word-final "e" after a consonant: short e, long e, or silent (English-style).
            if vowel == "e" and i + 1 == len(word) and units and units[-1].kind == "C":
                options = [("e", 0.0), ("ee", 0.8), ("", 1.0)]
            # Word-final "a" in names is very often written long (Priya -> ಪ್ರಿಯಾ).
            if vowel == "a" and i + 1 == len(word) and len(word) > 2:
                options = [("a", 0.0), ("aa", 0.35)]
            # "ay" at word end reads as ai (Vinay -> ವಿನಯ್ is also common, keep both).
            units.append(Unit("V", tuple(options), vowel))
            i += len(vowel)
            continue
        consonant = next((key for key in _CONSONANT_KEYS if word.startswith(key, i)), None)
        if consonant is None:
            raise ValueError(f"cannot read {word[i]!r} in {word!r}")
        following = word[i + len(consonant) : i + len(consonant) + 1]
        options = list(CONSONANTS[consonant])
        if consonant == "sh" and following == "n":
            options = [("ಷ", 0.0), ("ಶ", 0.6)]
        if consonant in ("n", "m") and following and following in _ANUSVARA_CONTEXT:
            units.append(Unit("M", ((ANUSVARA, 0.0), (CONSONANTS[consonant][0][0], 0.7)), consonant))
        else:
            units.append(Unit("C", tuple(options), consonant))
        i += len(consonant)
    if len(units) >= 2 and units[-1].kind == "C":
        options = [("", 0.0), ("a", FINAL_INHERENT_A_PENALTY)]
        if units[-1].latin in ("r", "l"):
            options.append(("u", FINAL_U_PENALTY))
        units.append(Unit("V", tuple(options), ""))
    return units


def render(units: list[Unit], choices: list[str]) -> str:
    """Render one choice per unit as a Kannada string."""
    out: list[str] = []
    for index, (unit, choice) in enumerate(zip(units, choices)):
        if unit.kind == "V":
            if choice == "":
                # Silent final vowel: the preceding consonant keeps its virama.
                out.append(VIRAMA)
                continue
            previous = units[index - 1] if index else None
            if previous is not None and previous.kind in ("C", "M") and choices[index - 1] != ANUSVARA:
                out.append(MATRA[choice])
            else:
                out.append(INDEPENDENT[choice])
            continue
        if unit.kind == "R":
            if choice == "ೃ":
                out.append("ೃ")
            else:
                out.append(VIRAMA + "ರಿ")
            nxt = units[index + 1] if index + 1 < len(units) else None
            continue
        if choice == ANUSVARA:
            out.append(ANUSVARA)
            continue
        nxt = units[index + 1] if index + 1 < len(units) else None
        out.append(choice)
        if nxt is None or nxt.kind not in ("V", "R") or (nxt.kind == "V" and choices[index + 1] == ""):
            if not (nxt is not None and nxt.kind == "V" and choices[index + 1] == ""):
                out.append(VIRAMA)
    return "".join(out)


def _collapse_geminates(units: list[Unit]) -> list[Unit]:
    """Keep doubled consonants as two units (rendered as a conjunct: tt -> ತ್ತ)."""
    return units


def romanized_candidates(word: str, max_candidates: int = 8) -> list[tuple[str, float]]:
    """Return up to ``max_candidates`` (kannada, score) pairs, best first.

    ``score`` is ``exp(-penalty)`` in (0, 1]; the unpenalized reading scores
    1.0. Words containing characters other than a-z return an empty list.
    """
    lowered = word.lower()
    if not _WORD.match(lowered):
        return []
    try:
        units = _collapse_geminates(parse(lowered))
    except ValueError:
        return []
    if not units:
        return []
    # Beam search over per-unit options by cumulative penalty.
    beam: list[tuple[float, list[str]]] = [(0.0, [])]
    width = max_candidates * 4
    for unit in units:
        expanded = [
            (penalty + option_penalty, choices + [option])
            for penalty, choices in beam
            for option, option_penalty in unit.options
        ]
        beam = heapq.nsmallest(width, expanded, key=lambda item: item[0])
    results: dict[str, float] = {}
    for penalty, choices in sorted(beam, key=lambda item: item[0]):
        text = render(units, choices)
        if text not in results:
            results[text] = round(math.exp(-penalty), 4)
        if len(results) >= max_candidates:
            break
    return list(results.items())
