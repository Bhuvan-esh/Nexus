"""Deterministic test doubles for the PRISM scorer."""

from __future__ import annotations

from typing import Any, Dict, List

from app.pipeline.structural_intelligence.attention.prism_adapter import PrismAdapter, PrismConfig


class _Identity:
    def as_dict(self) -> Dict[str, Any]:
        return {"checkpoint": "fake", "checkpoint_step": 0, "tokenizer": "fake", "tokenizer_sha256": "0" * 64,
                "parameters": 0, "trained_sequence_length": 128}


class FakeScorer:
    """Scores candidates by a fixed preference table; records the contexts it saw."""

    def __init__(self, preferences: Dict[str, float] | None = None, context_bonus: Dict[str, Dict[str, float]] | None = None):
        self.preferences = preferences or {}
        self.context_bonus = context_bonus or {}
        self.calls: List[Dict[str, Any]] = []
        self.identity = _Identity()

    def score_candidates(self, context: str = "", candidates=None, *, left_context=None, right_context=None,
                         pll_variant="word_l2r", normalization="mean", metadata=None):
        left = left_context if left_context is not None else context
        self.calls.append({"left": left, "right": right_context, "candidates": list(candidates)})
        results = []
        for index, candidate in enumerate(candidates):
            if not candidate:
                results.append({"candidate": candidate, "input_index": index, "valid": False, "score": None,
                                "token_count": 0, "warnings": ["invalid-candidate: empty"]})
                continue
            score = self.preferences.get(candidate, -5.0)
            for cue, bonus in self.context_bonus.items():
                if cue in (left or "") or cue in (right_context or ""):
                    score += bonus.get(candidate, 0.0)
            results.append({"candidate": candidate, "input_index": index, "valid": True, "score": score,
                            "token_count": 1, "warnings": []})
        valid = sorted((r for r in results if r["valid"]), key=lambda r: (-r["score"], r["input_index"]))
        ranked = valid + [r for r in results if not r["valid"]]
        for rank, item in enumerate(ranked, 1):
            item["rank"] = rank
            item["scoring_method"] = f"fake[{pll_variant}]/{normalization}"
        return ranked


def fake_adapter(**kwargs: Any) -> PrismAdapter:
    return PrismAdapter(PrismConfig(enabled=True), scorer=FakeScorer(**kwargs))


def unavailable_adapter() -> PrismAdapter:
    from pathlib import Path

    return PrismAdapter(PrismConfig(enabled=True, checkpoint=Path("/nonexistent/prism.pt"), tokenizer=Path("/nonexistent/t.model")))
