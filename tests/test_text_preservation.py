"""Mixed-language edge cases and exact text preservation (production readiness v1.0).

Contract: the output equals the input with ONLY the Latin-script word spans
replaced by their Kannada transliterations (plus a ZWNJ where a transliteration
touches a Kannada word across a virama). Every other code point -- whitespace
runs, newlines, tabs, NBSP, punctuation, numbers, URLs, e-mails, Kannada text in
any normalization form, joiners, emoji -- is preserved byte for byte.
"""

import re
import unittest

from app.pipeline.extraction.tokenizer import AksharaTokenizer
from app.pipeline.orchestrator import orchestrator

KANNADA = re.compile(r"[ಀ-೿]")
LATIN = re.compile(r"[A-Za-z]")
ZWNJ, VIRAMA = "‌", "್"

CASES = {
    "kannada_with_english_name": "ನಿನ್ನೆ Rahul ಬೆಂಗಳೂರಿಗೆ ಬಂದ.",
    "english_with_kannada_suffixes": "Googleನಲ್ಲಿ Rahulನ Facebookಗೆ",
    "multiple_english_words": "ನಾನು laptop, mobile ಮತ್ತು tablet ಖರೀದಿಸಿದೆ",
    "technical_terminology": "photosynthesis ಮತ್ತು chlorophyll ಬಗ್ಗೆ ಓದಿ",
    "acronyms": "ISRO, NASA ಮತ್ತು DNA ಪರೀಕ್ಷೆ",
    "urls_and_emails": "ನೋಡಿ https://example.com/path?q=1 ಅಥವಾ mail me@example.org ಇಂದು",
    "numbers": "2024ರಲ್ಲಿ 3.5 kg sugar ಮತ್ತು 1,200 rupees",
    "kannada_punctuation": "ಅವನು ಹೇಳಿದ। Hello॥ ಮುಗಿಯಿತು",
    "english_punctuation": "ಅವರು (Einstein) ಹೇಳಿದರು: \"Relativity!\" — ಸರಿ?",
    "repeated_spaces": "ನಮಸ್ಕಾರ     Ravi   ಹೇಗಿದ್ದೀರಿ",
    "newlines_tabs_crlf": "ಮೊದಲ\tಸಾಲು Rahul\r\nಎರಡನೇ\n\n\nಸಾಲು Priya\n",
    "leading_trailing_whitespace": "   ನಿನ್ನೆ Rahul ಬಂದ   ",
    "nbsp_and_unicode_spaces": "ನಿನ್ನೆ Rahul ಬಂದ",
    "decomposed_kannada": "ಕೊಡು Google",
    "joiners_inside_kannada": "ಪ್‍ರ Hello ಕ‌ನ್ನ",
    "emoji_and_symbols": "ಹಾಯ್ 😀 Hello ₹500 @user #tag",
    "romanized_kannada": "namaskara neevu hegiddira",
    "kannada_english_kannada": "ನಾನು Python ಕಲಿತೆ ಮತ್ತು Java ಮರೆತೆ ಆದರೆ C ಇಷ್ಟ",
    "curly_apostrophe_word": "Rahul’s ಮನೆ",
}


def expected_output(text, response):
    """Input with each transliterated Latin token replaced (ZWNJ ignored for comparison)."""
    tokens = AksharaTokenizer.tokenize_text(text)
    words = {w.index: w.kannada for w in response.words}
    return "".join(words.get(i, t["value"]) for i, t in enumerate(tokens))


