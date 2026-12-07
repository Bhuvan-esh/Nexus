"""Unit tests for ARPAbet -> Kannada phoneme mapping."""

import unicodedata
import unittest

from src.phoneme_mapping import (
    P2KOptions,
    phonemes_to_kannada,
    variants_for_phonemes,
)
from src.pronunciation import pronounce


def convert(phonemes, **options):
    return phonemes_to_kannada(phonemes, P2KOptions(**options)).text


class TestVowelMapping(unittest.TestCase):
    def test_independent_vowels(self):
        expected = {
            "AA": "ಆ",
            "AE": "ಆ",
            "AH": "ಅ",
            "AO": "ಆ",
            "AW": "ಔ",
            "AY": "ಐ",
            "EH": "ಎ",
            "ER": "ಎರ್",
            "EY": "ಏ",
            "IH": "ಇ",
            "IY": "ಈ",
            "OW": "ಓ",
            "OY": "ಒಯ್",
            "UH": "ಉ",
            "UW": "ಊ",
        }
        for phoneme, expected_text in expected.items():
            with self.subTest(phoneme=phoneme):
                self.assertEqual(convert([phoneme]), expected_text)

    def test_matra_after_consonant(self):
        expected = {
            "AA": "ಕಾ",
            "AE": "ಕ್ಯಾ",
            "AH": "ಕ",
            "AO": "ಕಾ",
            "AW": "ಕೌ",
            "AY": "ಕೈ",
            "EH": "ಕೆ",
            "EY": "ಕೇ",
            "IH": "ಕಿ",
            "IY1": "ಕೀ",
            "IY0": "ಕಿ",
            "OW": "ಕೋ",
            "OY": "ಕೊಯ್",
            "UH": "ಕು",
            "UW1": "ಕೂ",
            "UW0": "ಕು",
        }
        for phoneme, expected_text in expected.items():
            with self.subTest(phoneme=phoneme):
                self.assertEqual(convert(["K", phoneme]), expected_text)

    def test_stress_policy_is_explicit_and_limited(self):
        # IY/UW use stress to choose short vs long in the default convention.
        self.assertEqual(convert(["K", "IY1"]), "ಕೀ")
        self.assertEqual(convert(["K", "IY0"]), "ಕಿ")
        self.assertEqual(convert(["K", "UW1"]), "ಕೂ")
        self.assertEqual(convert(["K", "UW0"]), "ಕು")

        # Explicit overrides are available and documented.
        self.assertEqual(convert(["K", "IY0"], tense_vowel_length="long"), "ಕೀ")
        self.assertEqual(convert(["K", "IY1"], tense_vowel_length="short"), "ಕಿ")

        # Stress is not treated as a general length predictor.
        self.assertEqual(convert(["K", "AA1"]), convert(["K", "AA0"]))
        self.assertEqual(convert(["K", "AO1"]), convert(["K", "AO0"]))
        self.assertEqual(convert(["K", "EH1"]), convert(["K", "EH0"]))


