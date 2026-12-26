from typing import List, Dict, Any, Tuple, Optional
from dataclasses import dataclass, field
from app.pipeline.structural_intelligence.rule_based.validator import PhoneticValidator
from app.pipeline.structural_intelligence.rule_based.sandhi_engine import SandhiEngine
from app.pipeline.structural_intelligence.attention.contextualizer import ContextualEngine
from app.pipeline.structural_intelligence.retrieval.stair_retriever import STAIRRetriever, RetrievedEntity
from app.pipeline.preprocessor.transliteration_base import BaseTransliterationEngine
from app.pipeline.preprocessor.normalizer import KannadaNormalizer

try:
    from src.pronunciation import pronounce as english_pronounce
    from src.candidate_generator import generate_candidates as english_generate_candidates
    from src.candidate_ranker import rank_candidates as english_rank_candidates
    _HAS_ENGLISH_G2P = True
except ImportError:
    _HAS_ENGLISH_G2P = False

@dataclass
class TriBranchEvaluation:
    token: str
    rule_candidates: List[Tuple[str, float]] = field(default_factory=list)
    attention_candidates: List[Tuple[str, float]] = field(default_factory=list)
    retrieval_candidates: List[RetrievedEntity] = field(default_factory=list)

class TriBranchCoordinator:
    """
    Central Coordinator for the Structural Intelligence Engine.
    Executes Rule-Based Phonetic Validation, Self-Attention Contextual Ranking,
    and STAIR Hierarchical ToC Retrieval with cross-branch candidate pooling.
    """

    def __init__(
        self,
        validator: Optional[PhoneticValidator] = None,
        context_engine: Optional[ContextualEngine] = None,
        retriever: Optional[STAIRRetriever] = None,
    ):
        self.validator = validator or PhoneticValidator()
        self.context_engine = context_engine or ContextualEngine()
        self.retriever = retriever or STAIRRetriever()

    def _english_g2p_candidates(self, token: str) -> List[Tuple[str, float]]:
        """Generates ranked English-to-Kannada phonetic candidates using the G2P engine."""
        if not _HAS_ENGLISH_G2P or not token:
            return []
        try:
            pron = english_pronounce(token)
            raw_cands = english_generate_candidates(token, pron)
            _, ranked = english_rank_candidates(raw_cands, token)
            results: List[Tuple[str, float]] = []
            for idx, cand in enumerate(ranked[:4]):
                text = KannadaNormalizer.normalize(cand.get("kannada", ""))
                if not text:
                    continue
                # Primary G2P candidate starts high so fusion & confidence scorer reflect strong phonetic match
                cand_score = float(cand.get("score", 0.92 - idx * 0.12))
                score = round(max(0.55, min(0.98, cand_score)), 2)
                results.append((text, score))
            return results
        except Exception:
            return []

    def evaluate_token(
        self,
        token: str,
        sentence_tokens: List[str] = None,
        token_index: int = 0,
        language: Optional[str] = None
    ) -> TriBranchEvaluation:
        """
        Runs the tri-branch evaluation on a single token within its sentence context.
        """
        sentence_tokens = sentence_tokens or [token]
        evaluation = TriBranchEvaluation(token=token)

        # 1. Base transliteration seed (use English G2P for English/Latin unless explicitly Romanized Kannada)
        use_english_g2p = (
            _HAS_ENGLISH_G2P
            and language != "kn-Latn"
            and token.lower() not in BaseTransliterationEngine.COMMON_WORDS
        )
        english_cands = self._english_g2p_candidates(token) if use_english_g2p else []
        base_kannada = (
            english_cands[0][0]
            if english_cands
            else BaseTransliterationEngine.transliterate_word(token)
        )

        # ----------------------------------------------------
        # Branch 3: STAIR-Inspired Structured ToC Retrieval
        # (Executed first so grounded entities inform rule & attention branches)
        # ----------------------------------------------------
        retrieval_results = self.retriever.retrieve(token)
        if not retrieval_results and base_kannada:
            retrieval_results = self.retriever.retrieve(base_kannada)
        evaluation.retrieval_candidates = retrieval_results

        # ----------------------------------------------------
        # Branch 1: Rule-Based Engine & Phonetic Validation
        # ----------------------------------------------------
        rule_results: List[Tuple[str, float]] = []
        candidate_pool = set()

        if english_cands:
            for e_text, e_score in english_cands:
                if e_text not in candidate_pool:
                    rule_results.append((e_text, e_score))
                    candidate_pool.add(e_text)
        elif base_kannada:
            base_score = self.validator.score_candidate(token, base_kannada)
            rule_results.append((base_kannada, base_score))
            candidate_pool.add(base_kannada)

            # Generate and score phonetic variants (vowel length & aspiration)
            variants = self.validator.generate_phonetic_variants(base_kannada)
            for var in variants[:4]:
                var_score = self.validator.score_candidate(token, var) * 0.85
                rule_results.append((var, round(var_score, 2)))
                candidate_pool.add(var)

        # Also validate and score STAIR candidates through the rule engine
        for r_cand in retrieval_results:
            c_text = KannadaNormalizer.normalize(r_cand.canonical_kannada)
            if c_text and c_text not in candidate_pool:
                r_score = self.validator.score_candidate(token, c_text)
                rule_results.append((c_text, r_score))
                candidate_pool.add(c_text)

        evaluation.rule_candidates = rule_results

        # ----------------------------------------------------
        # Branch 2: Self-Attention Contextual Understanding
        # ----------------------------------------------------
        all_candidates = list(candidate_pool)
        if all_candidates:
            attention_results = self.context_engine.disambiguate(
                candidates=all_candidates,
                sentence_tokens=sentence_tokens,
                target_index=token_index
            )
            evaluation.attention_candidates = attention_results

        return evaluation
