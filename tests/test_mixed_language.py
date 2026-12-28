"""Regression tests for token-level mixed-language routing.

The production defect: ``LanguageDetector.detect`` classifies a Kannada
sentence that contains English names as Kannada (>= 80% Kannada letters) and
``PipelineOrchestrator.process`` returned such input unchanged, so the English
words were never transliterated (380/395 dev sentences).

These tests check structural guarantees rather than exact spellings (which
the candidate generator may legitimately improve):

* Kannada-script words are never changed;
* every Latin-script word becomes Kannada script;
* numbers, URLs, e-mails and punctuation are preserved;
* token order is preserved, nothing is deleted or duplicated.
"""

import re
import unittest

from app.core.constants import LanguageCode
from app.pipeline.extraction.tokenizer import AksharaTokenizer
from app.pipeline.orchestrator import orchestrator
from app.pipeline.preprocessor.language_detector import LanguageDetector
from app.pipeline.preprocessor.normalizer import KannadaNormalizer

KANNADA = re.compile(r"[ಀ-೿]")
LATIN_WORD = re.compile(r"[A-Za-z]")


def _segments(text):
    """Non-whitespace token values of a text, in order."""
    return [t["value"] for t in AksharaTokenizer.tokenize_text(text) if t["type"] != "whitespace"]


class MixedLanguageRoutingTests(unittest.TestCase):
    def assert_structure(self, text, expect_transliterated):
        response = orchestrator.process(text)
        tokens = AksharaTokenizer.tokenize_text(text)  # v1.0: the ORIGINAL text is tokenized and preserved
        output = response.primary_output
        # The output keeps exactly one piece per input token, in order.
        words = {w.index: w for w in response.words}
        rebuilt = []
        for index, token in enumerate(tokens):
            if index in words:
                self.assertEqual(token.get("script"), "latn", f"non-Latin token transliterated: {token}")
                self.assertRegex(words[index].kannada, KANNADA, f"{token['value']!r} not converted")
                self.assertNotRegex(words[index].kannada, LATIN_WORD)
                rebuilt.append(words[index].kannada)
            else:
                self.assertFalse(token.get("script") == "latn" and token.get("transliterable"),
                                 f"Latin word silently skipped: {token['value']!r}")
                rebuilt.append(token["value"])
        self.assertEqual(output.replace("‌", ""), "".join(rebuilt).replace("‌", ""))
        # Kannada words and protected spans survive verbatim and in order.
        kept = [t["value"] for t in tokens if t["type"] != "whitespace" and t.get("script") != "latn"]
        out_kept = [v for v in _segments(output.replace("‌", "")) if not KANNADA.search(v) or v in kept]
        self.assertEqual([v for v in out_kept if v in kept], kept)
        self.assertEqual(len(response.words), sum(1 for t in tokens if t.get("script") == "latn" and t.get("transliterable")))
        self.assertEqual(bool(response.words), expect_transliterated)
        return response

    def test_pure_kannada_is_unchanged(self):
        text = "ಕನ್ನಡ ನಾಡಿನ ಜನತೆಗೆ ನಮಸ್ಕಾರಗಳು"
        response = self.assert_structure(text, expect_transliterated=False)
        self.assertEqual(response.primary_output, text)
        self.assertEqual(response.detected_language, LanguageCode.KANNADA)
        self.assertIn("input-already-kannada: preserved unchanged", response.warnings)

    def test_pure_english_is_transliterated(self):
        response = self.assert_structure("Priya opened her laptop", expect_transliterated=True)
        self.assertEqual(response.detected_language, LanguageCode.ENGLISH)
        self.assertNotRegex(response.primary_output, LATIN_WORD)

    def test_kannada_sentence_with_one_english_name(self):
        response = self.assert_structure("ನಿನ್ನೆ Rahul ಬೆಂಗಳೂರಿಗೆ ಬಂದ.", expect_transliterated=True)
        self.assertEqual(response.detected_language, LanguageCode.CODE_MIXED)
        self.assertTrue(response.primary_output.startswith("ನಿನ್ನೆ "))
        self.assertTrue(response.primary_output.endswith(" ಬೆಂಗಳೂರಿಗೆ ಬಂದ."))
        self.assertEqual(len(response.words), 1)

    def test_kannada_sentence_with_multiple_english_words(self):
        response = self.assert_structure("ನಾನು Google ಮತ್ತು Microsoft ನಲ್ಲಿ ಕೆಲಸ ಮಾಡಿದೆ", expect_transliterated=True)
        self.assertEqual([w.source for w in response.words], ["Google", "Microsoft"])

    def test_code_switching_both_directions(self):
        response = self.assert_structure("Today is a good day ಎಂದು ಹೇಳಬಹುದು", expect_transliterated=True)
        self.assertEqual(response.detected_language, LanguageCode.CODE_MIXED)
        self.assertTrue(response.primary_output.endswith("ಎಂದು ಹೇಳಬಹುದು"))

    def test_english_word_inside_kannada_punctuation(self):
        response = self.assert_structure("ಅವರು (Einstein) ಹೇಳಿದರು: \"Relativity\" ಮುಖ್ಯ!", expect_transliterated=True)
        out = response.primary_output
        for mark in ("(", ")", ":", '"', "!"):
            self.assertEqual(out.count(mark), "ಅವರು (Einstein) ಹೇಳಿದರು: \"Relativity\" ಮುಖ್ಯ!".count(mark))

    def test_numbers_and_symbols_are_preserved(self):
        text = "2024ರಲ್ಲಿ Infosys ಷೇರು 12.5% ಏರಿತು, ₹1,500 ಲಾಭ #market"
        response = self.assert_structure(text, expect_transliterated=True)
        for kept in ("2024", "ರಲ್ಲಿ", "12.5", "%", "₹", "1,500", "#"):
            self.assertIn(kept, response.primary_output)

    def test_urls_and_emails_inside_kannada_are_protected(self):
        response = self.assert_structure("ವಿವರಗಳಿಗೆ https://example.com ನೋಡಿ ಅಥವಾ info@example.com ಗೆ ಬರೆಯಿರಿ", expect_transliterated=False)
        self.assertIn("https://example.com", response.primary_output)
        self.assertIn("info@example.com", response.primary_output)

    def test_empty_and_whitespace_input(self):
        for text in ("", "   ", "\n\n"):
            response = orchestrator.process(text)
            self.assertEqual(response.primary_output, "")
            self.assertIn("empty-input", response.warnings)

    def test_repeated_spaces_and_newlines_are_preserved_exactly(self):
        text = "  ನಮಸ್ಕಾರ   Ravi \n\n ಹೇಗಿದ್ದೀರಿ  "
        response = self.assert_structure(text, expect_transliterated=True)
        word = response.words[0].kannada
        self.assertEqual(response.primary_output, text.replace("Ravi", word))

    def test_proper_nouns_surnames_and_abbreviations(self):
        response = self.assert_structure("ಡಾ. Sudha Murty ಅವರು ISRO ಮತ್ತು NASA ಬಗ್ಗೆ ಮಾತನಾಡಿದರು", expect_transliterated=True)
        self.assertEqual([w.source for w in response.words], ["Sudha", "Murty", "ISRO", "NASA"])

    def test_english_name_with_attached_kannada_suffix_gets_zwnj(self):
        response = orchestrator.process("Rahulನ ಮನೆ")
        word = response.words[0].kannada
        self.assertTrue(response.primary_output.startswith(word))
        if word.endswith("್"):  # ends in virama -> ZWNJ prevents a conjunct with the suffix
            self.assertTrue(response.primary_output.startswith(word + "‌ನ"))
        self.assertTrue(response.primary_output.endswith(" ಮನೆ"))

    def test_repeated_words_are_each_transliterated(self):
        response = self.assert_structure("Hello ಗೆಳೆಯ, hello hello!", expect_transliterated=True)
        self.assertEqual(len(response.words), 3)

    def test_kannada_language_hint_no_longer_blocks_english_words(self):
        response = orchestrator.process("ನಿನ್ನೆ Rahul ಬಂದ", source_language="kn")
        self.assertEqual(len(response.words), 1)
        self.assertTrue(any(w.startswith("language-hint-kn-with-latin-words") for w in response.warnings))

    def test_invalid_language_hint_is_reported_and_ignored(self):
        response = orchestrator.process("Rahul", source_language="xx")
        self.assertEqual(len(response.words), 1)
        self.assertTrue(any(w.startswith("invalid-language-hint") for w in response.warnings))


