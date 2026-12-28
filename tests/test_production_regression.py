"""End-to-end production regression suite (public API: REST + WebSocket).

Uses the deterministic fake PRISM scorer so results do not depend on a
checkpoint. Checks, for every category, that Kannada text is never altered,
English words are never skipped, whitespace/punctuation/order are preserved,
nothing is deleted or duplicated, and REST and WebSocket agree.
"""

import json
import re
import unittest

from fastapi.testclient import TestClient

from app.core.config import settings

settings.TESTING = True

from app.main import app  # noqa: E402
from app.pipeline.extraction.tokenizer import AksharaTokenizer  # noqa: E402
from app.pipeline.orchestrator import orchestrator  # noqa: E402
from app.pipeline.preprocessor.normalizer import KannadaNormalizer  # noqa: E402
from tests.fakes import fake_adapter  # noqa: E402

LATIN = re.compile(r"[A-Za-z]")
KANNADA = re.compile(r"[ಀ-೿]")

CASES = {
    "pure_english": "The school opens on Monday",
    "pure_kannada": "ಕನ್ನಡ ನಾಡು ನುಡಿ ಸಂಸ್ಕೃತಿ",
    "mixed_one_name": "ನಮ್ಮ ಶಾಲೆಗೆ Anand ಬಂದರು",
    "mixed_many_words": "ನಾನು laptop ಮತ್ತು mobile phone ಖರೀದಿಸಿದೆ",
    "english_proper_nouns": "Elon Musk visited Tesla factory",
    "indian_names": "Ramesh Suresh Lakshmi Basavaraj",
    "repeated_words": "ok ok ಸರಿ ok",
    "punctuation": "ಹೌದು, (Python) ಸುಲಭ! \"Java\"? ಕಷ್ಟ...",
    "numbers": "2025ರಲ್ಲಿ 3 iPhone ಮತ್ತು 4.5 kg sugar",
    "unicode_decomposed_kannada": "ಕೊಡು Google",  # ಕೊಡು written decomposed
    "unicode_joiners": "ಪ್‍ರ Hello ಕ‌ನ್ನ",
    "emoji_and_symbols": "ಹಾಯ್ 😀 Hello ₹500 @user #tag",
    "multiline": "ಮೊದಲ ಸಾಲು Rahul\nಎರಡನೇ ಸಾಲು Priya",
}


def _non_latin_pieces(text):
    tokens = AksharaTokenizer.tokenize_text(text)
    return [t["value"] for t in tokens if t["type"] != "whitespace" and not (t.get("script") == "latn" and t.get("transliterable"))]


class ProductionRegressionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)
        cls.original_prism = orchestrator.coordinator.prism
        orchestrator.coordinator.prism = fake_adapter()

    @classmethod
    def tearDownClass(cls):
        orchestrator.coordinator.prism = cls.original_prism

    def rest(self, text):
        from app.db.cache import cache

        cache._lru.clear()
        response = self.client.post("/api/v1/transliterate", json={"text": text})
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def ws(self, text):
        with self.client.websocket_connect("/ws/transliterate") as websocket:
            websocket.send_text(json.dumps({"text": text}))
            events = []
            while True:
                event = json.loads(websocket.receive_text())
                events.append(event)
                if event["type"] in ("done", "error"):
                    return events

    def check_case(self, name, text):
        body = self.rest(text)
        out = body["primary_output"]
        tokens = AksharaTokenizer.tokenize_text(text)  # v1.0: original text preserved
        latin_words = [t["value"] for t in tokens if t.get("script") == "latn" and t.get("transliterable")]
        # English words are never skipped and never left in Latin script.
        self.assertEqual([w["source"] for w in body["words"]], latin_words, name)
        for word in body["words"]:
            self.assertRegex(word["kannada"], KANNADA, f"{name}: {word['source']}")
            self.assertNotRegex(word["kannada"], LATIN, f"{name}: {word['source']}")
        # Kannada words and protected spans survive verbatim, in order, exactly once.
        kept = _non_latin_pieces(text)
        cursor = 0
        plain = out.replace("‌", "")
        for piece in kept:
            position = plain.find(piece.replace("‌", ""), cursor)
            self.assertGreaterEqual(position, 0, f"{name}: {piece!r} missing or out of order in {out!r}")
            cursor = position + len(piece.replace("‌", ""))
        # Reconstruction: exactly one output piece per token (no deletion, no duplication).
        by_index = {w["index"]: w["kannada"] for w in body["words"]}
        rebuilt = "".join(by_index.get(i, t["value"]) for i, t in enumerate(tokens))
        self.assertEqual(plain, rebuilt.replace("‌", ""), name)
        # Whitespace is preserved exactly: same whitespace runs, in the same places.
        self.assertEqual(re.findall(r"\s+", out), re.findall(r"\s+", text), name)
        self.assertEqual(len(out.split()), len(text.split()), name)
        # REST and WebSocket produce the same final text.
        events = self.ws(text)
        self.assertEqual(events[-1]["type"], "done", name)
        self.assertEqual(events[-1]["final"], out, name)
        return body

    def test_all_categories(self):
        for name, text in CASES.items():
            with self.subTest(case=name):
                self.check_case(name, text)

    def test_pure_kannada_unchanged_on_both_paths(self):
        body = self.check_case("pure_kannada", CASES["pure_kannada"])
        self.assertEqual(body["primary_output"], CASES["pure_kannada"])
        self.assertEqual(body["words"], [])

    def test_mixed_sentence_routes_via_websocket_too(self):
        events = self.ws(CASES["mixed_one_name"])
        tokens = [e for e in events if e["type"] == "token"]
        self.assertEqual([t["source"] for t in tokens], ["Anand"])
        rebuilt = "".join(e["pre"] + (e.get("kannada") or e.get("text")) for e in events if e["type"] in ("token", "span"))
        self.assertEqual(rebuilt, events[-1]["final"])

    def test_long_sentence(self):
        text = " ".join(["ಇಂದು ನಾವು"] + ["computer science ಕಲಿತೆವು"] * 40)
        body = self.check_case("long", text)
        self.assertEqual(len(body["words"]), 80)

    def test_empty_input_is_rejected_or_empty(self):
        response = self.client.post("/api/v1/transliterate", json={"text": ""})
        self.assertIn(response.status_code, (200, 422))
        if response.status_code == 200:
            self.assertEqual(response.json()["primary_output"], "")

    def test_cache_key_respects_case(self):
        from app.db.cache import cache

        cache._lru.clear()
        upper = self.client.post("/api/v1/transliterate", json={"text": "DNA"}).json()["primary_output"]
        lower = self.client.post("/api/v1/transliterate", json={"text": "dna"}).json()["primary_output"]
        self.assertEqual(upper, "ಡಿಎನ್ಎ")
        self.assertNotEqual(upper, lower)

    def test_routing_metadata_reported(self):
        body = self.rest(CASES["mixed_many_words"])
        self.assertEqual(body["detected_language"], "mixed")
        self.assertEqual(body["engines"]["routing"]["latin_words"], 3)
        self.assertEqual(body["engines"]["routing"]["kannada_words"], 3)


if __name__ == "__main__":
    unittest.main()