class TestConsonantAndClusterMapping(unittest.TestCase):
    def test_simple_consonants(self):
        self.assertEqual(convert(["K", "AH", "T"]), "ಕಟ್")
        self.assertEqual(convert(["B", "AH", "D"]), "ಬಡ್")
        self.assertEqual(convert(["M", "AH", "N"]), "ಮನ್")

    def test_er_rendering(self):
        self.assertEqual(convert(["K", "ER1"]), "ಕರ್")
        self.assertEqual(convert(["ER1"]), "ಎರ್")
        self.assertEqual(convert(["W", "ER1", "L", "D"]), "ವರ್ಲ್ಡ್")

    def test_initial_and_final_clusters(self):
        self.assertEqual(convert(["S", "K", "UW1", "L"]), "ಸ್ಕೂಲ್")
        self.assertEqual(convert(["S", "T", "R", "EY1", "N", "JH"]), "ಸ್ಟ್ರೇಂಜ್")

    def test_ng_handling(self):
        self.assertEqual(convert(["S", "IH1", "NG"]), "ಸಿಂಗ್")
        self.assertEqual(convert(["S", "IH1", "NG", "ER0"]), "ಸಿಂಗರ್")
        self.assertEqual(convert(["L", "ER1", "N", "IH0", "NG"]), "ಲರ್ನಿಂಗ್")
        self.assertEqual(
            convert(["S", "IH1", "NG"], final_ng_as_nga=False),
            "ಸಿಂ",
        )

    def test_nasal_assimilation(self):
        self.assertEqual(
            convert(["K", "AH0", "M", "P", "Y", "UW1", "T", "ER0"]),
            "ಕಂಪ್ಯೂಟರ್",
        )
        self.assertEqual(convert(["AY1", "L", "AH0", "N", "D"]), "ಐಲಂಡ್")
        self.assertEqual(
            convert(["S", "T", "R", "EY1", "N", "JH"]),
            "ಸ್ಟ್ರೇಂಜ್",
        )

    def test_nasal_assimilation_can_be_disabled(self):
        self.assertEqual(
            convert(
                ["K", "AH0", "M", "P", "Y", "UW1", "T", "ER0"],
                assimilate_nasals=False,
            ),
            "ಕಮ್ಪ್ಯೂಟರ್",
        )


class TestTargetWords(unittest.TestCase):
    def test_target_words_from_real_g2p(self):
        expected = {
            "know": "ನೋ",
            "machine": "ಮಷೀನ್",
            "world": "ವರ್ಲ್ಡ್",
            "phone": "ಫೋನ್",
            "school": "ಸ್ಕೂಲ್",
            "psychology": "ಸೈಕಾಲಜಿ",
            "computer": "ಕಂಪ್ಯೂಟರ್",
            "learning": "ಲರ್ನಿಂಗ್",
        }
        for word, expected_text in expected.items():
            with self.subTest(word=word):
                result = phonemes_to_kannada(pronounce(word).phonemes)
                self.assertEqual(result.text, expected_text)
                self.assertTrue(result.is_complete)
                self.assertEqual(result.coverage, 1.0)

    def test_hello_requires_documented_lexicon_exception(self):
        # CMUdict has HH AH0 L OW1: a generic mapping gives ಹಲೋ, not the
        # established ಹೆಲ್ಲೋ.  The lexicon override is what supplies the
        # established spelling; this test documents the limitation honestly.
        result = phonemes_to_kannada(pronounce("hello").phonemes)
        self.assertEqual(result.text, "ಹಲೋ")
        self.assertNotEqual(result.text, "ಹೆಲ್ಲೋ")
        variant = phonemes_to_kannada(
            pronounce("hello").phonemes, P2KOptions(ah_as_e=True)
        )
        self.assertEqual(variant.text, "ಹೆಲೋ")


