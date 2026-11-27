from typing import Dict, Any

class ConfidenceScorer:
    """
    Confidence Calibration Engine.
    Evaluates multi-branch agreement, penalizes uncertainty, and computes a calibrated
    confidence metric (0.0 to 1.0) for primary and alternative candidates.
    """

    @classmethod
    def calibrate(cls, fused_candidate: Dict[str, Any]) -> float:
        """
        Calibrates the raw fused score into a final probability metric.
        Considers multi-branch consensus bonuses and score margin.
        """
        base_score = fused_candidate.get("fused_score", 0.50)
        consensus_count = fused_candidate.get("branch_consensus", 1)
        sources = fused_candidate.get("sources", [])

        calibrated = base_score

        # Consensus bonuses
        if consensus_count >= 3:
            # Agreement across all 3 branches indicates extreme reliability
            calibrated += 0.10
        elif consensus_count == 2:
            calibrated += 0.05

        # Grounded knowledge boost: if STAIR ToC matched with high confidence
        if "stair" in sources:
            calibrated += 0.05

        # Ensure output is strictly within [0.05, 0.99]
        return round(min(0.99, max(0.05, calibrated)), 2)
