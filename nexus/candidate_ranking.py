"""Score and select a transliteration candidate."""


def score_candidate(candidate: dict[str, object], pattern_count: int) -> int:
    """Score candidates using dictionary evidence and simple sound evidence.

    A dictionary match adds 100 points; a rule candidate adds 45. Each
    recognized pronunciation spelling pattern adds 2 points, and a candidate
    containing only Kannada Unicode letters/marks adds 5 points. A Latin
    fallback loses 25 points. The dictionary is therefore preferred when
    available, while rules provide the documented fallback for unknown words.
    """
    sources = candidate["sources"]
    assert isinstance(sources, list)
    score = 0
    if "dictionary" in sources:
        score += 100
    if "phonetic rules" in sources:
        score += 45
    if "Latin fallback" in sources:
        score -= 25
    score += 2 * pattern_count

    text = str(candidate["text"])
    if text and all("\u0c80" <= char <= "\u0cff" or char.isspace() for char in text):
        score += 5
    return score


def rank_candidates(
    candidates: list[dict[str, object]], pattern_count: int = 0
) -> list[dict[str, object]]:
    """Return candidates from highest score to lowest score."""
    ranked = []
    for candidate in candidates:
        item = dict(candidate)
        item["score"] = score_candidate(candidate, pattern_count)
        ranked.append(item)
    return sorted(ranked, key=lambda item: int(item["score"]), reverse=True)


def select_candidate(
    candidates: list[dict[str, object]], pattern_count: int = 0
) -> dict[str, object]:
    """Return the highest-ranked candidate, or a visible fallback if empty."""
    ranked = rank_candidates(candidates, pattern_count)
    if ranked:
        return ranked[0]
    return {"text": "", "sources": ["empty fallback"], "score": -100}
