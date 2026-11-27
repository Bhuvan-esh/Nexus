import unittest
from app.pipeline.extraction.tokenizer import AksharaTokenizer

class TestAksharaTokenizer(unittest.TestCase):
    def test_tokenize_aksharas_simple(self):
        aksharas = AksharaTokenizer.tokenize_aksharas("ನಮಸ್ಕಾರ")
        self.assertEqual(aksharas, ["ನ", "ಮ", "ಸ್ಕಾ", "ರ"])

    def test_tokenize_aksharas_conjunct(self):
        aksharas = AksharaTokenizer.tokenize_aksharas("ಕರ್ನಾಟಕ")
        self.assertEqual(aksharas, ["ಕ", "ರ್ನಾ", "ಟ", "ಕ"])

    def test_tokenize_text_entities(self):
        text = "Contact info@karnataka.gov.in or visit https://karnataka.gov.in for 2026 updates"
        tokens = AksharaTokenizer.tokenize_text(text)
        types = [t["type"] for t in tokens if t["type"] != "whitespace"]
        self.assertIn("email", types)
        self.assertIn("url", types)
        self.assertIn("number", types)

if __name__ == "__main__":
    unittest.main()