class PreservationTests(unittest.TestCase):
    def check(self, name, text):
        response = orchestrator.process(text)
        out = response.primary_output
        self.assertEqual(out.replace(ZWNJ, ""), expected_output(text, response).replace(ZWNJ, ""), name)
        # Nothing outside the replaced words changed: strip transliterations from both sides.
        tokens = AksharaTokenizer.tokenize_text(text)
        latin = [t["value"] for t in tokens if t.get("script") == "latn" and t.get("transliterable")]
        self.assertEqual([w.source for w in response.words], latin, name)
        for word in response.words:
            self.assertRegex(word.kannada, KANNADA, f"{name}: {word.source}")
            self.assertNotRegex(word.kannada, LATIN, f"{name}: {word.source}")
        # ZWNJ only ever appears where a transliteration meets a Kannada word across a virama.
        source_zwnj = text.count(ZWNJ)
        for match in re.finditer(ZWNJ, out):
            if source_zwnj:
                break
            i = match.start()
            self.assertTrue(out[i - 1:i] == VIRAMA, f"{name}: stray ZWNJ at {i} in {out!r}")
        return response

    def test_all_cases(self):
        for name, text in CASES.items():
            with self.subTest(case=name):
                self.check(name, text)

    def test_whitespace_is_byte_identical(self):
        for name in ("repeated_spaces", "newlines_tabs_crlf", "leading_trailing_whitespace", "nbsp_and_unicode_spaces"):
            text = CASES[name]
            out = orchestrator.process(text).primary_output
            self.assertEqual(re.findall(r"\s+", out), re.findall(r"\s+", text), name)
            self.assertEqual(out.startswith(" "), text.startswith(" "), name)

    def test_pure_kannada_returns_input_exactly(self):
        for text in ("ಕನ್ನಡ   ನಾಡು\n\nನುಡಿ  ", "ಕೊಡು", "ಮನೆ। ಊರು॥"):
            self.assertEqual(orchestrator.process(text).primary_output, text)

    def test_urls_emails_numbers_untouched(self):
        out = orchestrator.process(CASES["urls_and_emails"]).primary_output
        self.assertIn("https://example.com/path?q=1", out)
        self.assertIn("me@example.org", out)
        out = orchestrator.process(CASES["numbers"]).primary_output
        for kept in ("2024ರಲ್ಲಿ", "3.5", "1,200"):
            self.assertIn(kept, out)

    def test_decomposed_kannada_is_not_renormalized(self):
        out = orchestrator.process(CASES["decomposed_kannada"]).primary_output
        self.assertTrue(out.startswith("ಕೊಡು "))

    def test_suffix_zwnj_and_reverse_zwnj(self):
        out = orchestrator.process("Rahulನ ಮನೆ").primary_output
        word = orchestrator.process("Rahul").words[0].kannada
        if word.endswith(VIRAMA):
            self.assertTrue(out.startswith(word + ZWNJ + "ನ"))
        out = orchestrator.process("ಸ್Rahul").primary_output
        self.assertTrue(out.startswith("ಸ್" + ZWNJ), out)  # virama-final Kannada must not fuse with the word

    def test_curly_apostrophe_word_is_transliterated_and_kept_in_source(self):
        response = orchestrator.process(CASES["curly_apostrophe_word"])
        self.assertEqual(response.words[0].source, "Rahul’s")
        self.assertRegex(response.words[0].kannada, KANNADA)

    def test_kannada_english_kannada_order(self):
        response = orchestrator.process(CASES["kannada_english_kannada"])
        self.assertEqual([w.source for w in response.words], ["Python", "Java", "C"])
        out = response.primary_output
        positions = [out.find(p) for p in ("ನಾನು", "ಕಲಿತೆ", "ಮತ್ತು", "ಮರೆತೆ", "ಆದರೆ", "ಇಷ್ಟ")]
        self.assertEqual(positions, sorted(positions))
        self.assertNotIn(-1, positions)

    def test_romanized_kannada_is_transliterated(self):
        response = orchestrator.process(CASES["romanized_kannada"])
        self.assertEqual(len(response.words), 3)
        self.assertNotRegex(response.primary_output, LATIN)

    def test_normalized_text_field_is_still_reported(self):
        response = orchestrator.process("  ನಮಸ್ಕಾರ   Ravi  ")
        self.assertEqual(response.normalized_text, "ನಮಸ್ಕಾರ Ravi")
        self.assertEqual(response.input_text, "  ನಮಸ್ಕಾರ   Ravi  ")


if __name__ == "__main__":
    unittest.main()
