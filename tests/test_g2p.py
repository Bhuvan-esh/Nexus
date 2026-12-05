"""Tests for the real G2P stage (CMUdict -> g2p-en -> rule-based fallback)."""

import unittest

from src.pronunciation import (
    analyze_pronunciation,
    clear_pronunciation_cache,
    is_arpabet,
    pronounce,
    rule_based_pronunciation,
    strip_stress,
)


class TestCmudictLookup(unittest.TestCase):
    def setUp(self):
        clear_pronunciation_cache()

    def test_target_words_have_expected_cmudict_phonemes(self):
        expected = {
            "hello": ("HH", "AH0", "L", "OW1"),
            "know": ("N", "OW1"),
            "machine": ("M", "AH0", "SH", "IY1", "N"),
            "world": ("W", "ER1", "L", "D"),
            "phone": ("F", "OW1", "N"),
            "school": ("S", "K", "UW1", "L"),
            "psychology": ("S", "AY0", "K", "AA1", "L", "AH0", "JH", "IY0"),
            "computer": ("K", "AH0", "M", "P", "Y", "UW1", "T", "ER0"),
            "learning": ("L", "ER1", "N", "IH0", "NG"),
        }
        for word, phonemes in expected.items():
            with self.subTest(word=word):
                result = pronounce(word)
                self.assertEqual(result.phonemes, phonemes)
                self.assertEqual(result.source, "cmudict")
                self.assertTrue(result.has_phonemes)
                self.assertFalse(result.is_approximate)

    def test_multiple_cmudict_pronunciations_are_preserved(self):
        result = pronounce("read")
        self.assertEqual(result.source, "cmudict")
        self.assertGreaterEqual(len(result.alternatives), 1)
        self.assertIn("first used", result.note)
        # The primary pronunciation and every alternative must be valid.
        for phonemes in (result.phonemes, *result.alternatives):
            for token in phonemes:
                self.assertTrue(is_arpabet(token), token)

    def test_casing_and_surrounding_punctuation_are_normalized(self):
        self.assertEqual(pronounce("Hello").phonemes, pronounce("hello").phonemes)
        self.assertEqual(pronounce("hello!").phonemes, pronounce("hello").phonemes)
        self.assertEqual(pronounce("(know)").phonemes, pronounce("know").phonemes)

    def test_contraction_uses_cmudict(self):
        result = pronounce("don't")
        self.assertEqual(result.source, "cmudict")
        self.assertEqual(result.phonemes, ("D", "OW1", "N", "T"))

    def test_empty_word_returns_fallback(self):
        result = pronounce("")
        self.assertEqual(result.phonemes, ())
        self.assertEqual(result.source, "fallback")
        self.assertFalse(result.has_phonemes)


class TestG2PFallback(unittest.TestCase):
    def test_oov_word_uses_g2p_or_documented_fallback(self):
        # "transliteration" is absent from CMUdict.  g2p-en is the intended
        # fallback; if its optional NLTK data is unavailable, the rule-based
        # fallback is the documented last resort.
        result = pronounce("transliteration")
        self.assertIn(result.source, {"g2p-en", "rule-based"})
        self.assertTrue(result.phonemes)
        for token in result.phonemes:
            self.assertTrue(is_arpabet(token), token)
        self.assertIn("T", result.phonemes)

    def test_rule_based_fallback_handles_silent_k(self):
        phonemes = rule_based_pronunciation("know")
        self.assertEqual(phonemes[0], "N")
        self.assertIn("OW1", phonemes)
        self.assertTrue(all(is_arpabet(token) for token in phonemes))

    def test_rule_based_fallback_is_valid_arpabet(self):
        for word in ["phone", "psychology", "world", "computer", "learning"]:
            with self.subTest(word=word):
                phonemes = rule_based_pronunciation(word)
                self.assertTrue(phonemes)
                self.assertTrue(all(is_arpabet(token) for token in phonemes))


class TestCompatibilityWrapper(unittest.TestCase):
    def test_analyze_pronunciation_returns_phonemes_and_provenance(self):
        phonemes, note = analyze_pronunciation("hello")
        self.assertEqual(phonemes, ["HH", "AH0", "L", "OW1"])
        self.assertIn("cmudict", note)
        self.assertIn("HH AH0 L OW1", note)

    def test_stress_digits_are_preserved(self):
        result = pronounce("computer")
        stressed = [token for token in result.phonemes if token[-1].isdigit()]
        self.assertTrue(stressed)
        self.assertEqual(strip_stress("UW1"), "UW")


if __name__ == "__main__":
    unittest.main()
