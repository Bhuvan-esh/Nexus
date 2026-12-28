"""End-to-end NEXUS pipeline.

Normalization -> language/script detection -> tokenization (protected spans)
-> Engine 1 (phonetic) + Engine 3 (STAIR) per word -> provisional spelling
-> Engine 2 (PRISM) scores each word's candidates in Kannada context
-> fusion -> confidence tiers -> reconstruction with the original spacing.

Context for PRISM is built in two passes: words to the left use their final
spellings, words to the right use provisional (phonetic + STAIR) spellings.
Input already in Kannada script is preserved and also used as context.

Routing is token-level (``LanguageDetector.profile_tokens``): Kannada-script
words are never changed, every Latin-script word is transliterated, and
protected spans (numbers, URLs, e-mails, punctuation) pass through. A text is
returned unchanged only when it contains no Latin-script word at all, so a
Kannada sentence with English names (code-mixed) is transliterated word by word.

Text preservation: the *original* text is tokenized (whitespace runs, newlines,
punctuation, numbers, URLs, e-mails and Kannada code points are kept byte for
byte) and only Latin-word spans are replaced. Normalization is used internally
(language detection, PRISM context, the engine form of a word, the reported
``normalized_text``) but never rewrites the output.
"""

from __future__ import annotations

import hashlib
import json
import time
import unicodedata
from dataclasses import asdict
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.core.constants import ActionTier, ConfidenceTier, KANNADA_VIRAMA, LanguageCode, THRESHOLD_HIGH, THRESHOLD_MEDIUM, ZWNJ
from app.pipeline.extraction.tokenizer import AksharaTokenizer
from app.pipeline.postprocessor.fusion import CandidateFusion
from app.pipeline.preprocessor.language_detector import LanguageDetector, TokenLanguageProfile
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


def _is_kannada_word(token: Dict[str, Any]) -> bool:
    return token.get("type") == "word" and token.get("script") == "kn"


def _engine_form(word: str) -> str:
    """The form of a Latin word given to the engines (curly apostrophes etc. normalized)."""
    return unicodedata.normalize("NFC", KannadaNormalizer.replace_homoglyphs(word))


_KANNADA_CONSONANT_START = tuple(chr(c) for c in range(0x0C95, 0x0CBA))


