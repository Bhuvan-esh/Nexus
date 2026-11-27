import unittest
from app.pipeline.postprocessor.confidence_scorer import ConfidenceScorer

class TestConfidenceScorer(unittest.TestCase):
    def test_three_branch_consensus_bonus(self):
        candidate_high = {
            "text": "ಬೆಂಗಳೂರು",
            "fused_score": 0.82,
            "branch_consensus": 3,
            "sources": ["rule", "attention", "stair"]
        }
        calibrated = ConfidenceScorer.calibrate(candidate_high)
        # 0.82 + 0.10 (consensus 3) + 0.05 (stair boost) = 0.97
        self.assertGreaterEqual(calibrated, 0.95)

    def test_single_branch_low_confidence(self):
        candidate_low = {
            "text": "ಅಪರಿಚಿತ",
            "fused_score": 0.35,
            "branch_consensus": 1,
            "sources": ["rule"]
        }
        calibrated = ConfidenceScorer.calibrate(candidate_low)
        self.assertLess(calibrated, 0.50)

if __name__ == "__main__":
    unittest.main()
