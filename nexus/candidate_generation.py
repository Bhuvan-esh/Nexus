"""Generate dictionary and basic spelling-to-Kannada transliteration candidates."""

from pathlib import Path
import json


_VOWELS = {
    "a": ("ಅ", "ಾ"),
    "e": ("ಎ", "ೆ"),
    "i": ("ಇ", "ಿ"),
    "o": ("ಒ", "ೊ"),
    "u": ("ಉ", "ು"),
    "ee": ("ಈ", "ೀ"),
    "ea": ("ಈ", "ೀ"),
    "ie": ("ಈ", "ೀ"),
    "igh": ("ಐ", "ೈ"),
    "oo": ("ಊ", "ೂ"),
    "oa": ("ಓ", "ೋ"),
    "ai": ("ಏ", "ೇ"),
    "ay": ("ಏ", "ೇ"),
    "ou": ("ಔ", "ೌ"),
    "ow": ("ಔ", "ೌ"),
    "au": ("ಔ", "ೌ"),
    "ew": ("ಯೂ", "್ಯೂ"),
    "oi": ("ಒಯ್", "ೊಯ್"),
    "oy": ("ಓಯ್", "ೋಯ್"),
}

_CONSONANTS = {
    "b": "ಬ", "c": "ಕ", "d": "ಡ", "f": "ಫ", "g": "ಗ",
    "h": "ಹ", "j": "ಜ", "k": "ಕ", "l": "ಲ", "m": "ಮ",
    "n": "ನ", "p": "ಪ", "q": "ಕ", "r": "ರ", "s": "ಸ",
    "t": "ಟ", "v": "ವ", "w": "ವ", "x": "ಕ", "y": "ಯ", "z": "ಜ",
}

_CONSONANT_CHUNKS = {
    "sch": ["ಸ", "ಕ"],
    "tch": ["ಚ"],
    "ch": ["ಚ"],
    "sh": ["ಶ"],
    "th": ["ಥ"],
    "ph": ["ಫ"],
    "wh": ["ವ"],
    "ck": ["ಕ"],
    "ng": ["ಙ"],
    "qu": ["ಕ", "ವ"],
}

_LONGEST_CHUNKS = sorted(
    set(_VOWELS) | set(_CONSONANT_CHUNKS) | {"tion"}, key=len, reverse=True
)
_VIRAMA = "್"


def load_dictionary(path: str | Path | None = None) -> dict[str, str]:
    """Load the small project dictionary from its JSON file."""
    if path is None:
        path = Path(__file__).with_name("transliteration_dictionary.json")
    with Path(path).open("r", encoding="utf-8") as dictionary_file:
        return json.load(dictionary_file)


def _prepare_magic_e(word: str) -> str:
    """Apply a very small long-vowel heuristic for consonant + final e words."""
    if len(word) < 4 or not word.endswith("e") or word[-2] in "aeiou":
        return word
    vowel_index = next((i for i in range(len(word) - 2, -1, -1) if word[i] in "aeiou"), None)
    if vowel_index is None:
        return word
    replacements = {"a": "ai", "i": "igh", "o": "oa", "u": "ew", "e": "ee"}
    replacement = replacements.get(word[vowel_index])
    if replacement is None:
        return word
    return word[:vowel_index] + replacement + word[vowel_index + 1:-1]


def _units_for_word(word: str) -> list[tuple[str, str | tuple[str, str]]]:
    """Convert a word into approximate consonant and vowel units."""
    word = _prepare_magic_e(word.lower().replace("'", ""))
    units: list[tuple[str, str | tuple[str, str]]] = []
    index = 0
    while index < len(word):
        if word[index] == "o" and index == len(word) - 1:
            units.append(("V", ("ಓ", "ೋ")))
            index += 1
            continue
        chunk = next((item for item in _LONGEST_CHUNKS if word.startswith(item, index)), None)
        if chunk == "tion":
            units.extend([("C", "ಶ"), ("V", _VOWELS["a"]), ("C", "ನ")])
            index += len(chunk)
            continue
        if chunk in _CONSONANT_CHUNKS:
            units.extend(("C", consonant) for consonant in _CONSONANT_CHUNKS[chunk])
            index += len(chunk)
            continue
        if chunk in _VOWELS:
            units.append(("V", _VOWELS[chunk]))
            index += len(chunk)
            continue
        char = word[index]
        if char == "y" and (index == len(word) - 1 or (index > 0 and word[index - 1] not in "aeiou" and not any(c in "aeiou" for c in word[index + 1:]))):
            units.append(("V", ("ಐ" if index == len(word) - 1 else "ಇ", "ೈ" if index == len(word) - 1 else "ಿ")))
        elif char in "aeiou":
            # A final single o is often lengthened in familiar English words.
            if char == "o" and index == len(word) - 1:
                units.append(("V", ("ಓ", "ೋ")))
            else:
                units.append(("V", _VOWELS[char]))
        elif char.isalpha():
            consonant = _CONSONANTS[char]
            if char == "c" and index + 1 < len(word) and word[index + 1] in "eiy":
                consonant = "ಸ"
            elif char == "g" and index + 1 < len(word) and word[index + 1] in "eiy":
                consonant = "ಜ"
            elif char == "x":
                units.extend([("C", "ಕ"), ("C", "ಸ")])
                index += 1
                continue
            units.append(("C", consonant))
        index += 1
    return units


def transliterate_by_rules(word: str) -> str:
    """Create an approximate Kannada candidate using basic phonetic rules.

    Consonant runs are written with virama between consonants; the final
    consonant before a vowel receives that vowel's Kannada sign. Word-final
    consonants receive virama. This favors pronunciation cues over spelling
    completeness and remains intentionally approximate.
    """
    units = _units_for_word(word)
    output: list[str] = []
    pending_consonants: list[str] = []

    for unit_type, value in units:
        if unit_type == "C":
            pending_consonants.append(str(value))
            continue

        independent_vowel, vowel_sign = value  # type: ignore[misc]
        if pending_consonants:
            output.extend(consonant + _VIRAMA for consonant in pending_consonants[:-1])
            output.append(pending_consonants[-1] + vowel_sign)
            pending_consonants.clear()
        else:
            output.append(independent_vowel)

    output.extend(consonant + _VIRAMA for consonant in pending_consonants)
    return "".join(output)


def generate_candidates(
    word: str,
    dictionary: dict[str, str],
) -> list[dict[str, object]]:
    """Combine an exact dictionary result with the phonetic-rule result."""
    candidates: list[dict[str, object]] = []
    known = dictionary.get(word.lower())
    if known:
        candidates.append({"text": known, "sources": ["dictionary"]})

    rule_candidate = transliterate_by_rules(word)
    if rule_candidate:
        existing = next((item for item in candidates if item["text"] == rule_candidate), None)
        if existing:
            existing["sources"].append("phonetic rules")  # type: ignore[union-attr]
        else:
            candidates.append({"text": rule_candidate, "sources": ["phonetic rules"]})

    # Documented last-resort behavior for a future rule gap: keep the token
    # visible as Latin text instead of silently dropping or inventing it.
    if not candidates:
        candidates.append({"text": word, "sources": ["Latin fallback"]})
    return candidates
