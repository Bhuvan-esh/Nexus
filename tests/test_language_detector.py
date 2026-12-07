import unittest
from app.pipeline.preprocessor.language_detector import LanguageDetector
from app.core.constants import LanguageCode

class TestLanguageDetector(unittest.TestCase):
    def test_detect_kannada_script(self):
        lang, conf = LanguageDetector.detect("ಕನ್ನಡ ನಾಡಿನ ಜನತೆಗೆ ನಮಸ್ಕಾರಗಳು")
        self.assertEqual(lang, LanguageCode.KANNADA)
        self.assertGreaterEqual(conf, 0.80)

    def test_detect_romanized_kannada(self):
        lang, conf = LanguageDetector.detect("namaskara hegiddeera oota aayitha")
        self.assertEqual(lang, LanguageCode.ROMANIZED_KANNADA)
        self.assertGreaterEqual(conf, 0.60)

    def test_detect_english(self):
        lang, conf = LanguageDetector.detect("hello this is an automated system architecture test")
        self.assertEqual(lang, LanguageCode.ENGLISH)
        self.assertGreaterEqual(conf, 0.60)

    def test_detect_code_mixed(self):
        lang, conf = LanguageDetector.detect("Today is a good day ಎಂದು ಹೇಳಬಹುದು")
        self.assertEqual(lang, LanguageCode.CODE_MIXED)

if __name__ == "__main__":
    unittest.main()
