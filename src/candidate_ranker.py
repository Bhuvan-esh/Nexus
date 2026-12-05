"""Stage 6: Candidate ranking and selection.

The score is an explainable heuristic, not a calibrated probability:

    Score(k | w) = alpha * P(k) + beta * L(k) + gamma * X(k)

* ``P`` (phonetic): phoneme mapping coverage multiplied by the pronunciation
  source reliability and a small convention-variant factor.
* ``L`` (lexical): 1.0 for a canonical lexicon entry, 0.8 for a non-canonical
  lexicon variant, 0.0 for a purely phonetic candidate.
* ``X`` (context): currently 0.0 because this project does not yet implement a
  contextual disambiguation model.  It is kept for compatibility with the
  documented formulation.

The ``confident`` flag is also explicit and provenance-based: a canonical
lexicon entry, or a complete primary CMUdict pronunciation, is considered
confident.  g2p-en, rule-based and convention-variant candidates are marked
low-confidence rather than being presented as equally reliable.
"""

from __future__ import annotations

from typing import Any

DEFAULT_ALPHA = 0.5
DEFAULT_BETA = 0.5
DEFAULT_GAMMA = 0.0

# Retained for callers that used the old threshold.  Selection confidence is
# now based on provenance/coverage rather than an uncalibrated score cutoff.
CONFIDENCE_THRESHOLD_TAU = 0.70


def score_candidate(
    candidate: dict[str, Any],
    source_word: str,
    alpha: float = DEFAULT_ALPHA,
    beta: float = DEFAULT_BETA,
    gamma: float = DEFAULT_GAMMA,
) -> dict[str, Any]:
    """Compute the explainable P/L/X score for one candidate."""
    phonetic = float(candidate.get("phonetic_score", 0.0))
    lexical = float(candidate.get("lexical_score", 0.0))
    context = float(candidate.get("context_score", 0.0))

    score = alpha * phonetic + beta * lexical + gamma * context

    source = str(candidate.get("source", "unknown"))
    coverage = float(candidate.get("coverage", 0.0))
    variant = str(candidate.get("variant", "unknown"))
    lexical_canonical = lexical >= 0.8
    primary_cmudict = (
        source == "cmudict"
        and coverage >= 0.95
        and variant == "primary"
    )

    return {
        "kannada": candidate["kannada"],
        "score": round(score, 3),
        "raw_score": int(round(score * 150)),
        "P": round(phonetic, 3),
        "L": round(lexical, 3),
        "X": round(context, 3),
        "origin": list(candidate.get("origin", [])),
        "source": source,
        "variant": variant,
        "coverage": round(coverage, 3),
        "is_canonical": bool(candidate.get("is_canonical", False)),
        "confident": bool(lexical_canonical or primary_cmudict),
        "note": str(candidate.get("note", "")),
    }


def rank_candidates(
    candidates: list[dict[str, Any]],
    source_word: str,
    alpha: float = DEFAULT_ALPHA,
    beta: float = DEFAULT_BETA,
    gamma: float = DEFAULT_GAMMA,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Rank candidates and return ``(best, all_ranked)``.

    Ties are resolved by phonetic score, then lexical score, while preserving
    the generator's stable order (lexicon first, then primary phonemes, then
    variants).
    """
    if not candidates:
        fallback = {
            "kannada": source_word,
            "score": 0.0,
            "raw_score": 0,
            "P": 0.0,
            "L": 0.0,
            "X": 0.0,
            "origin": ["fallback"],
            "source": "fallback",
            "variant": "latin_fallback",
            "coverage": 0.0,
            "is_canonical": False,
            "confident": False,
            "note": "no candidates",
        }
        return fallback, [fallback]

    scored = [
        score_candidate(candidate, source_word, alpha, beta, gamma)
        for candidate in candidates
    ]
    ranked = sorted(
        scored,
        key=lambda item: (item["score"], item["P"], item["L"]),
        reverse=True,
    )
    return ranked[0], ranked
