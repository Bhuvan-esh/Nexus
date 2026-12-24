"""End-to-end regression tests for the required NEXUS transliteration targets."""

import unicodedata
import unittest

from src.transliteration import transliterate, transliterate_stream


def token_event(text):
    events = list(transliterate_stream(text))
    return next(event for event in events if event["type"] == "token")


class TestRequiredTargets(unittest.TestCase):
    def test_required_target_cases(self):
        cases = {
            "hello": "ಹೆಲ್ಲೋ",
            "know": "ನೋ",
            "machine": "ಮಷೀನ್",
            "world": "ವರ್ಲ್ಡ್",
            "phone": "ಫೋನ್",
            "school": "ಸ್ಕೂಲ್",
            "psychology": "ಸೈಕಾಲಜಿ",
            "computer": "ಕಂಪ್ಯೂಟರ್",
            "learning": "ಲರ್ನಿಂಗ್",
            "machine learning": "ಮಷೀನ್ ಲರ್ನಿಂಗ್",
        }
        for source, expected in cases.items():
            with self.subTest(source=source):
                self.assertEqual(transliterate(source)["output"], expected)

    def test_old_character_rule_artifacts_are_gone(self):
        artifacts = {
            "know": "ಕ್ನೊವ್",
            "world": "ವೊರ್ಲ್ಡ್",
            "phone": "ಫೊನೆ",
            "psychology": "ಪ್ಸ್ಯ್ಚೊಲೊಗ್ಯ್",
        }
        for source, artifact in artifacts.items():
            with self.subTest(source=source):
                self.assertNotEqual(transliterate(source)["output"], artifact)


class TestTextPreservation(unittest.TestCase):
    def test_punctuation_and_spacing(self):
        self.assertEqual(
            transliterate("hello, world!")["output"],
            "ಹೆಲ್ಲೋ, ವರ್ಲ್ಡ್!",
        )

    def test_newlines_are_preserved(self):
        self.assertEqual(
            transliterate("hello\nworld")["output"],
            "ಹೆಲ್ಲೋ\nವರ್ಲ್ಡ್",
        )

    def test_digits_are_preserved_not_transliterated(self):
        output = transliterate("I have 2 apples.")["output"]
        self.assertIn("2", output)
        self.assertNotIn("೨", output)
        self.assertIn("ಆಪಲ್", output)

    def test_url_is_preserved(self):
        url = "https://example.com/test?id=123"
        output = transliterate(f"Visit {url} now")["output"]
        self.assertIn(url, output)

    def test_email_is_preserved(self):
        email = "contact@nexus.org"
        output = transliterate(f"Write to {email}")["output"]
        self.assertIn(email, output)

    def test_inline_code_is_preserved(self):
        code = "`print()`"
        output = transliterate(f"Run {code} now")["output"]
        self.assertIn(code, output)

    def test_output_is_nfc(self):
        for source in ["hello", "machine learning", "psychology", "hello, world!"]:
            with self.subTest(source=source):
                output = transliterate(source)["output"]
                self.assertEqual(output, unicodedata.normalize("NFC", output))


class TestProvenanceAndRanking(unittest.TestCase):
    def test_cmudict_provenance_and_phonemes(self):
        token = token_event("world")
        self.assertEqual(token["kannada"], "ವರ್ಲ್ಡ್")
        self.assertEqual(token["pronunciation_source"], "cmudict")
        self.assertEqual(token["phonemes"], ["W", "ER1", "L", "D"])
        self.assertTrue(token["confident"])

    def test_g2p_en_or_rule_fallback_is_marked_low_confidence(self):
        token = token_event("transliteration")
        self.assertIn(token["pronunciation_source"], {"g2p-en", "rule-based"})
        self.assertFalse(token["confident"])
        self.assertTrue(token["phonemes"])

    def test_candidate_diagnostics_are_present(self):
        token = token_event("computer")
        self.assertGreaterEqual(len(token["candidates"]), 1)
        for candidate in token["candidates"]:
            self.assertIn("source", candidate)
            self.assertIn("variant", candidate)
            self.assertIn("coverage", candidate)
            self.assertIn("origin", candidate)
            self.assertGreaterEqual(candidate["score"], 0.0)
            self.assertLessEqual(candidate["score"], 1.0)
            self.assertIsInstance(candidate["raw_score"], int)

    def test_lexicon_override_wins_for_hello(self):
        token = token_event("hello")
        self.assertEqual(token["kannada"], "ಹೆಲ್ಲೋ")
        self.assertEqual(token["candidates"][0]["kannada"], "ಹೆಲ್ಲೋ")
        self.assertEqual(token["candidates"][0]["score"], 1.0)
        self.assertIn("lexicon", token["candidates"][0]["origin"])

    def test_lexicon_and_phonetic_evidence_are_merged(self):
        token = token_event("computer")
        self.assertEqual(token["kannada"], "ಕಂಪ್ಯೂಟರ್")
        origins = set(token["candidates"][0]["origin"])
        self.assertIn("lexicon", origins)
        self.assertIn("cmudict", origins)
        self.assertIn("phoneme mapping", origins)

    def test_multiple_cmudict_pronunciations_are_exposed(self):
        token = token_event("read")
        texts = [candidate["kannada"] for candidate in token["candidates"]]
        self.assertIn("ರೆಡ್", texts)
        self.assertIn("ರೀಡ್", texts)
        # The primary pronunciation remains first by score.
        self.assertEqual(token["candidates"][0]["kannada"], "ರೆಡ್")

    def test_phonetic_candidate_outranks_its_convention_variants(self):
        token = token_event("transliteration")
        texts = [candidate["kannada"] for candidate in token["candidates"]]
        self.assertEqual(texts[0], "ಟ್ರಾನ್ಜ್ಲಿಟೇಷನ್")
        self.assertIn("ಟ್ರಾನ್ಸ್ಲಿಟೇಷನ್", texts)
        self.assertGreater(
            token["candidates"][0]["score"],
            token["candidates"][-1]["score"],
        )


if __name__ == "__main__":
    unittest.main()
