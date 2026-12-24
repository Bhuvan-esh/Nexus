import unittest
from app.pipeline.preprocessor.transliteration_base import BaseTransliterationEngine

class TestBaseTransliteration(unittest.TestCase):
    def test_transliterate_independent_vowels(self):
        self.assertEqual(BaseTransliterationEngine.transliterate_word("a"), "ಅ")
        self.assertEqual(BaseTransliterationEngine.transliterate_word("aa"), "ಆ")
        self.assertEqual(BaseTransliterationEngine.transliterate_word("i"), "ಇ")
        self.assertEqual(BaseTransliterationEngine.transliterate_word("ee"), "ಈ")

    def test_transliterate_simple_words(self):
        res = BaseTransliterationEngine.transliterate_word("kannada")
        self.assertTrue("ಕ" in res and "ಡ" in res)

    def test_transliterate_full_sentence(self):
        sentence = "namaskara karnataka"
        res = BaseTransliterationEngine.transliterate(sentence)
        self.assertTrue(len(res) > 0)
        self.assertTrue(" " in res)

if __name__ == "__main__":
    unittest.main()
