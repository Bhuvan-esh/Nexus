"""Support-aware STAIR evidence (fusion ``stair_support_beta``).

The mechanism is implemented and tested, but production keeps it OFF: on 3,000
leave-one-out train examples and on dev it did not improve silver-label
accuracy (see artifacts/production_readiness/v1.0/STAIR_SCORING_REPORT.md).
These tests pin (1) that production is unchanged, (2) the mechanism's
guarantees, and (3) the Einstein case under the experimental configuration.
"""

import unittest
from dataclasses import replace

from app.pipeline.postprocessor.fusion import CandidateFusion, FusionWeights, _support_discount
from app.pipeline.structural_intelligence.attention.prism_adapter import PrismAdapter, PrismConfig
from app.pipeline.structural_intelligence.coordinator import TriBranchCoordinator, TriBranchEvaluation
from app.pipeline.structural_intelligence.retrieval.stair_retriever import RetrievedEntity

EXPERIMENTAL = dict(stair_support_beta=2.0, stair_support_mode="power")


def entity(text, confidence, tier="attested", count=1):
    return RetrievedEntity(canonical_kannada=text, category_path="lexicon/attested_corpus", matched_alias="x",
                           confidence=confidence, metadata={}, tier=tier, evidence_count=count)


def evaluation(stair, frequencies, phonetic=(("ಫೊನೆಟಿಕ್", 1.0),)):
    return TriBranchEvaluation(token="x", rule_candidates=list(phonetic), retrieval_candidates=stair,
                               lexicon_frequencies=frequencies, prism_available=False)


class ProductionUnchangedTests(unittest.TestCase):
    def test_production_weights_keep_the_feature_off(self):
        weights = FusionWeights.load()
        self.assertEqual(weights.stair_support_beta, 0.0)

    def test_beta_zero_is_identical_to_original_fusion(self):
        coordinator = TriBranchCoordinator(prism=PrismAdapter(PrismConfig(enabled=False)))
        base = FusionWeights.load()
        for word in ("Einstein", "Newton", "computer", "Obama", "Mercedes", "Bengaluru"):
            ev = coordinator.candidates(word)
            off = CandidateFusion.fuse(ev, base)
            explicit = CandidateFusion.fuse(ev, replace(base, stair_support_beta=0.0, stair_support_mode="linear"))
            self.assertEqual([c["text"] for c in off], [c["text"] for c in explicit], word)


class MechanismTests(unittest.TestCase):
    def test_weak_rare_attestation_is_discounted(self):
        w = replace(FusionWeights.load(), **EXPERIMENTAL)
        self.assertLess(_support_discount(0.54, 2, 3, 243, w), 0.54 * 0.5)

    def test_strong_attestation_is_not_discounted(self):
        w = replace(FusionWeights.load(), **EXPERIMENTAL)
        self.assertAlmostEqual(_support_discount(0.9, 20, 3, 243, w), 0.9)

    def test_most_used_spelling_is_not_discounted(self):
        w = replace(FusionWeights.load(), **EXPERIMENTAL)
        self.assertAlmostEqual(_support_discount(0.6, 1, 500, 500, w), 0.6)

    def test_no_frequency_information_means_no_discount(self):
        w = replace(FusionWeights.load(), **EXPERIMENTAL)
        self.assertEqual(_support_discount(0.6, 1, 0, 0, w), 0.6)

    def test_verified_and_exonym_entries_are_never_discounted(self):
        w = replace(FusionWeights.load(), **EXPERIMENTAL)
        for tier in ("verified", "exonym"):
            ev = evaluation([entity("ವೆರಿಫೈಡ್", 0.98, tier=tier)], {"ವೆರಿಫೈಡ್": 1, "ಫೊನೆಟಿಕ್": 10000})
            fused = {c["text"]: c for c in CandidateFusion.fuse(ev, w)}
            self.assertAlmostEqual(fused["ವೆರಿಫೈಡ್"]["features"]["L"], 0.98, places=3)

    def test_unrelated_frequent_word_does_not_discount_when_min_p_is_set(self):
        # A frequent candidate that is phonetically weak (P < min_p) is not a competitor.
        w = replace(FusionWeights.load(), stair_support_beta=4.0, stair_support_min_p=0.9)
        ev = evaluation([entity("ಅಟೆಸ್ಟೆಡ್", 0.56)], {"ಅಟೆಸ್ಟೆಡ್": 3, "ಬೇರೆಪದ": 9000},
                        phonetic=(("ಫೊನೆಟಿಕ್", 1.0), ("ಬೇರೆಪದ", 0.3)))
        fused = {c["text"]: c for c in CandidateFusion.fuse(ev, w)}
        self.assertAlmostEqual(fused["ಅಟೆಸ್ಟೆಡ್"]["features"]["L"], 0.56, places=3)


class EinsteinCaseTests(unittest.TestCase):
    """The known case, with real STAIR data (PRISM off for determinism)."""

    @classmethod
    def setUpClass(cls):
        cls.coordinator = TriBranchCoordinator(prism=PrismAdapter(PrismConfig(enabled=False)))
        cls.base = FusionWeights.load()

    def top(self, word, weights):
        return CandidateFusion.fuse(self.coordinator.candidates(word), weights)[0]["text"]

    def test_production_behaviour_is_the_documented_limitation(self):
        self.assertEqual(self.top("Einstein", self.base), "ಐನ್ಸೆನ್")

    def test_experimental_config_prefers_the_widely_used_spelling(self):
        self.assertEqual(self.top("Einstein", replace(self.base, **EXPERIMENTAL)), "ಐನ್ಸ್ಟೈನ್")

    def test_experimental_config_keeps_valid_attested_spellings(self):
        w = replace(self.base, **EXPERIMENTAL)
        expected = {"Newton": "ನ್ಯೂಟನ್", "Python": "ಪೈಥಾನ್", "computer": "ಕಂಪ್ಯೂಟರ್", "Obama": "ಒಬಾಮ"}
        for word, spelling in expected.items():
            self.assertEqual(self.top(word, w), spelling, word)


if __name__ == "__main__":
    unittest.main()
