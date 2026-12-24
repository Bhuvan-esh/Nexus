import unittest
from app.pipeline.structural_intelligence.attention.contextualizer import ContextualEngine

class TestContextualEngine(unittest.TestCase):
    def setUp(self):
        self.engine = ContextualEngine()

    def test_disambiguate_with_context(self):
        sentence = ["naanu", "oota", "madide"]
        candidates = ["ಊಟ", "ಉಟ"]
        ranked = self.engine.disambiguate(candidates, sentence, target_index=1)
        self.assertGreater(len(ranked), 0)
        # 'ಊಟ' should be ranked first given 'madide' context
        self.assertEqual(ranked[0][0], "ಊಟ")
        self.assertGreaterEqual(ranked[0][1], 0.70)

if __name__ == "__main__":
    unittest.main()
