"""Tests for the candidate-generation improvements.

* spelling-informed English reading (reduced vowels restored to the written
  vowel, written ``s`` read as ಸ, word-final ``-a`` lengthened);
* Kannada vowel-final option for romanized Indian words (Sagar -> ಸಾಗರ);
* bounded candidate lists (no candidate explosion).
"""

import unittest

from app.pipeline.structural_intelligence.phonetic.indic_romanization import romanized_candidates
from app.pipeline.structural_intelligence.phonetic.phonetic_engine import PhoneticConfig, PhoneticEngine, phonetic_engine
from app.pipeline.structural_intelligence.phonetic.spelling_reading import spelling_readings


class SpellingReadingTests(unittest.TestCase):
    def readings(self, word, phonemes):
        return dict(spelling_readings(word, tuple(phonemes.split())))

    def test_reduced_vowels_follow_the_written_vowel(self):
        r = self.readings("medicine", "M EH1 D AH0 S AH0 N")
        self.assertEqual(r["spelling"], ("M", "EH1", "D", "IH1", "S", "IH1", "N"))

    def test_ar_ending_is_long(self):
        r = self.readings("bipolar", "B AY0 P OW1 L ER0")
        self.assertEqual(r["spelling"][-2:], ("AA1", "R"))

    def test_written_s_is_read_as_s(self):
        r = self.readings("genesis", "JH EH1 N AH0 S AH0 S")
        self.assertNotIn("Z", r["spelling"])
        r = self.readings("metaphase", "M EH1 T AH0 F EY2 Z")
        self.assertEqual(r["spelling"][-1], "S")

    def test_written_z_keeps_z(self):
        r = self.readings("zebra", "Z IY1 B R AH0")
        self.assertEqual(r["spelling"][0], "Z")

    def test_final_a_only_reading(self):
        r = self.readings("katrina", "K AH0 T R IY1 N AH0")
        self.assertEqual(r["spelling_final"], ("K", "AH0", "T", "R", "IY1", "N", "AA1"))

    def test_final_syllable_us_um_stays_schwa(self):
        r = self.readings("thalamus", "TH AE1 L AH0 M AH0 S")
        self.assertEqual(r["spelling"][-2:], ("AH0", "S"))

    def test_hiatus_split_allows_alignment(self):
        r = self.readings("armenia", "AA0 R M IY1 N IY0 AH0")
        self.assertEqual(r["spelling"][-1], "AA1")

    def test_unalignable_or_non_alphabetic_words_give_no_reading(self):
        self.assertEqual(spelling_readings("hello-world", ("HH", "AH0")), ())
        self.assertEqual(spelling_readings("strength", ("S", "T", "R", "EH1", "NG", "K", "TH", "AH0", "AH0")), ())
        self.assertEqual(spelling_readings("cat", ()), ())

    def test_readings_never_duplicate_the_input(self):
        phonemes = ("K", "AE1", "T")
        self.assertTrue(all(p != phonemes for _, p in spelling_readings("cat", phonemes)))


class PhoneticEngineIntegrationTests(unittest.TestCase):
    def texts(self, word, engine=phonetic_engine):
        return [c.text for c in engine.analyze(word).candidates]

    def test_spelling_candidates_are_offered_with_provenance(self):
        analysis = phonetic_engine.analyze("medicine")
        spelled = [c for c in analysis.candidates if any(s.startswith("english_spelling") for s in c.sources)]
        self.assertIn("ಮೆಡಿಸಿನ್", [c.text for c in spelled])
        # The standard G2P reading still ranks first for a known English word.
        self.assertEqual(analysis.candidates[0].text, "ಮೆಡಸನ್")

    def test_spelling_reading_can_be_disabled(self):
        engine = PhoneticEngine(PhoneticConfig(spelling_enabled=False))
        self.assertNotIn("ಮೆಡಿಸಿನ್", [c.text for c in engine.analyze("medicine").candidates
                                    if any(s.startswith("english_spelling") for s in c.sources)])

    def test_candidate_lists_stay_bounded(self):
        for word in ("Channarayapattana", "photometer", "Basavaraj", "supercalifragilistic", "DNA"):
            analysis = phonetic_engine.analyze(word)
            self.assertLessEqual(len(analysis.candidates), phonetic_engine.config.max_candidates)
            self.assertEqual(len({c.text for c in analysis.candidates}), len(analysis.candidates))

    def test_scores_bounded_and_sorted(self):
        scores = [c.score for c in phonetic_engine.analyze("Katrina").candidates]
        self.assertEqual(scores, sorted(scores, reverse=True))
        self.assertTrue(all(0.0 < s <= 1.0 for s in scores))


class RomanizationFinalVowelTests(unittest.TestCase):
    def test_inherent_final_vowel_is_an_option_not_the_default(self):
        results = dict(romanized_candidates("sagar", 8))
        self.assertEqual(next(iter(results)), "ಸಗರ್")  # virama ending stays the default
        self.assertIn("ಸಗರ", results)

    def test_u_ending_after_r(self):
        self.assertIn("ಕಿತ್ತುರು", dict(romanized_candidates("kittur", 8)))

    def test_vowel_final_words_are_unaffected(self):
        self.assertEqual(next(iter(dict(romanized_candidates("priya", 8)))), "ಪ್ರಿಯ")
        self.assertTrue(all(not t.endswith("ು") or t.endswith("ರು") for t, _ in romanized_candidates("bengaluru", 8)))


if __name__ == "__main__":
    unittest.main()
