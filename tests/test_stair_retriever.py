import unittest
from app.pipeline.structural_intelligence.retrieval.stair_retriever import STAIRRetriever
from app.pipeline.structural_intelligence.retrieval.toc_tree import StructuredToCTree

class TestSTAIRRetriever(unittest.TestCase):
    def setUp(self):
        self.retriever = STAIRRetriever()

    def test_retrieve_exact_district(self):
        results = self.retriever.retrieve("bengaluru")
        self.assertGreater(len(results), 0)
        top = results[0]
        self.assertEqual(top.canonical_kannada, "ಬೆಂಗಳೂರು")
        self.assertIn("geography/districts", top.category_path)
        self.assertEqual(top.confidence, 0.98)

    def test_retrieve_governance_entity(self):
        results = self.retriever.retrieve("karnataka")
        self.assertGreater(len(results), 0)
        self.assertEqual(results[0].canonical_kannada, "ಕರ್ನಾಟಕ")

    def test_hot_update_toc_node(self):
        # Register a new entity dynamically
        self.retriever.register_verified_node(
            category_path="technology/initiatives/nexus",
            canonical_kannada="ನೆಕ್ಸಸ್",
            aliases=["nexus", "nexus-engine"],
            metadata={"domain": "ai", "project": "nexus"}
        )
        # Immediate retrieval without server restart
        results = self.retriever.retrieve("nexus")
        self.assertGreater(len(results), 0)
        self.assertEqual(results[0].canonical_kannada, "ನೆಕ್ಸಸ್")
        self.assertEqual(results[0].category_path, "technology/initiatives/nexus")

if __name__ == "__main__":
    unittest.main()


class StairStatsCacheTests(unittest.TestCase):
    def test_stats_cache_is_invalidated_by_hot_updates(self):
        from app.pipeline.structural_intelligence.retrieval.stair_retriever import STAIRRetriever

        retriever = STAIRRetriever(load_attested=False)
        before = retriever.stats()
        self.assertEqual(retriever.stats(), before)  # cached, identical
        retriever.register_verified_node("test/cache", "ಪರೀಕ್ಷಾಪದ", ["zzcachetestword"])
        after = retriever.stats()
        self.assertEqual(after["keys"], before["keys"] + 1)
        after["entries_by_tier"]["verified"] = -1  # callers cannot corrupt the cache
        self.assertNotEqual(retriever.stats()["entries_by_tier"]["verified"], -1)