class TestVariants(unittest.TestCase):
    def test_ae_context_convention(self):
        # Single onset consonant -> ya-phala.
        self.assertEqual(convert(["K", "AE1", "T"]), "ಕ್ಯಾಟ್")
        self.assertEqual(convert(["HH", "AE1", "P", "IY0"]), "ಹ್ಯಾಪಿ")
        # Multi-consonant onset -> plain long aa.
        self.assertEqual(convert(["S", "T", "AE1", "N", "D"]), "ಸ್ಟಾಂಡ್")
        self.assertEqual(convert(["K", "L", "AE1", "S"]), "ಕ್ಲಾಸ್")
        # Word-initial AE -> independent letter.
        self.assertEqual(convert(["AE1", "P", "AH0", "L"]), "ಆಪಲ್")
        # Explicit overrides are still available.
        self.assertEqual(convert(["K", "AE1", "T"], ae_mode="plain"), "ಕಾಟ್")
        self.assertEqual(convert(["S", "T", "AE1", "N", "D"], ae_mode="ya"), "ಸ್ಟ್ಯಾಂಡ್")
        self.assertEqual(convert(["K", "AE1", "T"], ae_as_ya=True), "ಕ್ಯಾಟ್")

    def test_ao_variant(self):
        self.assertEqual(convert(["K", "AO1", "L"]), "ಕಾಲ್")
        self.assertEqual(convert(["K", "AO1", "L"], ao_as_o=True), "ಕೊಲ್")
        # /ɔːr/ is ೋರ್; /ɔː/ elsewhere stays ಾ.
        self.assertEqual(convert(["D", "AO1", "R"]), "ಡೋರ್")
        self.assertEqual(convert(["F", "L", "AO1", "R"]), "ಫ್ಲೋರ್")
        self.assertEqual(convert(["TH", "AO1", "T"]), "ಥಾಟ್")

    def test_ah_variant(self):
        self.assertEqual(convert(["HH", "AH0", "L", "OW1"]), "ಹಲೋ")
        self.assertEqual(
            convert(["HH", "AH0", "L", "OW1"], ah_as_e=True),
            "ಹೆಲೋ",
        )

    def test_sh_variant(self):
        self.assertEqual(convert(["M", "AH0", "SH", "IY1", "N"]), "ಮಷೀನ್")
        self.assertEqual(
            convert(["M", "AH0", "SH", "IY1", "N"], sh_as_sha=True),
            "ಮಶೀನ್",
        )

    def test_z_variant_for_trans_cluster(self):
        phonemes = ["T", "R", "AE2", "N", "Z", "L", "IH0", "T", "EY1", "SH", "AH0", "N"]
        self.assertEqual(convert(phonemes), "ಟ್ರಾನ್ಜ್ಲಿಟೇಷನ್")
        self.assertEqual(convert(phonemes, z_as_s=True), "ಟ್ರಾನ್ಸ್ಲಿಟೇಷನ್")

    def test_variants_are_only_offered_when_relevant(self):
        names = [name for name, _ in variants_for_phonemes(["K", "AE1", "T"])]
        self.assertEqual(names[0], "primary")
        self.assertIn("ae_ya", names)
        self.assertIn("ae_plain", names)
        self.assertNotIn("z_as_s", names)
        self.assertNotIn("oy_as_aay", names)

    def test_variants_include_nasal_and_stress_options_when_relevant(self):
        names = [
            name
            for name, _ in variants_for_phonemes(
                ["K", "AH0", "M", "P", "Y", "UW0", "T", "ER0"]
            )
        ]
        self.assertIn("no_nasal_assimilation", names)
        self.assertIn("tense_vowel_long", names)


class TestDiagnosticsAndUnicode(unittest.TestCase):
    def test_unknown_phoneme_is_reported_not_invented(self):
        result = phonemes_to_kannada(["K", "AH", "XX"])
        self.assertEqual(result.text, "ಕ")
        self.assertEqual(result.mapped, 2)
        self.assertEqual(result.total, 3)
        self.assertEqual(result.unmapped, ("XX",))
        self.assertLess(result.coverage, 1.0)
        self.assertFalse(result.is_complete)

    def test_empty_input(self):
        result = phonemes_to_kannada([])
        self.assertEqual(result.text, "")
        self.assertEqual(result.coverage, 0.0)
        self.assertFalse(result.is_complete)

    def test_output_is_nfc(self):
        text = convert(["S", "T", "R", "EY1", "N", "JH"])
        self.assertEqual(text, unicodedata.normalize("NFC", text))

    def test_output_uses_kannada_unicode_block(self):
        for word in ["know", "machine", "world", "phone", "school", "psychology", "computer", "learning"]:
            text = phonemes_to_kannada(pronounce(word).phonemes).text
            with self.subTest(word=word):
                self.assertTrue(
                    all("\u0c80" <= char <= "\u0cff" for char in text),
                    text,
                )


if __name__ == "__main__":
    unittest.main()
