import unittest
from app.pipeline.postprocessor.verification import VerificationRouter
from app.core.constants import ConfidenceTier, ActionTier

class TestVerificationRouter(unittest.TestCase):
    def test_route_high_confidence_accept(self):
        fused = [
            {"text": "ಕರ್ನಾಟಕ", "fused_score": 0.85, "branch_consensus": 3, "sources": ["rule", "attention", "stair"]},
            {"text": "ಕರ್ಣಾಟಕ", "fused_score": 0.50, "branch_consensus": 1, "sources": ["rule"]}
        ]
        text, conf, conf_tier, action, alts = VerificationRouter.route(fused)
        self.assertEqual(text, "ಕರ್ನಾಟಕ")
        self.assertEqual(conf_tier, ConfidenceTier.HIGH)
        self.assertEqual(action, ActionTier.ACCEPT)
        self.assertGreaterEqual(len(alts), 1)

    def test_route_medium_confidence_alternatives(self):
        fused = [
            {"text": "ಸಂಭವ್ಯ", "fused_score": 0.60, "branch_consensus": 1, "sources": ["rule"]},
            {"text": "ಸಂಭವ್ಯತೆ", "fused_score": 0.55, "branch_consensus": 1, "sources": ["rule"]}
        ]
        text, conf, conf_tier, action, alts = VerificationRouter.route(fused)
        self.assertEqual(conf_tier, ConfidenceTier.MEDIUM)
        self.assertEqual(action, ActionTier.ALTERNATIVES)
        self.assertGreaterEqual(len(alts), 1)

    def test_route_low_confidence_manual_verification(self):
        fused = [
            {"text": "xyz", "fused_score": 0.30, "branch_consensus": 1, "sources": ["rule"]}
        ]
        text, conf, conf_tier, action, alts = VerificationRouter.route(fused)
        self.assertEqual(conf_tier, ConfidenceTier.LOW)
        self.assertEqual(action, ActionTier.MANUAL_VERIFICATION)

if __name__ == "__main__":
    unittest.main()