class PipelineOrchestrator:
    def __init__(self, coordinator: Optional[TriBranchCoordinator] = None):
        self.coordinator = coordinator or TriBranchCoordinator()

    # ------------------------------------------------------------------
    @staticmethod
    def prepare(text: str) -> tuple[str, List[Dict[str, Any]]]:
        """(normalized text for analysis, tokens of the ORIGINAL text) -- shared by REST and WebSocket."""
        return KannadaNormalizer.normalize(text), AksharaTokenizer.tokenize_text(text or "")

    @staticmethod
    def route(normalized: str, tokens: List[Dict[str, Any]], source_language: Optional[str] = None
              ) -> tuple[LanguageCode, float, TokenLanguageProfile, List[str]]:
        """Token-level language routing shared by the REST and streaming paths.

        Returns (reported language, confidence, token profile, warnings). A valid
        ``source_language`` hint is reported as the language, but it never stops
        Latin-script words from being transliterated: Kannada-script words are
        preserved in every case, so transliterating the Latin words is safe.
        """
        profile = LanguageDetector.profile_tokens(tokens, normalized)
        language, confidence = profile.language, profile.confidence
        warnings: List[str] = []
        if source_language:
            try:
                language, confidence = LanguageCode(source_language), 1.0
            except ValueError:
                warnings.append(f"invalid-language-hint: {source_language!r} ignored")
            else:
                if language == LanguageCode.KANNADA and profile.needs_transliteration:
                    warnings.append("language-hint-kn-with-latin-words: Kannada words preserved, Latin-script words transliterated")
        return language, confidence, profile, warnings

    def warm_up(self) -> Dict[str, float]:
        """Load lazily initialized resources before the first user request.

        Profiling showed a ~5.4 s first request: PRISM load and first forward
        pass, the STAIR word-frequency lexicon (737k types) and the g2p-en
        model (first out-of-vocabulary word). Returns per-step seconds.
        """
        timings: Dict[str, float] = {}
        started = time.perf_counter()
        self.coordinator.prism.status()
        timings["prism_load"] = round(time.perf_counter() - started, 2)
        started = time.perf_counter()
        self.coordinator.retriever.stats()  # loads the word-frequency lexicon
        timings["stair_frequencies"] = round(time.perf_counter() - started, 2)
        started = time.perf_counter()
        # An out-of-vocabulary Latin word (g2p-en) inside Kannada context (PRISM forward pass).
        self.process("ನಮ್ಮ Zyxwarmupa ಪರೀಕ್ಷೆ")
        timings["first_inference"] = round(time.perf_counter() - started, 2)
        return timings

    def pipeline_fingerprint(self) -> str:
        """Short hash of everything that can change a transliteration result.

        Used in every cache key, so a new PRISM checkpoint or tokenizer, PRISM
        becoming (un)available, new fusion weights, a phonetic configuration
        change or a STAIR index update can never serve a stale cached result.
        Cheap: all parts are cached in-process (no file I/O per request).
        """
        from app.pipeline.structural_intelligence.phonetic import indic_romanization

        stair = self.coordinator.retriever.stats()
        phonetic = getattr(self.coordinator.phonetic, "config", None)
        state = {
            "prism": self.coordinator.prism.fingerprint(),
            "fusion": CandidateFusion.weights.to_dict(),
            "phonetic": asdict(phonetic) if phonetic is not None else None,
            "romanization": [indic_romanization.FINAL_INHERENT_A_PENALTY, indic_romanization.FINAL_U_PENALTY],
            "stair": [stair.get("keys"), stair.get("entries_by_tier"), stair.get("attested_confidence"),
                      stair.get("kannada_word_types")],
        }
        return hashlib.sha256(json.dumps(state, sort_keys=True, default=str).encode()).hexdigest()[:16]

    def engine_status(self) -> Dict[str, Any]:
        """Engine status for the public API: no filesystem paths or exception text."""
        stair = self.coordinator.retriever.stats()
        stair["attested_source"] = Path(stair["attested_source"]).name if stair.get("attested_source") else None
        weights = CandidateFusion.weights.to_dict()
        provenance = weights.pop("provenance", {}) or {}
        return {
            "phonetic": {"available": True, "component": "CMUdict/g2p-en/rules + Indian romanization + spelling reading"},
            "stair": {"available": True, **stair},
            "prism": self.coordinator.prism.public_status(),
            "fusion": {"weights": weights, "provenance_status": provenance.get("status", "unknown"),
                       "tuned_at": provenance.get("tuned_at")},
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
            evaluation = self.coordinator.candidates(_engine_form(tokens[i]["value"]))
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
        # A transliterated word ending in virama followed directly (no space) by a
        # Kannada suffix ("Rahulನ") would otherwise fuse into a conjunct
        # (ರಾಹುಲ್ನ); ZWNJ keeps the word visually intact (ರಾಹುಲ್‌ನ), as in
        # standard Kannada spelling of loanwords with case suffixes.
        # Symmetrically, a Kannada word ending in virama written directly before a
        # transliterated word ("ಸ್Rahul") must not fuse with it either.
        for i in latin:
            if (i + 1 < len(tokens) and _is_kannada_word(tokens[i + 1])
                    and outputs[i].endswith(KANNADA_VIRAMA) and not outputs[i + 1].startswith(ZWNJ)):
                outputs[i] = outputs[i] + ZWNJ
            if (i > 0 and _is_kannada_word(tokens[i - 1]) and tokens[i - 1]["value"].endswith(KANNADA_VIRAMA)
                    and outputs[i].startswith(_KANNADA_CONSONANT_START)):
                outputs[i] = ZWNJ + outputs[i]
        return outputs, results, warnings

    # ------------------------------------------------------------------
    def process(self, text: str, source_language: Optional[str] = None) -> TransliterationResponse:
        start_time = time.perf_counter()
        normalized, tokens = self.prepare(text)
        if not normalized:
            return TransliterationResponse(
                input_text=text, normalized_text="", detected_language=LanguageCode.UNKNOWN,
                language_confidence=0.0, primary_output="", confidence=0.0,
                confidence_tier=ConfidenceTier.LOW, action=ActionTier.MANUAL_VERIFICATION,
                alternatives=[], tokens=[], latency_ms=round((time.perf_counter() - start_time) * 1000, 2),
                warnings=["empty-input"],
            )

        detected_lang, lang_confidence, profile, route_warnings = self.route(normalized, tokens, source_language)
        if not profile.needs_transliteration and profile.kannada_words:
            # Kannada words only (plus protected spans): nothing to transliterate.
            return TransliterationResponse(
                input_text=text, normalized_text=normalized, detected_language=detected_lang,
                language_confidence=lang_confidence, primary_output=text, confidence=0.98,
                confidence_tier=ConfidenceTier.HIGH, action=ActionTier.ACCEPT, alternatives=[],
                tokens=tokens, latency_ms=round((time.perf_counter() - start_time) * 1000, 2),
                engines={"routing": profile.as_dict()},
                warnings=route_warnings + ["input-already-kannada: preserved unchanged"],
            )

        outputs, words, warnings = self.transliterate_tokens(tokens)
        warnings = route_warnings + warnings
        # Original pieces are kept byte for byte; only transliterated words are new (and NFC).
        primary = "".join(outputs)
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
                "routing": profile.as_dict(),
            },
            warnings=warnings,
        )


orchestrator = PipelineOrchestrator()


def _register_cache_fingerprint() -> None:
    from app.db.cache import HotCache

    HotCache.fingerprint_provider = orchestrator.pipeline_fingerprint


_register_cache_fingerprint()
