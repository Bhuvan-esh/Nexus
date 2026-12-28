"""Spelling-informed English reading (Indian-English spelling pronunciation).

Kannada spellings of English loanwords usually follow the *written* vowel
where (American) English reduces it to a schwa: Bipolar -> ಬೈಪೋಲಾರ್ (not
ಬೈಪೋಲರ್), monoclinic -> ಮೊನೊಕ್ಲಿನಿಕ್, medicine -> ಮೆಡಿಸಿನ್, Katrina ->
ಕಟ್ರೀನಾ, photometer -> ಫೋಟೋಮೀಟರ್. A written ``s`` is read as ಸ rather than
ಜ (genesis -> ಜೆನೆಸಿಸ್, metaphase -> ಮೆಟಾಫೇಸ್).

This module rewrites a G2P pronunciation into such a reading. It aligns the
word's written vowel groups with the pronunciation's vowel phonemes (only
when their counts agree, allowing for a silent final ``e``) and replaces
*reduced* vowels (AH0, IH0, unstressed ER after a written ``a``) by the vowel
the letter spells. A second, more aggressive reading also maps American /ɑ/
under a written ``o`` to ``o`` (photo -> ಫೋಟೋ).

It is a candidate generator only: the readings are offered next to the
standard pronunciation with a small score penalty, and STAIR/PRISM/fusion
choose between them. Nothing here is word-specific.
"""

from __future__ import annotations

import re
from functools import lru_cache

from src.pronunciation import ARPABET_VOWELS, strip_stress

# Replacement vowel phoneme for a reduced vowel, by the single written vowel.
_REDUCED_BY_LETTER = {"a": "AA1", "e": "EH1", "i": "IH1", "o": "OW1", "u": "UH1", "y": "IH1"}
# Unambiguous digraphs.
_REDUCED_BY_DIGRAPH = {"ee": "IY1", "oo": "UW1"}
_VOWEL_GROUP = re.compile(r"[aeiou]+|y(?![aeiou])")
_HIATUS = frozenset({"ia", "io", "iu", "eo", "ea", "ua", "ue", "oa", "ie", "ii"})


def _vowel_groups(word: str) -> list[str]:
    groups = []
    for match in _VOWEL_GROUP.finditer(word):
        if match.group(0) == "y" and match.start() == 0:
            continue  # word-initial y is a consonant (yellow)
        groups.append(match.group(0))
    return groups


def _align(word: str, vowel_count: int) -> list[str] | None:
    """Written vowel groups aligned one-to-one with the vowel phonemes, or None."""
    groups = _vowel_groups(word)
    # Hiatus (Armenia: i-a = IY AH): split two-letter groups left to right until the counts agree.
    index = 0
    while len(groups) < vowel_count and index < len(groups):
        if groups[index] in _HIATUS:
            groups[index:index + 1] = [groups[index][0], groups[index][1]]
            index += 2
        else:
            index += 1
    if len(groups) == vowel_count:
        return groups
    # Silent final e (phase, gamete) and -es/-ed endings (phenotypes).
    if len(groups) == vowel_count + 1 and groups[-1] == "e" and re.search(r"[^aeiou]e[sd]?$", word):
        return groups[:-1]
    return None


def _rewrite(phonemes: tuple[str, ...], groups: list[str], word: str, o_as_oo: bool,
             final_only: bool = False) -> tuple[str, ...]:
    out = list(phonemes)
    vowel_positions = [i for i, p in enumerate(phonemes) if strip_stress(p) in ARPABET_VOWELS]
    pairs = list(zip(vowel_positions, groups))
    if final_only:
        # Only a word-final reduced vowel written "a"/"ah" (Katrina -> ಕಟ್ರೀನಾ, Judah -> ಜೂಡಾ).
        if not pairs or pairs[-1][0] != len(phonemes) - 1 or pairs[-1][1] != "a" or not re.search(r"ah?$", word):
            return tuple(phonemes)
        pairs = pairs[-1:]
    for position, group in pairs:
        phoneme = phonemes[position]
        base, stress = strip_stress(phoneme), phoneme[-1:]
        replacement = None
        reduced = (base == "AH" and stress != "1") or (base == "IH" and stress == "0")
        if reduced and group == "u" and position == vowel_positions[-1]:
            # Final-syllable -us/-um/-ium stays a schwa (Thalamus -> ಥಲಾಮಸ್, deuterium -> ...ರಿಯಮ್).
            replacement = None
        elif reduced:
            replacement = _REDUCED_BY_DIGRAPH.get(group) or (_REDUCED_BY_LETTER.get(group) if len(group) == 1 else None)
        elif base == "ER" and stress == "0" and group == "a":
            # -ar endings are written with a long vowel (molecular -> ಮಾಲಿಕ್ಯೂಲಾರ್).
            out[position] = "AA1"
            out.insert(position + 1, "R")
            return _rewrite(tuple(out), groups, word, o_as_oo, final_only)
        elif o_as_oo and group == "o" and base in ("AA", "AO"):
            replacement = "OW1"
        if replacement:
            out[position] = replacement
    # A written s/ss is read as /s/ (Indian spelling pronunciation): Z -> S.
    if not final_only and "z" not in word and "s" in word:
        out = ["S" if strip_stress(p) == "Z" else p for p in out]
    return tuple(out)


@lru_cache(maxsize=50_000)
def spelling_readings(word: str, phonemes: tuple[str, ...]) -> tuple[tuple[str, tuple[str, ...]], ...]:
    """Return up to three (label, phonemes) spelling-informed readings that differ from ``phonemes``.

    ``spelling`` restores reduced vowels (and reads a written s as /s/);
    ``spelling_o`` additionally reads a written o as /oː/; ``spelling_final``
    lengthens only a word-final written -a (a common Kannada convention for
    names and loanwords ending in -a). Readings identical
    to the input or to each other are dropped. Words with non-letters or whose
    vowels cannot be aligned return no readings.
    """
    lower = word.lower()
    if not phonemes or not re.fullmatch(r"[a-z]+", lower):
        return ()
    vowel_count = sum(1 for p in phonemes if strip_stress(p) in ARPABET_VOWELS)
    groups = _align(lower, vowel_count)
    if groups is None:
        return ()
    readings: list[tuple[str, tuple[str, ...]]] = []
    seen = {tuple(phonemes)}
    for label, o_as_oo, final_only in (("spelling", False, False), ("spelling_o", True, False),
                                       ("spelling_final", False, True)):
        rewritten = _rewrite(tuple(phonemes), groups, lower, o_as_oo, final_only)
        if rewritten not in seen:
            seen.add(rewritten)
            readings.append((label, rewritten))
    return tuple(readings)
