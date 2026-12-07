"""Regression tests for the WebSocket event contract and text preservation."""

import unittest

from src.transliteration import transliterate, transliterate_stream


class TestStreamContract(unittest.TestCase):
    def test_done_event_contract(self):
        events = list(transliterate_stream("hello"))
        done = next(e for e in events if e["type"] == "done")

        self.assertEqual(done["final"], "ಹೆಲ್ಲೋ")
        self.assertIsInstance(done["total_ms"], int)
        self.assertIsInstance(done["summary"], dict)
        # Canonical snake_case keys only; no legacy aliases leak out.
        self.assertNotIn("text", done)
        self.assertNotIn("totalMs", done)

    def test_candidate_score_mapping(self):
        events = list(transliterate_stream("hello"))
        token = next(e for e in events if e["type"] == "token")

        self.assertIn("score", token)
        self.assertNotIn("confidence", token)
        for candidate in token["candidates"]:
            self.assertIn("score", candidate)
            self.assertNotIn("fused_score", candidate)
            self.assertGreaterEqual(candidate["score"], 0.0)
            self.assertLessEqual(candidate["score"], 1.0)

    def test_punctuation_and_spacing_preserved(self):
        self.assertEqual(
            transliterate("The school is open.")["output"],
            "ದ ಸ್ಕೂಲ್ ಈಸ್ ಓಪನ್.",
        )
        self.assertEqual(
            transliterate("hello, world!")["output"],
            "ಹೆಲ್ಲೋ, ವರ್ಲ್ಡ್!",
        )

    def test_line_breaks_preserved(self):
        self.assertIn("\n", transliterate("hello\nworld")["output"])

    def test_url_preserved_with_surrounding_spacing(self):
        output = transliterate("Visit https://example.com now")["output"]
        self.assertIn(" https://example.com ", output)

    def test_token_pre_separators(self):
        events = list(transliterate_stream("hello, world!"))
        tokens = [e for e in events if e["type"] == "token"]
        self.assertEqual([t["pre"] for t in tokens], ["", "", " ", ""])


if __name__ == "__main__":
    unittest.main()
