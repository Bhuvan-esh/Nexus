"""End-to-end tests of the NEXUS product API (app.main) with all three engines.

PRISM is replaced by a deterministic fake scorer so the expected outputs do
not depend on a particular checkpoint; ``test_prism_integration.py`` runs the
same workflow against the real model.
"""

import json
import unittest

from fastapi.testclient import TestClient

from app.core.config import settings

settings.TESTING = True

from app.main import app  # noqa: E402
from app.pipeline.orchestrator import orchestrator  # noqa: E402
from tests.fakes import FakeScorer, fake_adapter, unavailable_adapter  # noqa: E402


class EndToEndTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)
        cls.original_prism = orchestrator.coordinator.prism

    @classmethod
    def tearDownClass(cls):
        orchestrator.coordinator.prism = cls.original_prism

    def setUp(self):
        orchestrator.coordinator.prism = fake_adapter()

    def post(self, text):
        # Bypass the response cache so each test sees the current engine setup.
        from app.db.cache import cache

        cache._lru.clear()
        response = self.client.post("/api/transliterate", json={"text": text})
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def test_english_words_and_technical_terms(self):
        self.assertEqual(self.post("computer science")["primary_output"], "ಕಂಪ್ಯೂಟರ್ ಸೈನ್ಸ್")
        self.assertEqual(self.post("machine learning")["primary_output"], "ಮಷೀನ್ ಲರ್ನಿಂಗ್")

    def test_sentence_preserves_punctuation_spacing_and_original_input(self):
        data = self.post("Hello, the school is open.")
        self.assertEqual(data["input_text"], "Hello, the school is open.")
        self.assertTrue(data["primary_output"].endswith("."))
        self.assertIn(", ", data["primary_output"])
        self.assertEqual(len(data["words"]), 5)
        for word in data["words"]:
            self.assertIn(word["confidence_tier"], ("high", "medium", "low"))
            self.assertTrue(word["sources"])
            self.assertEqual(set(word["features"]), {"P", "L", "F", "X"})

    def test_personal_names_and_acronyms(self):
        self.assertEqual(self.post("Bhuvanesh")["primary_output"], "ಭುವನೇಶ್")
        self.assertEqual(self.post("DNA")["primary_output"], "ಡಿಎನ್ಎ")
        priya = self.post("Priya")
        self.assertIn(priya["primary_output"], ("ಪ್ರಿಯಾ", "ಪ್ರಿಯ"))
        self.assertTrue(priya["alternatives"], "names should expose ranked alternatives")

    def test_protected_spans_numbers_and_kannada_are_preserved(self):
        data = self.post("Visit https://example.com at 10 am")
        self.assertIn("https://example.com", data["primary_output"])
        self.assertIn("10", data["primary_output"])
        self.assertEqual(self.post("ನಮಸ್ಕಾರ ಕರ್ನಾಟಕ")["primary_output"], "ನಮಸ್ಕಾರ ಕರ್ನಾಟಕ")

    def test_unknown_word_still_produces_kannada_with_low_or_medium_confidence(self):
        data = self.post("Zyxqwort")
        self.assertRegex(data["primary_output"], r"[ಀ-೿]")
        self.assertNotEqual(data["words"][0]["confidence_tier"], "high")

    def test_prism_context_changes_the_choice_between_spellings(self):
        """Context reaches PRISM and its evidence can change the selected spelling.

        Weights are pinned here so the test checks the mechanism, not the
        currently tuned values.
        """
        from app.pipeline.postprocessor.fusion import CandidateFusion, FusionWeights

        scorer = FakeScorer(preferences={"ಪ್ರಿಯಾ": -1.0, "ಪ್ರಿಯ": -3.0}, context_bonus={"ನಾನು": {"ಪ್ರಿಯ": 5.0}})
        orchestrator.coordinator.prism = fake_adapter()
        orchestrator.coordinator.prism._scorer = scorer
        saved = CandidateFusion.weights
        CandidateFusion.weights = FusionWeights(alpha_phonetic=0.3, beta_stair=0.0, gamma_prism=0.7, delta_frequency=0.0)
        try:
            plain = orchestrator.process("Priya").words[0]
            in_context = orchestrator.process("ನಾನು Priya").words[0]
        finally:
            CandidateFusion.weights = saved
        self.assertEqual(plain.kannada, "ಪ್ರಿಯಾ")
        self.assertEqual(in_context.kannada, "ಪ್ರಿಯ")
        self.assertIn("ನಾನು", scorer.calls[-1]["left"])

    def test_fallback_when_prism_is_unavailable(self):
        orchestrator.coordinator.prism = unavailable_adapter()
        data = self.post("computer")
        self.assertEqual(data["primary_output"], "ಕಂಪ್ಯೂಟರ್")
        self.assertFalse(data["engines"]["prism_available"])
        self.assertTrue(any(w.startswith("prism-unavailable") for w in data["warnings"]))
        self.assertEqual(data["words"][0]["features"]["X"], 0.0)

    def test_validation_errors(self):
        self.assertEqual(self.client.post("/api/transliterate", json={"text": ""}).status_code, 422)
        self.assertEqual(self.client.post("/api/transliterate", json={}).status_code, 422)
        # v1.0: oversized text is 413 Payload Too Large (same code as the WebSocket path), body without echo.
        oversized = self.client.post("/api/transliterate", json={"text": "x" * 5001})
        self.assertEqual(oversized.status_code, 413)
        self.assertEqual(oversized.json()["error"]["code"], "input_too_large")
        self.assertNotIn("x" * 100, oversized.text)

    def test_batch_endpoint(self):
        response = self.client.post("/api/transliterate/batch", json={"texts": ["python", "google"]})
        self.assertEqual(response.status_code, 200)
        self.assertEqual([r["primary_output"] for r in response.json()], ["ಪೈಥಾನ್", "ಗೂಗಲ್"])

    def test_health_and_engine_status(self):
        health = self.client.get("/api/health").json()
        self.assertEqual(health["status"], "ok")
        self.assertIn("prism", health["services"])
        engines = self.client.get("/api/engines").json()
        self.assertEqual(set(engines), {"phonetic", "stair", "prism", "fusion"})
        self.assertIn("weights", engines["fusion"])

    def test_websocket_stream_contract(self):
        with self.client.websocket_connect("/ws/transliterate") as websocket:
            websocket.send_text(json.dumps({"text": "Hello, Priya!"}))
            events = []
            while True:
                event = json.loads(websocket.receive_text())
                events.append(event)
                if event["type"] in ("done", "error"):
                    break
        done = events[-1]
        self.assertEqual(done["type"], "done")
        tokens = [e for e in events if e["type"] in ("token", "span")]
        rebuilt = "".join(e["pre"] + (e.get("kannada") or e.get("text")) for e in tokens)
        self.assertEqual(rebuilt, done["final"])
        words = [e for e in events if e["type"] == "token"]
        self.assertEqual([w["source"] for w in words], ["Hello", "Priya"])
        for word in words:
            self.assertTrue(word["candidates"])
            self.assertEqual(word["candidates"][0]["kannada"], word["kannada"])
            self.assertIn("P", word["candidates"][0])
        stages = [e["name"] for e in events if e["type"] == "stage"]
        self.assertIn("contextual_scoring", stages)


if __name__ == "__main__":
    unittest.main()
