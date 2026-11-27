import unittest
from app.pipeline.structural_intelligence.rule_based.sandhi_engine import SandhiEngine

class TestSandhiEngine(unittest.TestCase):
    def test_aagama_sandhi_ya_karagama(self):
        # ಮನೆ + ಅನ್ನು = ಮನೆಯನ್ನು (after ಎ)
        res = SandhiEngine.synthesize_compound("ಮನೆ", "ಅನ್ನು")
        self.assertEqual(res["result"], "ಮನೆಯನ್ನು")
        self.assertEqual(res["sandhi"], "aagama")

    def test_aagama_sandhi_va_karagama(self):
        # ಮರ + ಅನ್ನು = ಮರವನ್ನು (after ಅ)
        res = SandhiEngine.synthesize_compound("ಮರ", "ಅನ್ನು")
        self.assertEqual(res["result"], "ಮರವನ್ನು")
        self.assertEqual(res["sandhi"], "aagama")

    def test_aadesha_sandhi(self):
        # ಮಳೆ + ಕಾಲ = ಮಳೆಗಾಲ (ಕ -> ಗ)
        res = SandhiEngine.synthesize_compound("ಮಳೆ", "ಕಾಲ")
        self.assertEqual(res["result"], "ಮಳೆಗಾಲ")
        self.assertEqual(res["sandhi"], "aadesha")

    def test_lopa_sandhi(self):
        # ಮಾತ(ಉ) + ಇಲ್ಲ = ಮಾತಿಲ್ಲ
        res = SandhiEngine.synthesize_compound("ಮಾತು", "ಇಲ್ಲ", rule="lopa")
        self.assertEqual(res["result"], "ಮಾತಿಲ್ಲ")
        self.assertEqual(res["sandhi"], "lopa")

if __name__ == "__main__":
    unittest.main()
