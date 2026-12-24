"""Unit tests for the three NEXUS engines and their fusion."""

import unicodedata
import unittest

from app.pipeline.postprocessor.fusion import CandidateFusion, FusionWeights
from app.pipeline.structural_intelligence.coordinator import TriBranchCoordinator, TriBranchEvaluation
from app.pipeline.structural_intelligence.phonetic.indic_romanization import romanized_candidates
from app.pipeline.structural_intelligence.phonetic.phonetic_engine import acronym_spelling, phonetic_engine
from app.pipeline.structural_intelligence.retrieval.phonetic_key import skeleton_similarity
from app.pipeline.structural_intelligence.retrieval.stair_retriever import RetrievedEntity, STAIRRetriever
from tests.fakes import FakeScorer, fake_adapter, unavailable_adapter


def texts(analysis):
    return [c.text for c in analysis.candidates]


class PhoneticEngineTests(unittest.TestCase):
    def test_english_word_uses_cmudict_and_keeps_provenance(self):
        analysis = phonetic_engine.analyze("computer")
        self.assertEqual(analysis.pronunciation_source, "cmudict")
        self.assertEqual(analysis.candidates[0].text, "ಕಂಪ್ಯೂಟರ್")
        self.assertIn("english_g2p:cmudict", analysis.candidates[0].sources)

    def test_alternative_pronunciations_are_kept(self):
        candidates = texts(phonetic_engine.analyze("read"))
        self.assertIn("ರೀಡ್", candidates)
        self.assertIn("ರೆಡ್", candidates)

    def test_indian_name_gets_romanization_reading(self):
        analysis = phonetic_engine.analyze("Priya")
        self.assertIn("ಪ್ರಿಯ", texts(analysis))
        self.assertIn("ಪ್ರಿಯಾ", texts(analysis))
        top = analysis.candidates[0]
        self.assertIn("indic_romanization", top.sources)

    def test_vowel_hiatus_uses_glide_not_independent_vowel(self):
        for candidate in texts(phonetic_engine.analyze("Priya")):
            self.assertNotIn("ಅ", candidate[1:], candidate)

    def test_acronym_is_read_letter_by_letter(self):
        self.assertEqual(acronym_spelling("DNA"), "ಡಿಎನ್ಎ")
        self.assertEqual(phonetic_engine.analyze("BJP").candidates[0].text, "ಬಿಜೆಪಿ")
        self.assertIsNone(acronym_spelling("Hello"))

    def test_non_words_produce_no_candidates(self):
        for token in ("", "123", "!!", "ಕನ್ನಡ"):
            self.assertEqual(phonetic_engine.analyze(token).candidates, [])

    def test_candidates_are_nfc_and_scores_bounded(self):
        for word in ("machine", "Bhuvanesh", "kubernetes", "psychology"):
            for candidate in phonetic_engine.analyze(word).candidates:
                self.assertEqual(candidate.text, unicodedata.normalize("NFC", candidate.text))
                self.assertGreater(candidate.score, 0.0)
                self.assertLessEqual(candidate.score, 1.0)


class RomanizationAndKeyTests(unittest.TestCase):
    def test_romanized_names(self):
        self.assertEqual(romanized_candidates("bhuvanesh")[0][0], "ಭುವನೇಶ್")
        self.assertIn("ಕೃಷ್ಣ", [c for c, _ in romanized_candidates("krishna", 16)])
        self.assertEqual(romanized_candidates("x1"), [])

    def test_skeleton_separates_transliteration_from_translation(self):
        self.assertGreaterEqual(skeleton_similarity("computer", "ಕಂಪ್ಯೂಟರ್"), 0.99)
        self.assertLess(skeleton_similarity("computer", "ಗಣಕಯಂತ್ರ"), 0.7)
        self.assertGreaterEqual(skeleton_similarity("general", "ಜನರಲ್"), 0.99)


class StairTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.stair = STAIRRetriever()

    def test_verified_exact_match(self):
        top = self.stair.retrieve("bengaluru")[0]
        self.assertEqual((top.canonical_kannada, top.tier, top.match), ("ಬೆಂಗಳೂರು", "verified", "exact"))

    def test_exonym_policy_keeps_strict_phonetic_primary(self):
        results = self.stair.retrieve("bangalore")
        self.assertEqual(results[0].canonical_kannada, "ಬ್ಯಾಂಗಲೋರ್")
        exonym = [r for r in results if r.canonical_kannada == "ಬೆಂಗಳೂರು"]
        self.assertEqual(exonym[0].tier, "exonym")
        self.assertLess(exonym[0].confidence, results[0].confidence)

    def test_attested_entries_have_counts(self):
        if self.stair.attested_source is None:
            self.skipTest("attested lexicon not built")
        top = self.stair.retrieve("internet")[0]
        self.assertEqual(top.tier, "attested")
        self.assertGreater(top.evidence_count, 0)

    def test_fuzzy_match_is_discounted_and_short_queries_do_not_prefix_match(self):
        fuzzy = self.stair.retrieve("computerr")
        self.assertEqual(fuzzy[0].canonical_kannada, "ಕಂಪ್ಯೂಟರ್")
        self.assertEqual(fuzzy[0].match, "phonetic_key")
        self.assertLess(fuzzy[0].confidence, 0.9)
        self.assertEqual(self.stair.retrieve("a"), [])
        self.assertNotIn("bangalore", [r.matched_alias for r in self.stair.retrieve("ban")])

    def test_joiner_variants_merge(self):
        for result in self.stair.retrieve("DNA"):
            self.assertNotIn("‌", result.canonical_kannada)


class PrismAdapterTests(unittest.TestCase):
    def test_missing_checkpoint_falls_back_without_raising(self):
        adapter = unavailable_adapter()
        self.assertIsNone(adapter.score(["ಕನ್ನಡ"], "", ""))
        status = adapter.status()
        self.assertFalse(status["available"])
        self.assertIn("not found", status["reason"])

    def test_scores_rank_and_preserve_metadata(self):
        adapter = fake_adapter(preferences={"ಪ್ರಿಯಾ": -1.0, "ಪ್ರಿಯ": -2.0})
        results = adapter.score(["ಪ್ರಿಯ", "ಪ್ರಿಯಾ", ""], "ನನ್ನ ಗೆಳತಿ", "ಬಂದಳು",
                                metadata=[{"source": "phonetic"}, {"source": "stair"}, {}])
        self.assertEqual([r.candidate for r in results][:2], ["ಪ್ರಿಯಾ", "ಪ್ರಿಯ"])
        self.assertEqual(results[0].metadata["source"], "stair")
        self.assertFalse(results[-1].valid)

    def test_empty_candidate_list_and_cache(self):
        adapter = fake_adapter()
        self.assertEqual(adapter.score([], "", ""), [])
        adapter.score(["ಕ"], "ಎ", "ಬಿ")
        adapter.score(["ಕ"], "ಎ", "ಬಿ")
        self.assertEqual(len(adapter._scorer.calls), 1)


