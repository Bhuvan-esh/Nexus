import unittest

from app.pipeline.structural_intelligence.coordinator import TriBranchCoordinator
from tests.fakes import fake_adapter


class TestTriBranchCoordinator(unittest.TestCase):
    def setUp(self):
        # PRISM is replaced by a deterministic fake so the test does not depend
        # on a trained checkpoint; test_prism_integration.py covers the real model.
        self.coordinator = TriBranchCoordinator(prism=fake_adapter(preferences={"ಬೆಂಗಳೂರು": -0.1}))

    def test_evaluate_token_multi_branch(self):
        evaluation = self.coordinator.evaluate_token(
            token="bengaluru",
            sentence_tokens=["naanu", "bengaluru", "ge", "hode"],
            token_index=1,
            left_context="ನಾನು",
            right_context="ಹೋದೆ",
        )
        self.assertEqual(evaluation.token, "bengaluru")
        # Engine 1 (phonetic)
        self.assertGreater(len(evaluation.rule_candidates), 0)
        # Engine 2 (PRISM contextual scores of the pooled candidates)
        self.assertGreater(len(evaluation.attention_candidates), 0)
        self.assertEqual(evaluation.attention_candidates[0][0], "ಬೆಂಗಳೂರು")
        # Engine 3 (STAIR)
        self.assertGreater(len(evaluation.retrieval_candidates), 0)
        self.assertEqual(evaluation.retrieval_candidates[0].canonical_kannada, "ಬೆಂಗಳೂರು")


if __name__ == "__main__":
    unittest.main()
