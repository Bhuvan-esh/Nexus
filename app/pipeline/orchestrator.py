import time
from typing import Optional, List, Dict, Any
from app.schemas.response import TransliterationResponse, TransliterationCandidate
from app.core.constants import LanguageCode, ConfidenceTier, ActionTier
from app.pipeline.preprocessor.normalizer import KannadaNormalizer
from app.pipeline.preprocessor.language_detector import LanguageDetector
from app.pipeline.extraction.tokenizer import AksharaTokenizer
from app.pipeline.structural_intelligence.coordinator import TriBranchCoordinator
from app.pipeline.postprocessor.fusion import CandidateFusion
from app.pipeline.postprocessor.verification import VerificationRouter

class PipelineOrchestrator:
    """
    End-to-End Orchestrator executing the complete transliteration pipeline:
    Normalization -> Language Detection -> Extraction -> Tri-Branch Intelligence
    -> Candidate Fusion -> Confidence Calibration -> Verification Routing.
    """

    def __init__(self, coordinator: Optional[TriBranchCoordinator] = None):
        self.coordinator = coordinator or TriBranchCoordinator()

    def process(self, text: str, source_language: Optional[str] = None) -> TransliterationResponse:
        start_time = time.perf_counter()

        # Step 1: Unicode NFC Normalisation & cleanup
        normalized = KannadaNormalizer.normalize(text)
        if not normalized:
            latency_ms = round((time.perf_counter() - start_time) * 1000, 2)
            return TransliterationResponse(
                input_text=text,
                normalized_text="",
                detected_language=LanguageCode.UNKNOWN,
                language_confidence=0.0,
                primary_output="",
                confidence=0.0,
                confidence_tier=ConfidenceTier.LOW,
                action=ActionTier.MANUAL_VERIFICATION,
                alternatives=[],
                tokens=[],
                latency_ms=latency_ms,
            )

        # Step 2: Language & Script Detection
        if source_language:
            try:
                detected_lang = LanguageCode(source_language)
                lang_confidence = 1.0
            except ValueError:
                detected_lang, lang_confidence = LanguageDetector.detect(normalized)
        else:
            detected_lang, lang_confidence = LanguageDetector.detect(normalized)

        # Step 3: Entity & Akshara Token Extraction
        tokens = AksharaTokenizer.tokenize_text(normalized)

        # If already native Kannada script, preserve directly
        if detected_lang == LanguageCode.KANNADA:
            latency_ms = round((time.perf_counter() - start_time) * 1000, 2)
            return TransliterationResponse(
                input_text=text,
                normalized_text=normalized,
                detected_language=detected_lang,
                language_confidence=lang_confidence,
                primary_output=normalized,
                confidence=0.98,
                confidence_tier=ConfidenceTier.HIGH,
                action=ActionTier.ACCEPT,
                alternatives=[],
                tokens=tokens,
                latency_ms=latency_ms,
            )

        # Step 4: Multi-Token Structural Intelligence & Fusion
        word_tokens = [t["value"] for t in tokens if t.get("transliterable", False)]
        processed_words: List[str] = []
        token_confidences: List[float] = []
        all_alternatives: List[TransliterationCandidate] = []

        word_idx = 0
        for token_data in tokens:
            if not token_data.get("transliterable", False):
                # Preserved entity, punctuation, or whitespace
                processed_words.append(token_data["value"])
                continue

            current_word = token_data["value"]

            # Only force Romanized Kannada when explicitly requested by the caller
            effective_lang = (
                source_language
                if source_language == LanguageCode.ROMANIZED_KANNADA.value
                else LanguageCode.ENGLISH.value
            )

            # Tri-branch evaluation
            eval_result = self.coordinator.evaluate_token(
                token=current_word,
                sentence_tokens=word_tokens,
                token_index=word_idx,
                language=effective_lang
            )

            # Candidate fusion
            fused_candidates = CandidateFusion.fuse(eval_result)

            # Verification & routing
            p_text, p_conf, c_tier, a_tier, alts = VerificationRouter.route(fused_candidates)

            processed_words.append(p_text if p_text else current_word)
            token_confidences.append(p_conf)
            if alts and not all_alternatives:
                all_alternatives = alts

            word_idx += 1

        primary_sentence = "".join(processed_words)
        avg_confidence = round(sum(token_confidences) / len(token_confidences), 2) if token_confidences else 0.50

        # Global sentence verification tier
        if avg_confidence >= 0.85:
            sentence_conf_tier = ConfidenceTier.HIGH
            sentence_action = ActionTier.ACCEPT
        elif avg_confidence >= 0.50:
            sentence_conf_tier = ConfidenceTier.MEDIUM
            sentence_action = ActionTier.ALTERNATIVES
        else:
            sentence_conf_tier = ConfidenceTier.LOW
            sentence_action = ActionTier.MANUAL_VERIFICATION

        latency_ms = round((time.perf_counter() - start_time) * 1000, 2)

        return TransliterationResponse(
            input_text=text,
            normalized_text=normalized,
            detected_language=detected_lang,
            language_confidence=lang_confidence,
            primary_output=primary_sentence,
            confidence=avg_confidence,
            confidence_tier=sentence_conf_tier,
            action=sentence_action,
            alternatives=all_alternatives,
            tokens=tokens,
            latency_ms=latency_ms,
        )

# Global orchestrator singleton
orchestrator = PipelineOrchestrator()
