from __future__ import annotations

import unicodedata
from pathlib import Path

import torch
import warnings
from torch import Tensor

from prism.model import PrismForMaskedLM
from prism.tokenizer import load_tokenizer
from prism.tokenizer import tokenizer_fingerprint
from prism.data import normalize_text


class PrismScorer:
    """CPU-compatible contextual scoring for Kannada text."""

    def __init__(
        self,
        checkpoint_path: str | Path,
        tokenizer_path: str | Path,
        device: str = "cpu",
    ) -> None:
        selected_device = torch.device(device)
        if selected_device.type == "cuda" and not torch.cuda.is_available():
            raise RuntimeError("CUDA was requested but is not available")
        self.device = selected_device
        self.tokenizer = load_tokenizer(tokenizer_path)
        self.model = PrismForMaskedLM.from_checkpoint(checkpoint_path, selected_device).eval()
        self.max_sequence_length = self.model.config.max_position_embeddings
        checkpoint = torch.load(checkpoint_path, map_location="cpu", weights_only=True)
        expected_hash = checkpoint.get("tokenizer_sha256")
        if expected_hash is not None:
            actual_hash = tokenizer_fingerprint(tokenizer_path)
            if expected_hash != actual_hash:
                raise ValueError("Tokenizer fingerprint does not match checkpoint")
        elif expected_hash is None:
            warnings.warn(
                "Checkpoint has no tokenizer_sha256; tokenizer compatibility is not cryptographically verified",
                RuntimeWarning,
                stacklevel=2,
            )
        if self.tokenizer.get_piece_size() != self.model.config.vocab_size:
            raise ValueError(
                "Tokenizer vocabulary size does not match checkpoint model vocabulary size"
            )

    @staticmethod
    def normalize(text: str) -> str:
        if not isinstance(text, str):
            raise TypeError("text must be a string")
        return normalize_text(text)

    def _validate_input_text(self, text: str) -> str:
        normalized = self.normalize(text)
        for token in ("[PAD]", "[UNK]", "[CLS]", "[SEP]", "[MASK]"):
            if token in normalized:
                raise ValueError(f"Literal special token {token} is not allowed")
        return normalized

    def score_sentence(self, sentence: str) -> float:
        text = self._validate_input_text(sentence)
        if not text:
            raise ValueError("sentence must contain at least one token")
        token_ids = self.tokenizer.encode(text, out_type=int)
        if not token_ids:
            raise ValueError("sentence must contain at least one tokenizer token")
        if len(token_ids) > self.max_sequence_length:
            token_ids = token_ids[-self.max_sequence_length:]
        input_ids = torch.tensor([token_ids], dtype=torch.long, device=self.device)
        with torch.no_grad():
            return float(self._pseudo_log_likelihood(input_ids).item())

    def score_candidate(self, context: str, candidate: str) -> float:
        context = self._validate_input_text(context) if context else ""
        candidate = self._validate_input_text(candidate)
        if not candidate:
            raise ValueError("candidate must not be empty")
        separator = " "
        text = separator.join(part for part in (context, candidate) if part)
        token_ids = self.tokenizer.encode(text, out_type=int)
        if not token_ids:
            raise ValueError("candidate and context must contain at least one tokenizer token")
        candidate_ids = self.tokenizer.encode(candidate, out_type=int)
        if not candidate_ids:
            raise ValueError("candidate must contain at least one tokenizer token")
        if len(token_ids) > self.max_sequence_length:
            token_ids = token_ids[-self.max_sequence_length:]
        if token_ids[-len(candidate_ids):] != candidate_ids:
            raise ValueError("candidate span could not be identified consistently")
        input_ids = torch.tensor([token_ids], dtype=torch.long, device=self.device)
        span = (len(token_ids) - len(candidate_ids), len(token_ids))
        with torch.no_grad():
            mean_score, raw_score = self._candidate_span_scores(input_ids, span)
        return float(mean_score.item())

    def score_candidate_details(
        self, context: str, candidate: str
    ) -> dict[str, float | str | int]:
        context = self._validate_input_text(context) if context else ""
        candidate = self._validate_input_text(candidate)
        if not isinstance(context, str) or not isinstance(candidate, str):
            raise TypeError("context and candidate must be strings")
        if not candidate:
            raise ValueError("candidate must not be empty")
        text = " ".join(part for part in (context, candidate) if part)
        token_ids = self.tokenizer.encode(text, out_type=int)
        candidate_ids = self.tokenizer.encode(candidate, out_type=int)
        if not token_ids or not candidate_ids:
            raise ValueError("candidate and context must contain at least one tokenizer token")
        if len(token_ids) > self.max_sequence_length:
            token_ids = token_ids[-self.max_sequence_length:]
        if token_ids[-len(candidate_ids):] == candidate_ids:
            start = len(token_ids) - len(candidate_ids)
        else:
            raise ValueError("candidate span could not be identified consistently")
        input_ids = torch.tensor([token_ids], dtype=torch.long, device=self.device)
        with torch.no_grad():
            mean_score, raw_score = self._candidate_span_scores(
                input_ids, (start, len(token_ids))
            )
        return {
            "candidate": candidate,
            "raw_score": float(raw_score.item()),
            "normalized_score": float(mean_score.item()),
            "rank": 0,
            "scoring_method": "candidate_span_mean_pseudo_log_likelihood",
            "candidate_token_start": start,
            "candidate_token_end": len(token_ids),
        }

    def _candidate_span_scores(
        self, input_ids: Tensor, span: tuple[int, int]
    ) -> tuple[Tensor, Tensor]:
        start, end = span
        if start < 0 or end > input_ids.shape[1] or start >= end:
            raise ValueError("invalid candidate token span")
        mask_id = self.tokenizer.piece_to_id("[MASK]")
        attention_mask = input_ids.ne(self.tokenizer.pad_id())
        total = torch.zeros((), dtype=torch.float64, device=self.device)
        copies = input_ids.repeat(end - start, 1)
        positions = list(range(start, end))
        for offset, position in enumerate(positions):
            copies[offset, position] = mask_id
        logits = self.model(copies, attention_mask.repeat(end - start, 1))["logits"]
        for offset, position in enumerate(positions):
            original = input_ids[:, position].clone()
            token_logits = logits[offset : offset + 1, position]
            total += (
                torch.log_softmax(token_logits.float(), dim=-1)
                .gather(1, original.unsqueeze(1))
                .squeeze(1)
                .double()
                .sum()
            )
        token_count = torch.tensor(end - start, dtype=torch.float64, device=self.device)
        return total / token_count, total

    def score_candidates(
        self, context: str, candidates: list[str]
    ) -> list[dict[str, float | str | int]]:
        if not isinstance(candidates, list):
            raise TypeError("candidates must be a list")
        results: list[dict[str, float | str | int]] = []
        seen: set[str] = set()
        for candidate in candidates:
            if not isinstance(candidate, str):
                raise TypeError("every candidate must be a string")
            normalized = self._validate_input_text(candidate)
            if not normalized:
                raise ValueError("candidate must not be empty")
            if normalized in seen:
                continue
            seen.add(normalized)
            details = self.score_candidate_details(context, normalized)
            results.append(details)
        results.sort(
            key=lambda item: (-float(item["normalized_score"]), str(item["candidate"]))
        )
        for rank, item in enumerate(results, start=1):
            item["rank"] = rank
        return results

    def _pseudo_log_likelihood(self, input_ids: Tensor) -> Tensor:
        mask_id = self.tokenizer.piece_to_id("[MASK]")
        pad_id = self.tokenizer.pad_id()
        attention_mask = input_ids.ne(pad_id)
        total = torch.zeros((), dtype=torch.float64, device=self.device)
        for position in range(input_ids.shape[1]):
            original = input_ids[:, position].clone()
            masked = input_ids.clone()
            masked[:, position] = mask_id
            with torch.no_grad():
                logits = self.model(masked, attention_mask)["logits"][:, position]
                total += torch.log_softmax(logits.float(), dim=-1).gather(
                    1, original.unsqueeze(1)
                ).squeeze(1).double().sum()
        token_count = input_ids.ne(self.tokenizer.pad_id()).sum()
        return total / token_count.to(dtype=torch.float64)
