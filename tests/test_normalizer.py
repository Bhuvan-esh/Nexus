import unittest
from app.pipeline.preprocessor.normalizer import KannadaNormalizer
from app.core.constants import ZWJ, ZWNJ

class TestKannadaNormalizer(unittest.TestCase):
    def test_nfc_normalization(self):
        raw = "ಕ" + "\u0CBE"
        normalized = KannadaNormalizer.normalize(raw)
        self.assertEqual(normalized, "ಕಾ")

    def test_homoglyphs_and_spaces(self):
        raw = "‘ನಮಸ್ಕಾರ’\u00A0—\u2003ಜಗತ್ತು"
        normalized = KannadaNormalizer.normalize(raw)
        self.assertEqual(normalized, "'ನಮಸ್ಕಾರ' - ಜಗತ್ತು")

    def test_orphan_zwj_removal(self):
        raw = f"ಕ{ZWJ}ನ್ನಡ"
        normalized = KannadaNormalizer.normalize(raw)
        self.assertEqual(normalized, "ಕನ್ನಡ")

    def test_valid_zwj_preservation(self):
        raw = f"ಕ್{ZWJ}ಕ"
        normalized = KannadaNormalizer.normalize(raw)
        self.assertEqual(normalized, f"ಕ್{ZWJ}ಕ")

    def test_whitespace_collapsing(self):
        raw = "  ಕನ್ನಡ     ನಾಡು   \n\n\n  ನುಡಿ   "
        normalized = KannadaNormalizer.normalize(raw)
        self.assertEqual(normalized, "ಕನ್ನಡ ನಾಡು\nನುಡಿ")

if __name__ == "__main__":
    unittest.main()