class TokenProfileTests(unittest.TestCase):
    def profile(self, text):
        normalized = KannadaNormalizer.normalize(text)
        tokens = AksharaTokenizer.tokenize_text(normalized)
        return LanguageDetector.profile_tokens(tokens, normalized), tokens

    def test_counts_and_labels(self):
        profile, tokens = self.profile("ನಿನ್ನೆ Rahul 3 ಬಾರಿ namaskara ಹೇಳಿದ.")
        self.assertEqual((profile.kannada_words, profile.latin_words), (3, 2))
        self.assertEqual(profile.language, LanguageCode.CODE_MIXED)
        labels = {t["value"]: t.get("lang") for t in tokens if t["type"] == "word"}
        self.assertEqual(labels["namaskara"], "kn-Latn")
        self.assertEqual(labels["Rahul"], "en")
        self.assertEqual(labels["ಬಾರಿ"], "kn")

    def test_only_protected_tokens(self):
        profile, _ = self.profile("123 , 4.5 !")
        self.assertEqual(profile.language, LanguageCode.UNKNOWN)
        self.assertFalse(profile.needs_transliteration)

    def test_text_level_detector_is_unchanged(self):
        # Whole-text detection keeps its documented behaviour; routing no longer depends on it.
        # A long Kannada sentence with one English name is >= 80% Kannada letters: the text-level
        # label is KANNADA (the original defect), yet the token profile routes the name.
        text = "ನಿನ್ನೆ ಸಂಜೆ ನಮ್ಮ ಊರಿನ ದೇವಸ್ಥಾನದಲ್ಲಿ ನಡೆದ ಕಾರ್ಯಕ್ರಮಕ್ಕೆ Rahul ಕುಟುಂಬ ಸಮೇತ ಬಂದಿದ್ದರು"
        self.assertEqual(LanguageDetector.detect(text)[0], LanguageCode.KANNADA)
        profile, _ = self.profile(text)
        self.assertEqual(profile.language, LanguageCode.CODE_MIXED)
        response = orchestrator.process(text)
        self.assertEqual([w.source for w in response.words], ["Rahul"])
        self.assertNotIn("Rahul", response.primary_output)




class WarmUpTests(unittest.TestCase):
    def test_warm_up_reports_timings_and_leaves_pipeline_working(self):
        timings = orchestrator.warm_up()
        self.assertEqual(set(timings), {"prism_load", "stair_frequencies", "first_inference"})
        self.assertTrue(all(v >= 0 for v in timings.values()))
        self.assertEqual(len(orchestrator.process("ನಿನ್ನೆ Rahul ಬಂದ").words), 1)


if __name__ == "__main__":
    unittest.main()
