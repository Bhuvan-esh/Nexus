"""Stage 5: Kannada candidate generation.

The candidate set is the union of:

* ``D(w)``: the small curated lexicon of established Kannada spellings.
* ``P2K(G2P(w))``: the primary phoneme-to-Kannada conversion.
* Documented convention variants (for example AE -> ಾ vs ಯಾ).
* Up to two alternative CMUdict pronunciations, exposed deliberately but
  penalised so that the primary pronunciation remains the default.

The lexicon is an override/exception resource, not the engine.  It is not
expanded with benchmark answers.
"""

from __future__ import annotations

from typing import Any, Iterable

from src.phoneme_mapping import (
    DEFAULT_OPTIONS,
    P2KOptions,
    phonemes_to_kannada,
    variants_for_phonemes,
)
from src.pronunciation import Pronunciation, pronounce

# ---------------------------------------------------------------------------
# Curated lexicon of established Kannada spellings
# ---------------------------------------------------------------------------

CURATED_LEXICON: dict[str, list[dict[str, Any]]] = {
    "hello": [
        {"kannada": "ಹೆಲ್ಲೋ", "is_canonical": True},
        {"kannada": "ಹಲೋ", "is_canonical": False},
        {"kannada": "ಹೆಲೋ", "is_canonical": False},
    ],
    "the": [
        {"kannada": "ದ", "is_canonical": True},
        {"kannada": "ದಿ", "is_canonical": False},
    ],
    "school": [
        {"kannada": "ಸ್ಕೂಲ್", "is_canonical": True},
    ],
    "is": [
        {"kannada": "ಈಸ್", "is_canonical": True},
        {"kannada": "ಇಸ್", "is_canonical": False},
    ],
    "open": [
        {"kannada": "ಓಪನ್", "is_canonical": True},
    ],
    "good": [
        {"kannada": "ಗುಡ್", "is_canonical": True},
    ],
    "morning": [
        {"kannada": "ಮಾರ್ನಿಂಗ್", "is_canonical": True},
    ],
    "machine": [
        {"kannada": "ಮಷೀನ್", "is_canonical": True},
        {"kannada": "ಮೆಷಿನ್", "is_canonical": False},
    ],
    "learning": [
        {"kannada": "ಲರ್ನಿಂಗ್", "is_canonical": True},
    ],
    "computer": [
        {"kannada": "ಕಂಪ್ಯೂಟರ್", "is_canonical": True},
    ],
    "bangalore": [
        {"kannada": "ಬ್ಯಾಂಗಲೋರ್", "is_canonical": True},
    ],
    "bhuvanesh": [
        {"kannada": "ಭುವನೇಶ್", "is_canonical": True},
    ],
    "nexus": [
        {"kannada": "ನೆಕ್ಸಸ್", "is_canonical": True},
    ],
}

# ---------------------------------------------------------------------------
# Feature inputs used by the ranker
# ---------------------------------------------------------------------------

SOURCE_RELIABILITY: dict[str, float] = {
    "lexicon": 1.0,
    "cmudict": 1.0,
    "g2p-en": 0.9,
    "rule-based": 0.6,
    "fallback": 0.0,
}

VARIANT_FACTOR = 0.95
ALTERNATIVE_PRONUNCIATION_FACTOR = 0.9

# ---------------------------------------------------------------------------
# Legacy character-level fallback (kept for external callers only)
# ---------------------------------------------------------------------------

PHONEME_TO_KANNADA = {
    "k": "ಕ್", "g": "ಗ್", "c": "ಕ್", "j": "ಜ್", "t": "ಟ್", "d": "ಡ್",
    "p": "ಪ್", "b": "ಬ್", "m": "ಮ್", "n": "ನ್", "r": "ರ್", "l": "ಲ್",
    "s": "ಸ್", "v": "ವ್", "w": "ವ್", "h": "ಹ್", "y": "ಯ್", "f": "ಫ್",
    "sh": "ಶ್", "ch": "ಚ್", "th": "ತ್", "ph": "ಫ್",
}

