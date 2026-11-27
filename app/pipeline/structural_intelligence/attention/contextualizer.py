from typing import List, Dict, Any, Tuple
from app.pipeline.structural_intelligence.attention.model_runner import ModelRunner

class ContextualEngine:
    """
    Self-Attention and Contextual Understanding Engine.
    Disambiguates homophones, resolves polysemy, and scores transliteration candidates
    using surrounding sentence tokens.
    """

    def __init__(self, runner: ModelRunner = None):
        self.runner = runner or ModelRunner()

    def disambiguate(
        self,
        candidates: List[str],
        sentence_tokens: List[str],
        target_index: int
    ) -> List[Tuple[str, float]]:
        """
        Ranks candidates given the surrounding sentence context.
        Returns a list of (candidate, score) tuples sorted by descending context score.
        """
        if not candidates:
            return []

        # Extract left and right context windows (up to 3 words each)
        start_idx = max(0, target_index - 3)
        end_idx = min(len(sentence_tokens), target_index + 4)

        left_ctx = sentence_tokens[start_idx:target_index]
        right_ctx = sentence_tokens[target_index + 1:end_idx] if target_index + 1 < len(sentence_tokens) else []

        scores = self.runner.score_candidates_with_context(candidates, left_ctx, right_ctx)

        # Sort candidates by score descending
        ranked = sorted(scores.items(), key=lambda x: x[1], reverse=True)
        return ranked