class FusionTests(unittest.TestCase):
    def _evaluation(self, prism=True):
        return TriBranchEvaluation(
            token="x",
            rule_candidates=[("ಎ", 1.0), ("ಬಿ", 0.9)],
            attention_candidates=[("ಎ", -3.0), ("ಬಿ", -1.0)] if prism else [],
            retrieval_candidates=[RetrievedEntity("ಸಿ", "lexicon/attested_corpus", "x", 0.9, {}, tier="attested")],
            prism_available=prism,
        )

    def test_weights_renormalize_when_prism_unavailable(self):
        fused = CandidateFusion.fuse(self._evaluation(prism=False), FusionWeights(0.5, 0.3, 0.2))
        weights = fused[0]["weights"]
        self.assertEqual(weights["X"], 0.0)
        self.assertAlmostEqual(weights["P"] + weights["L"], 1.0)

    def test_each_engine_can_change_the_winner(self):
        evaluation = self._evaluation()
        self.assertEqual(CandidateFusion.fuse(evaluation, FusionWeights(1, 0, 0))[0]["text"], "ಎ")
        self.assertEqual(CandidateFusion.fuse(evaluation, FusionWeights(0.3, 0, 0.7))[0]["text"], "ಬಿ")
        self.assertEqual(CandidateFusion.fuse(evaluation, FusionWeights(0.2, 0.8, 0))[0]["text"], "ಸಿ")

    def test_provenance_features_confidence_and_determinism(self):
        evaluation = self._evaluation()
        first = CandidateFusion.fuse(evaluation, FusionWeights())
        second = CandidateFusion.fuse(evaluation, FusionWeights())
        self.assertEqual(first, second)
        self.assertAlmostEqual(sum(c["confidence"] for c in first), 1.0, places=3)
        for candidate in first:
            self.assertEqual(set(candidate["features"]), {"P", "L", "F", "X"})
        stair_only = next(c for c in first if c["text"] == "ಸಿ")
        self.assertEqual(stair_only["sources"], ["stair"])
        self.assertIn("stair", stair_only["provenance"])

    def test_ablation_switches(self):
        evaluation = self._evaluation()
        phonetic_only = CandidateFusion.fuse(evaluation, FusionWeights(), use_stair=False, use_prism=False)
        self.assertNotIn("ಸಿ", [c["text"] for c in phonetic_only])
        self.assertTrue(all(c["features"]["X"] == 0 for c in phonetic_only))

    def test_empty_evaluation(self):
        self.assertEqual(CandidateFusion.fuse(TriBranchEvaluation(token="")), [])


class CoordinatorTests(unittest.TestCase):
    def test_prism_scores_union_of_phonetic_and_stair_candidates_in_context(self):
        scorer = FakeScorer(preferences={"ಪ್ರಿಯಾ": -0.5})
        coordinator = TriBranchCoordinator(prism=fake_adapter())
        coordinator.prism._scorer = scorer
        evaluation = coordinator.evaluate_token("Priya", left_context="ನನ್ನ ಗೆಳತಿ", right_context="ಬಂದಳು")
        self.assertTrue(evaluation.prism_available)
        call = scorer.calls[-1]
        self.assertEqual((call["left"], call["right"]), ("ನನ್ನ ಗೆಳತಿ", "ಬಂದಳು"))
        pool = set(call["candidates"])
        self.assertTrue({t for t, _ in evaluation.rule_candidates[:3]} <= pool)
        self.assertTrue({r.canonical_kannada for r in evaluation.retrieval_candidates} <= pool)
        self.assertEqual(evaluation.attention_candidates[0][0], "ಪ್ರಿಯಾ")

    def test_unavailable_prism_is_reported(self):
        coordinator = TriBranchCoordinator(prism=unavailable_adapter())
        evaluation = coordinator.evaluate_token("computer")
        self.assertFalse(evaluation.prism_available)
        self.assertTrue(any(w.startswith("prism-unavailable") for w in evaluation.warnings))
        self.assertEqual(CandidateFusion.fuse(evaluation)[0]["text"], "ಕಂಪ್ಯೂಟರ್")


if __name__ == "__main__":
    unittest.main()


class RegressionTests(unittest.TestCase):
    def test_embedded_urls_and_emails_are_protected_without_trailing_punctuation(self):
        from app.pipeline.extraction.tokenizer import AksharaTokenizer

        text = "Visit https://example.com, then email me at a@b.co!"
        tokens = AksharaTokenizer.tokenize_text(text)
        self.assertEqual("".join(t["value"] for t in tokens), text)
        protected = [(t["value"], t["type"]) for t in tokens if t.get("transliterable") is False and t["type"] in ("url", "email")]
        self.assertEqual(protected, [("https://example.com", "url"), ("a@b.co", "email")])

    def test_acronym_glosses_do_not_answer_lowercase_words(self):
        stair = STAIRRetriever()
        if stair.attested_source is None:
            self.skipTest("attested lexicon not built")
        self.assertNotIn("ಐಟಿ", [r.canonical_kannada for r in stair.retrieve("it")])
        self.assertEqual(stair.retrieve("IT")[0].canonical_kannada, "ಐಟಿ")
