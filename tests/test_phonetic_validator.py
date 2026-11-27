import unittest
from app.pipeline.structural_intelligence.rule_based.validator import PhoneticValidator
from app.core.constants import KANNADA_VIRAMA

class TestPhoneticValidator(unittest.TestCase):
    def test_valid_orthography(self):
        is_valid, violations = PhoneticValidator.validate_orthography("ನಮಸ್ಕಾರ")
        self.assertTrue(is_valid)
        self.assertEqual(len(violations), 0)

    def test_invalid_double_virama(self):
        invalid_word = f"ಕ{KANNADA_VIRAMA}{KANNADA_VIRAMA}ನ"
        is_valid, violations = PhoneticValidator.validate_orthography(invalid_word)
        self.assertFalse(is_valid)
        self.assertTrue(any("illegal_sequence" in v for v in violations))

    def test_generate_phonetic_variants(self):
        # Testing variants on 'ಕನ್ನಡ' or 'ನಮಸ್ಕಾರ'
        variants = PhoneticValidator.generate_phonetic_variants("ಕನ್ನಡ")
        # Should generate aspirated variant with 'ಖ'
        self.assertTrue(any("ಖ" in v for v in variants))

    def test_score_candidate(self):
        score_good = PhoneticValidator.score_candidate("kannada", "ಕನ್ನಡ")
        self.assertGreaterEqual(score_good, 0.80)

        # Illegal string should get minimal score
        score_bad = PhoneticValidator.score_candidate("kannada", f"ಕ{KANNADA_VIRAMA}{KANNADA_VIRAMA}")
        self.assertLessEqual(score_bad, 0.20)

if __name__ == "__main__":
    unittest.main()