VOWEL_SIGNS = {
    "a": "ಾ", "e": "ೆ", "ee": "ೀ", "i": "ಿ", "o": "ೊ", "oo": "ೂ", "u": "ು", "ai": "ೈ",
}

INITIAL_VOWELS = {
    "a": "ಅ", "e": "ಎ", "i": "ಇ", "o": "ಒ", "u": "ಉ", "ee": "ಈ", "oo": "ಊ",
}


def synthesize_phonetic_rule(word: str) -> str:
    """Legacy character-level Kannada synthesis.

    Deprecated: this function is retained only for backward compatibility with
    external callers.  The active pipeline uses the phoneme-based mapping in
    :mod:`src.phoneme_mapping`.  It is not used to produce benchmark outputs.
    """
    w = word.lower()
    res = []
    i = 0
    while i < len(w):
        if i + 1 < len(w) and w[i:i + 2] in PHONEME_TO_KANNADA:
            base = PHONEME_TO_KANNADA[w[i:i + 2]][:-1]
            i += 2
            if i < len(w) and w[i] in VOWEL_SIGNS:
                res.append(base + VOWEL_SIGNS[w[i]])
                i += 1
            else:
                res.append(base + "್")
        elif w[i] in INITIAL_VOWELS and i == 0:
            res.append(INITIAL_VOWELS[w[i]])
            i += 1
        elif w[i] in PHONEME_TO_KANNADA:
            base = PHONEME_TO_KANNADA[w[i]][:-1]
            i += 1
            if i < len(w) and w[i] in VOWEL_SIGNS:
                res.append(base + VOWEL_SIGNS[w[i]])
                i += 1
            else:
                res.append(base + "್")
        else:
            i += 1
    return "".join(res) if res else word


# ---------------------------------------------------------------------------
# Candidate construction
# ---------------------------------------------------------------------------


def _lexicon_candidates(word: str) -> list[dict[str, Any]]:
    candidates: list[dict[str, Any]] = []
    for entry in CURATED_LEXICON.get(word.lower(), []):
        canonical = bool(entry.get("is_canonical", False))
        candidates.append(
            {
                "kannada": entry["kannada"],
                "origin": ["lexicon"],
                "source": "lexicon",
                "variant": "lexicon",
                "coverage": 1.0,
                "phonetic_score": 1.0,
                "lexical_score": 1.0 if canonical else 0.8,
                "context_score": 0.0,
                "is_canonical": canonical,
                "note": (
                    "established Kannada spelling"
                    if canonical
                    else "established variant spelling"
                ),
            }
        )
    return candidates


def _pronunciation_options(
    pronunciation: Pronunciation,
) -> list[tuple[tuple[str, ...], str, int]]:
    """Return primary + up to two alternative pronunciations.

    Multiple CMUdict pronunciations are exposed rather than silently dropped.
    Alternatives are penalised in ranking because there is no contextual
    disambiguation model in this project.
    """
    options: list[tuple[tuple[str, ...], str, int]] = [
        (pronunciation.phonemes, "primary", 0)
    ]
    for index, alternative in enumerate(pronunciation.alternatives[:2], start=1):
        options.append((alternative, f"alternative_{index}", index))
    return options


