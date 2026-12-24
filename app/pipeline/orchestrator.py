"""End-to-end NEXUS pipeline.

Normalization -> language/script detection -> tokenization (protected spans)
-> Engine 1 (phonetic) + Engine 3 (STAIR) per word -> provisional spelling
-> Engine 2 (PRISM) scores each word's candidates in Kannada context
-> fusion -> confidence tiers -> reconstruction with the original spacing.

Context for PRISM is built in two passes: words to the left use their final
spellings, words to the right use provisional (phonetic + STAIR) spellings.
Input already in Kannada script is preserved and also used as context.
"""

from __future__ import annotations

import time
import unicodedata
from typing import Any, Dict, List, Optional

from app.core.constants import ActionTier, ConfidenceTier, LanguageCode, THRESHOLD_HIGH, THRESHOLD_MEDIUM
from app.pipeline.extraction.tokenizer import AksharaTokenizer
from app.pipeline.postprocessor.fusion import CandidateFusion
from app.pipeline.preprocessor.language_detector import LanguageDetector
from app.pipeline.preprocessor.normalizer import KannadaNormalizer
from app.pipeline.structural_intelligence.coordinator import TriBranchCoordinator, TriBranchEvaluation
from app.schemas.response import TransliterationCandidate, TransliterationResponse, WordResult

CONTEXT_CHARS = 300
AMBIGUITY_MARGIN = 0.05
MAX_ALTERNATIVES = 4


def _tier(confidence: float) -> ConfidenceTier:
    if confidence >= THRESHOLD_HIGH:
        return ConfidenceTier.HIGH
    if confidence >= THRESHOLD_MEDIUM:
        return ConfidenceTier.MEDIUM
    return ConfidenceTier.LOW


def _action(tier: ConfidenceTier) -> ActionTier:
    return {
        ConfidenceTier.HIGH: ActionTier.ACCEPT,
        ConfidenceTier.MEDIUM: ActionTier.ALTERNATIVES,
        ConfidenceTier.LOW: ActionTier.MANUAL_VERIFICATION,
    }[tier]


def _clean_context(text: str) -> str:
    return " ".join(unicodedata.normalize("NFC", text).split())


