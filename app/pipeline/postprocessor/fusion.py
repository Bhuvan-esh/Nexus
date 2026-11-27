from typing import List, Dict, Any, Tuple
from collections import defaultdict
from app.pipeline.structural_intelligence.coordinator import TriBranchEvaluation
from app.pipeline.preprocessor.normalizer import KannadaNormalizer

class CandidateFusion:
    """
    Weighted Reciprocal Rank Fusion (RRF) and Score Merging Engine.
    Synthesizes candidate rankings from Rule-Based, Self-Attention, and STAIR ToC branches,
    deduplicates orthographic equivalents, and computes fused candidate rankings.
    """

    # Branch Weights
    WEIGHT_STAIR = 1.30   # Highest weight for grounded structured knowledge
    WEIGHT_ATTENTION = 1.10 # High weight for contextual fit
    WEIGHT_RULE = 1.00     # Baseline weight for phonetic validity

    RRF_K = 60 # Smoothing constant standard for Reciprocal Rank Fusion

    @classmethod
    def fuse(cls, evaluation: TriBranchEvaluation) -> List[Dict[str, Any]]:
        """
        Fuses candidates across the three branches using Weighted Reciprocal Rank Fusion.
        Returns a sorted list of candidate dictionaries:
        [{'text': 'ಬೆಂಗಳೂರು', 'fused_score': 0.94, 'branch_consensus': 3, 'sources': [...]}]
        """
        # Map: candidate_text -> {rrf_score, sum_score, sources, branch_count}
        cand_stats: Dict[str, Dict[str, Any]] = defaultdict(lambda: {
            "rrf_score": 0.0,
            "raw_scores": {},
            "sources": set(),
        })

        # 1. Process STAIR ToC Retrieval Candidates
        for rank, item in enumerate(evaluation.retrieval_candidates, start=1):
            text = KannadaNormalizer.normalize(item.canonical_kannada)
            if not text:
                continue
            rrf_val = cls.WEIGHT_STAIR * (1.0 / (cls.RRF_K + rank))
            cand_stats[text]["rrf_score"] += rrf_val
            cand_stats[text]["raw_scores"]["stair"] = item.confidence
            cand_stats[text]["sources"].add("stair")

        # 2. Process Self-Attention Candidates
        for rank, (cand, score) in enumerate(evaluation.attention_candidates, start=1):
            text = KannadaNormalizer.normalize(cand)
            if not text:
                continue
            rrf_val = cls.WEIGHT_ATTENTION * (1.0 / (cls.RRF_K + rank))
            cand_stats[text]["rrf_score"] += rrf_val
            cand_stats[text]["raw_scores"]["attention"] = score
            cand_stats[text]["sources"].add("attention")

        # 3. Process Rule-Based Phonetic Candidates
        for rank, (cand, score) in enumerate(evaluation.rule_candidates, start=1):
            text = KannadaNormalizer.normalize(cand)
            if not text:
                continue
            rrf_val = cls.WEIGHT_RULE * (1.0 / (cls.RRF_K + rank))
            cand_stats[text]["rrf_score"] += rrf_val
            cand_stats[text]["raw_scores"]["rule"] = score
            cand_stats[text]["sources"].add("rule")

        if not cand_stats:
            return []

        # Find maximum RRF score for normalisation
        max_rrf = max(stat["rrf_score"] for stat in cand_stats.values())
        if max_rrf == 0:
            max_rrf = 1.0

        fused_candidates: List[Dict[str, Any]] = []
        for text, stat in cand_stats.items():
            # Normalized RRF score (0.0 to 1.0)
            norm_rrf = stat["rrf_score"] / max_rrf
            # Weighted average of available raw scores
            scores_list = list(stat["raw_scores"].values())
            avg_raw = sum(scores_list) / len(scores_list) if scores_list else 0.50

            # Combined fusion score: 60% RRF rank quality + 40% absolute raw score
            fused_score = round(0.60 * norm_rrf + 0.40 * avg_raw, 4)

            fused_candidates.append({
                "text": text,
                "fused_score": fused_score,
                "branch_consensus": len(stat["sources"]),
                "sources": sorted(list(stat["sources"])),
                "raw_scores": stat["raw_scores"]
            })

        # Sort descending by fused_score
        fused_candidates.sort(key=lambda x: x["fused_score"], reverse=True)
        return fused_candidates
