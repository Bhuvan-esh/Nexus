import unittest
from app.core.telemetry import TelemetryEmitter

class TestTelemetry(unittest.TestCase):
    def setUp(self):
        self.emitter = TelemetryEmitter()

    def test_emit_and_get_stats(self):
        self.emitter.emit_transliteration_metric(
            input_text="namaskara",
            detected_lang="kn-Latn",
            confidence=0.95,
            confidence_tier="high",
            latency_ms=12.5,
            cache_hit=False
        )
        self.emitter.emit_transliteration_metric(
            input_text="namaskara",
            detected_lang="kn-Latn",
            confidence=0.95,
            confidence_tier="high",
            latency_ms=1.5,
            cache_hit=True
        )
        stats = self.emitter.get_stats()
        self.assertEqual(stats["total_queries"], 2)
        self.assertEqual(stats["avg_latency_ms"], 7.0)

if __name__ == "__main__":
    unittest.main()
