import unittest
from app.pipeline.structural_intelligence.coordinator import TriBranchEvaluation
from app.pipeline.structural_intelligence.retrieval.stair_retriever import RetrievedEntity
from app.pipeline.postprocessor.fusion import CandidateFusion

class TestCandidateFusion(unittest.TestCase):
    def test_weighted_rrf_multi_branch(self):
        eval_result = TriBranchEvaluation(
            token="bengaluru",
            rule_candidates=[("ಬೆಂಗಳೂರು", 0.90), ("ಬೆನ್ಗಳೂರು", 0.70)],
            attention_candidates=[("ಬೆಂಗಳೂರು", 0.85), ("ಬೆಂಗಳೂರಿಗೆ", 0.60)],
            retrieval_candidates=[
                RetrievedEntity(
                    canonical_kannada="ಬೆಂಗಳೂರು",
                    category_path="geography/districts/bengaluru_urban",
                    matched_alias="bengaluru",
                    confidence=0.98,
                    metadata={}
                )
            ]
        )
        fused = CandidateFusion.fuse(eval_result)
        self.assertGreater(len(fused), 0)
        # 'ಬೆಂಗಳೂರು' was matched in all 3 branches, so it must be rank 1
        top = fused[0]
        self.assertEqual(top["text"], "ಬೆಂಗಳೂರು")
        self.assertEqual(top["branch_consensus"], 3)
        # Engine names: phonetic (Engine 1), prism (Engine 2), stair (Engine 3).
        self.assertIn("stair", top["sources"])
        self.assertIn("prism", top["sources"])
        self.assertIn("phonetic", top["sources"])

    def test_deduplication(self):
        # Two identical candidates with different spacing or NFC forms should fuse into one
        eval_result = TriBranchEvaluation(
            token="kannada",
            rule_candidates=[("ಕನ್ನಡ", 0.90)],
            attention_candidates=[("ಕನ್ನಡ", 0.90)],
            retrieval_candidates=[]
        )
        fused = CandidateFusion.fuse(eval_result)
        texts = [f["text"] for f in fused]
        self.assertEqual(texts.count("ಕನ್ನಡ"), 1)

if __name__ == "__main__":
    unittest.main()
