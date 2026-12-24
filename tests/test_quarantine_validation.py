import unittest
from app.adaptive_learning.validation_worker import QuarantineValidator
from app.core.constants import KANNADA_VIRAMA

class TestQuarantineValidation(unittest.TestCase):
    def setUp(self):
        self.validator = QuarantineValidator(consensus_threshold=2)

    def test_gate_a_rejects_illegal_orthography(self):
        # Double virama is illegal orthography
        bad_kannada = f"ಕ{KANNADA_VIRAMA}{KANNADA_VIRAMA}ನ್ನಡ"
        ok, reason = self.validator.validate_phonetic_sanity("kannada", bad_kannada)
        self.assertFalse(ok)
        self.assertIn("Illegal orthography", reason)

    def test_gate_a_rejects_phonetic_disconnect(self):
        # Correction is valid Kannada, but bears zero phonetic relation to input 'bengaluru'
        ok, reason = self.validator.validate_phonetic_sanity("bengaluru", "ಪುಟ್ಬಾಲ್")
        self.assertFalse(ok)
        self.assertIn("Phonetic disconnect", reason)

    def test_gate_b_consensus_threshold(self):
        event1 = {
            "input_text": "chitradurga",
            "corrected_text": "ಚಿತ್ರದುರ್ಗ",
            "session_id": "user_alpha"
        }
        res1 = self.validator.process_quarantine_event(event1)
        self.assertEqual(res1["status"], "pending_consensus")
        self.assertEqual(res1["current_count"], 1)

        # Same correction from a second distinct user session
        event2 = {
            "input_text": "chitradurga",
            "corrected_text": "ಚಿತ್ರದುರ್ಗ",
            "session_id": "user_beta",
            "category_hint": "geography/districts"
        }
        res2 = self.validator.process_quarantine_event(event2)
        self.assertEqual(res2["status"], "approved")
        self.assertEqual(res2["canonical_kannada"], "ಚಿತ್ರದುರ್ಗ")
        self.assertEqual(res2["toc_slot"], "geography/districts")

    def test_gate_c_toc_slot_resolution(self):
        slot_place = self.validator.resolve_toc_slot("ramanagara", "ರಾಮನಗರ")
        self.assertIn("geography", slot_place)

        slot_festival = self.validator.resolve_toc_slot("karaga_utsava", "ಕರಗ ಉತ್ಸವ")
        self.assertIn("culture", slot_festival)

if __name__ == "__main__":
    unittest.main()
