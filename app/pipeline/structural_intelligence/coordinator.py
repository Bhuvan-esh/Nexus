"""Coordinator of the three NEXUS engines for one token.

* Engine 1 (phonetic)  -> ``rule_candidates``      [(kannada, phonetic score)]
* Engine 2 (PRISM)     -> ``attention_candidates`` [(kannada, mean PLL)]
* Engine 3 (STAIR)     -> ``retrieval_candidates`` [RetrievedEntity]

The field names are kept from the earlier tri-branch design so existing
callers keep working. PRISM scores the union of phonetic and STAIR candidates
in the supplied Kannada context; it never adds candidates of its own.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, List, Optional, Tuple

from app.pipeline.structural_intelligence.attention.prism_adapter import PrismAdapter, get_prism_adapter
from app.pipeline.structural_intelligence.phonetic.phonetic_engine import PhoneticAnalysis, PhoneticEngine, phonetic_engine
from app.pipeline.structural_intelligence.retrieval.stair_retriever import RetrievedEntity, STAIRRetriever

MAX_POOL = 18  # phonetic engine (<= 12) + STAIR (<= 5) candidates all fit
# PRISM scores the strongest phonetic candidates plus every STAIR candidate;
# low-ranked phonetic variants rarely win and dominate CPU latency.
PRISM_PHONETIC_CANDIDATES = 7


@dataclass
class TriBranchEvaluation:
    token: str
    rule_candidates: List[Tuple[str, float]] = field(default_factory=list)
    attention_candidates: List[Tuple[str, float]] = field(default_factory=list)
    retrieval_candidates: List[RetrievedEntity] = field(default_factory=list)
    phonetic: Optional[PhoneticAnalysis] = None
    prism_available: bool = True
    prism_details: List[dict] = field(default_factory=list)
    lexicon_frequencies: dict = field(default_factory=dict)
    prism_method: Optional[str] = None
    left_context: str = ""
    right_context: str = ""
    warnings: List[str] = field(default_factory=list)


class TriBranchCoordinator:
    def __init__(
        self,
        phonetic: Optional[PhoneticEngine] = None,
        retriever: Optional[STAIRRetriever] = None,
        prism: Optional[PrismAdapter] = None,
        **legacy: Any,
    ):
        # ``validator``/``context_engine`` belonged to the earlier heuristic
        # design and are accepted (and ignored) for backwards compatibility.
        self.phonetic = phonetic or phonetic_engine
        self.retriever = retriever or STAIRRetriever()
        self.prism = prism or get_prism_adapter()

    def candidates(self, token: str) -> TriBranchEvaluation:
        """Engines 1 and 3 only (no context needed)."""
        evaluation = TriBranchEvaluation(token=token)
        analysis = self.phonetic.analyze(token)
        evaluation.phonetic = analysis
        evaluation.rule_candidates = [(c.text, c.score) for c in analysis.candidates]
        evaluation.retrieval_candidates = self.retriever.retrieve(token)
        texts = [t for t, _ in evaluation.rule_candidates] + [r.canonical_kannada for r in evaluation.retrieval_candidates]
        evaluation.lexicon_frequencies = {text: self.retriever.word_frequency(text) for text in texts}
        if not evaluation.rule_candidates and not evaluation.retrieval_candidates:
            evaluation.warnings.append("no-candidates: neither the phonetic engine nor STAIR produced a spelling")
        return evaluation

    def candidate_pool(self, evaluation: TriBranchEvaluation, phonetic_limit: Optional[int] = None) -> List[str]:
        pool: List[str] = []
        for text, _ in evaluation.rule_candidates[:phonetic_limit]:
            if text not in pool:
                pool.append(text)
        for item in evaluation.retrieval_candidates:
            if item.canonical_kannada not in pool:
                pool.append(item.canonical_kannada)
        return pool[:MAX_POOL]

    def score_context(self, evaluation: TriBranchEvaluation, left_context: str = "", right_context: str = "") -> TriBranchEvaluation:
        """Engine 2: score the candidate pool with PRISM in Kannada context."""
        evaluation.left_context, evaluation.right_context = left_context, right_context
        pool = self.candidate_pool(evaluation, PRISM_PHONETIC_CANDIDATES)
        if not pool:
            evaluation.prism_available = self.prism.available
            return evaluation
        scores = self.prism.score(pool, left_context, right_context)
        if scores is None:
            evaluation.prism_available = False
            evaluation.attention_candidates = []
            evaluation.warnings.append(f"prism-unavailable: {self.prism.status().get('reason')}")
            return evaluation
        evaluation.prism_available = True
        evaluation.attention_candidates = [(s.candidate, s.score) for s in scores if s.valid and s.score is not None]
        evaluation.prism_details = [s.as_dict() for s in scores]
        evaluation.prism_method = scores[0].scoring_method if scores else None
        return evaluation

    def evaluate_token(
        self,
        token: str,
        sentence_tokens: Optional[List[str]] = None,
        token_index: int = 0,
        left_context: str = "",
        right_context: str = "",
    ) -> TriBranchEvaluation:
        """Run all three engines for one token with the given Kannada context."""
        evaluation = self.candidates(token)
        return self.score_context(evaluation, left_context, right_context)
