import unittest
from app.pipeline.structural_intelligence.coordinator import TriBranchCoordinator

class TestTriBranchCoordinator(unittest.TestCase):
    def setUp(self):
        self.coordinator = TriBranchCoordinator()

    def test_evaluate_token_multi_branch(self):
        sentence = ["naanu", "bengaluru", "ge", "hode"]
        evaluation = self.coordinator.evaluate_token(
            token="bengaluru",
            sentence_tokens=sentence,
            token_index=1
        )
        self.assertEqual(evaluation.token, "bengaluru")
        # Branch 1 (Rule-based)
        self.assertGreater(len(evaluation.rule_candidates), 0)
        # Branch 2 (Attention Contextual)
        self.assertGreater(len(evaluation.attention_candidates), 0)
        # Branch 3 (STAIR ToC Retrieval)
        self.assertGreater(len(evaluation.retrieval_candidates), 0)
        self.assertEqual(evaluation.retrieval_candidates[0].canonical_kannada, "ಬೆಂಗಳೂರು")

if __name__ == "__main__":
    unittest.main()
