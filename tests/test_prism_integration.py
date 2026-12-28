"""Integration with the real PRISM checkpoint (skipped when it is not present)."""

import time
import unittest

from app.pipeline.structural_intelligence.attention.prism_adapter import PrismAdapter, PrismConfig
from app.pipeline.structural_intelligence.coordinator import TriBranchCoordinator
from app.pipeline.orchestrator import PipelineOrchestrator

CONFIG = PrismConfig(enabled=True)


@unittest.skipUnless(CONFIG.checkpoint.is_file() and CONFIG.tokenizer.is_file(), "PRISM checkpoint not available")
class RealPrismTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.adapter = PrismAdapter(PrismConfig(enabled=True))
        assert cls.adapter.available, cls.adapter.status()

    def test_model_identity_and_tokenizer_fingerprint_are_reported(self):
        status = self.adapter.status()
        self.assertTrue(status["available"])
        self.assertEqual(len(status["model"]["tokenizer_sha256"]), 64)
        self.assertGreater(status["model"]["parameters"], 7_000_000)

    def test_conventional_spellings_outscore_malformed_ones(self):
        pairs = [
            ("ಕಂಪ್ಯೂಟರ್", "ಕೋಂಪುತೇರ್", "ನಾನು ಹೊಸ", "ಖರೀದಿಸಿದೆ"),
            ("ಬೆಂಗಳೂರು", "ಬೇಂಗಲುರು", "ಅವರು", "ನಗರದಲ್ಲಿ ವಾಸಿಸುತ್ತಾರೆ"),
            ("ಇಂಟರ್ನೆಟ್", "ಇನ್ತೇರ್ನೇತ್", "", "ಸಂಪರ್ಕ ಇಲ್ಲ"),
        ]
        for good, bad, left, right in pairs:
            ranked = self.adapter.score([bad, good], left, right)
            self.assertEqual(ranked[0].candidate, good, f"{good} vs {bad}: {[r.as_dict() for r in ranked]}")

    def test_full_pipeline_with_real_prism_and_latency(self):
        orchestrator = PipelineOrchestrator(TriBranchCoordinator(prism=self.adapter))
        orchestrator.process("warm up")
        started = time.perf_counter()
        response = orchestrator.process("Priya opened her laptop in Bengaluru.")
        elapsed = time.perf_counter() - started
        self.assertTrue(response.engines["prism_available"])
        self.assertRegex(response.primary_output, r"[ಀ-೿]")
        self.assertTrue(all("prism" in w.provenance for w in response.words if w.features["X"] > 0))
        # Six words on CPU: generous bound that still catches pathological slowdowns.
        self.assertLess(elapsed / len(response.words), 2.0)


if __name__ == "__main__":
    unittest.main()