class PipelineOrchestrator:
    def __init__(self, coordinator: Optional[TriBranchCoordinator] = None):
        self.coordinator = coordinator or TriBranchCoordinator()

    # ------------------------------------------------------------------
    def engine_status(self) -> Dict[str, Any]:
        return {
            "phonetic": {"available": True, "component": "CMUdict/g2p-en/rules + Indian romanization"},
            "stair": {"available": True, **self.coordinator.retriever.stats()},
            "prism": self.coordinator.prism.status(),
            "fusion": {"weights": CandidateFusion.weights.to_dict()},
        }

    def _word_result(self, index: int, source: str, evaluation: TriBranchEvaluation, fused: List[Dict[str, Any]]) -> WordResult:
        warnings = list(evaluation.warnings)
        pronunciation = {}
        if evaluation.phonetic is not None:
            pronunciation = {
                "source": evaluation.phonetic.pronunciation_source,
                "phonemes": evaluation.phonetic.phonemes,
                "alternatives": evaluation.phonetic.alternatives,
                "known_english_word": evaluation.phonetic.known_english_word,
            }
        if not fused:
            warnings.append("unknown-word: no candidate could be generated; the source text is preserved")
            return WordResult(
                index=index, source=source, kannada=source, confidence=0.0,
                confidence_tier=ConfidenceTier.LOW, pronunciation=pronunciation, warnings=warnings,
            )
        best = fused[0]
        confidence = float(best["confidence"])
        ambiguous = len(fused) > 1 and (best["fused_score"] - fused[1]["fused_score"]) < AMBIGUITY_MARGIN
        if ambiguous:
            warnings.append("ambiguous: the runner-up spelling scored within the ambiguity margin")
        alternatives = [
            TransliterationCandidate(
                text=c["text"],
                confidence=float(c["confidence"]),
                source="+".join(c["sources"]) or "fused",
                features=c["features"],
                fused_score=c["fused_score"],
            )
            for c in fused[1 : 1 + MAX_ALTERNATIVES]
        ]
        return WordResult(
            index=index,
            source=source,
            kannada=best["text"],
            confidence=confidence,
            confidence_tier=_tier(confidence),
            alternatives=alternatives,
            features=best["features"],
            sources=best["sources"],
            provenance={**best["provenance"], "weights": best["weights"]},
            pronunciation=pronunciation,
            ambiguous=ambiguous,
            warnings=warnings,
        )

    def transliterate_tokens(self, tokens: List[Dict[str, Any]]) -> tuple[List[str], List[WordResult], List[str]]:
        """Return (output pieces aligned with tokens, word results, warnings)."""
        outputs = [t["value"] for t in tokens]
        latin = [i for i, t in enumerate(tokens) if t.get("transliterable") and t.get("script") == "latn"]
        evaluations: Dict[int, TriBranchEvaluation] = {}
        # Pass 1: phonetic + STAIR, provisional spelling without context.
        provisional = list(outputs)
        for i in latin:
            evaluation = self.coordinator.candidates(tokens[i]["value"])
            evaluations[i] = evaluation
            fused = CandidateFusion.fuse(evaluation, use_prism=False)
            if fused:
                provisional[i] = fused[0]["text"]
        # Pass 2: PRISM in context, final fusion, left to right.
        results: List[WordResult] = []
        warnings: List[str] = []
        for i in latin:
            left = _clean_context("".join(outputs[:i]))[-CONTEXT_CHARS:]
            right = _clean_context("".join(provisional[i + 1 :]))[:CONTEXT_CHARS]
            evaluation = self.coordinator.score_context(evaluations[i], left, right)
            fused = CandidateFusion.fuse(evaluation)
            result = self._word_result(i, tokens[i]["value"], evaluation, fused)
            outputs[i] = result.kannada
            results.append(result)
            for warning in evaluation.warnings:
                if warning.startswith("prism-unavailable") and warning not in warnings:
                    warnings.append(warning)
        return outputs, results, warnings

    # ------------------------------------------------------------------
    def process(self, text: str, source_language: Optional[str] = None) -> TransliterationResponse:
        start_time = time.perf_counter()
        normalized = KannadaNormalizer.normalize(text)
        if not normalized:
            return TransliterationResponse(
                input_text=text, normalized_text="", detected_language=LanguageCode.UNKNOWN,
                language_confidence=0.0, primary_output="", confidence=0.0,
                confidence_tier=ConfidenceTier.LOW, action=ActionTier.MANUAL_VERIFICATION,
                alternatives=[], tokens=[], latency_ms=round((time.perf_counter() - start_time) * 1000, 2),
                warnings=["empty-input"],
            )

        if source_language:
            try:
                detected_lang, lang_confidence = LanguageCode(source_language), 1.0
            except ValueError:
                detected_lang, lang_confidence = LanguageDetector.detect(normalized)
        else:
            detected_lang, lang_confidence = LanguageDetector.detect(normalized)

        tokens = AksharaTokenizer.tokenize_text(normalized)
        if detected_lang == LanguageCode.KANNADA:
            return TransliterationResponse(
                input_text=text, normalized_text=normalized, detected_language=detected_lang,
                language_confidence=lang_confidence, primary_output=normalized, confidence=0.98,
                confidence_tier=ConfidenceTier.HIGH, action=ActionTier.ACCEPT, alternatives=[],
                tokens=tokens, latency_ms=round((time.perf_counter() - start_time) * 1000, 2),
                warnings=["input-already-kannada: preserved unchanged"],
            )

        outputs, words, warnings = self.transliterate_tokens(tokens)
        primary = unicodedata.normalize("NFC", "".join(outputs))
        if words:
            confidence = round(sum(w.confidence for w in words) / len(words), 4)
        else:
            confidence = 1.0  # only protected spans/punctuation: preserved exactly
        tier = _tier(confidence)
        alternatives: List[TransliterationCandidate] = []
        if len(words) == 1:
            alternatives = list(words[0].alternatives)
        return TransliterationResponse(
            input_text=text,
            normalized_text=normalized,
            detected_language=detected_lang,
            language_confidence=lang_confidence,
            primary_output=primary,
            confidence=confidence,
            confidence_tier=tier,
            action=_action(tier),
            alternatives=alternatives,
            tokens=tokens,
            latency_ms=round((time.perf_counter() - start_time) * 1000, 2),
            words=words,
            engines={
                "prism_available": self.coordinator.prism.available,
                "stair_entries": self.coordinator.retriever.stats()["keys"],
                "fusion_weights_status": CandidateFusion.weights.provenance.get("status", "unknown"),
            },
            warnings=warnings,
        )


orchestrator = PipelineOrchestrator()