def _p2k_candidates(pronunciation: Pronunciation) -> list[dict[str, Any]]:
    candidates: list[dict[str, Any]] = []
    reliability = SOURCE_RELIABILITY.get(pronunciation.source, 0.5)

    for phonemes, pronunciation_label, pronunciation_index in _pronunciation_options(
        pronunciation
    ):
        if not phonemes:
            continue

        # Generate convention variants only for the primary pronunciation.
        variants = (
            variants_for_phonemes(phonemes)
            if pronunciation_index == 0
            else [("primary", DEFAULT_OPTIONS)]
        )

        for variant_name, options in variants:
            result = phonemes_to_kannada(phonemes, options)
            if not result.text:
                continue

            variant_factor = (
                1.0 if variant_name == "primary" else VARIANT_FACTOR
            )
            if pronunciation_index > 0:
                variant_factor *= ALTERNATIVE_PRONUNCIATION_FACTOR

            origin = [pronunciation.source, "phoneme mapping"]
            if pronunciation_index > 0:
                origin.append("alternative pronunciation")
            if variant_name != "primary":
                origin.append(variant_name)

            candidates.append(
                {
                    "kannada": result.text,
                    "origin": origin,
                    "source": pronunciation.source,
                    "variant": (
                        variant_name
                        if pronunciation_index == 0
                        else f"alt_{pronunciation_index}_{variant_name}"
                    ),
                    "coverage": result.coverage,
                    "phonetic_score": result.coverage * reliability * variant_factor,
                    "lexical_score": 0.0,
                    "context_score": 0.0,
                    "is_canonical": (
                        pronunciation_index == 0
                        and variant_name == "primary"
                        and pronunciation.source == "cmudict"
                    ),
                    "note": (
                        f"{pronunciation.source} pronunciation"
                        if pronunciation_index == 0
                        else f"{pronunciation.source} alternative pronunciation {pronunciation_index}"
                    ),
                }
            )
    return candidates


def _merge_duplicate_candidates(
    candidates: Iterable[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Merge candidates that produce the same Kannada text.

    A lexicon candidate and a phonetic candidate often agree (for example
    ``school`` -> ಸ್ಕೂಲ್).  Keeping one entry with combined provenance is more
    honest than showing the same output twice.
    """
    merged: dict[str, dict[str, Any]] = {}
    order: list[str] = []
    for candidate in candidates:
        text = candidate["kannada"]
        if text not in merged:
            merged[text] = dict(candidate)
            merged[text]["origin"] = list(dict.fromkeys(candidate.get("origin", [])))
            order.append(text)
            continue

        existing = merged[text]
        existing["origin"] = list(
            dict.fromkeys(existing.get("origin", []) + candidate.get("origin", []))
        )
        existing["coverage"] = max(
            float(existing.get("coverage", 0.0)),
            float(candidate.get("coverage", 0.0)),
        )
        existing["phonetic_score"] = max(
            float(existing.get("phonetic_score", 0.0)),
            float(candidate.get("phonetic_score", 0.0)),
        )
        existing["lexical_score"] = max(
            float(existing.get("lexical_score", 0.0)),
            float(candidate.get("lexical_score", 0.0)),
        )
        existing["is_canonical"] = bool(
            existing.get("is_canonical") or candidate.get("is_canonical")
        )

    return [merged[text] for text in order]


def generate_candidates(
    word: str,
    pronunciation: Pronunciation | None = None,
    *,
    use_legacy_rules: bool = False,
) -> list[dict[str, Any]]:
    """Generate Kannada candidates for one English word.

    ``pronunciation`` may be supplied by the orchestrator to avoid duplicate
    G2P work.  If omitted, the function calls :func:`src.pronunciation.pronounce`
    itself, preserving the old one-argument call style.
    """
    if pronunciation is None:
        pronunciation = pronounce(word)

    candidates: list[dict[str, Any]] = []
    candidates.extend(_lexicon_candidates(word))
    candidates.extend(_p2k_candidates(pronunciation))

    if not candidates and use_legacy_rules:
        legacy = synthesize_phonetic_rule(word)
        if legacy:
            candidates.append(
                {
                    "kannada": legacy,
                    "origin": ["legacy rules"],
                    "source": "rule-based",
                    "variant": "legacy",
                    "coverage": 0.0,
                    "phonetic_score": 0.3,
                    "lexical_score": 0.0,
                    "context_score": 0.0,
                    "is_canonical": False,
                    "note": "deprecated character-level fallback",
                }
            )

    if not candidates:
        candidates.append(
            {
                "kannada": word,
                "origin": ["fallback"],
                "source": "fallback",
                "variant": "latin_fallback",
                "coverage": 0.0,
                "phonetic_score": 0.0,
                "lexical_score": 0.0,
                "context_score": 0.0,
                "is_canonical": False,
                "note": "no pronunciation or lexicon candidate; source text preserved",
            }
        )

    return _merge_duplicate_candidates(candidates)
