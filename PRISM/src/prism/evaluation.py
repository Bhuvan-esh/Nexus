from __future__ import annotations

import json
import math
from pathlib import Path

import torch
import warnings

from prism.data import iter_text, pack_token_ids
from prism.masking import mask_tokens
from prism.model import PrismForMaskedLM
from prism.scoring import PrismScorer
from prism.tokenizer import load_tokenizer
from prism.tokenizer import tokenizer_fingerprint


def ranking_metrics(
    positions: list[int], candidate_counts: list[int]
) -> dict[str, float | int | None]:
    if len(positions) != len(candidate_counts):
        raise ValueError("positions and candidate_counts must have equal length")
    if not positions:
        raise ValueError("ranking examples must not be empty")
    reciprocal_rank = sum(1.0 / position for position in positions)
    top1 = sum(position == 1 for position in positions)
    evaluable = [
        position
        for position, count in zip(positions, candidate_counts)
        if count > 5
    ]
    top5 = sum(position <= 5 for position in evaluable)
    count = len(positions)
    return {
        "top1_accuracy": top1 / count,
        "top5_accuracy": top5 / len(evaluable) if evaluable else None,
        "mrr": reciprocal_rank / count,
        "top5_evaluable_examples": len(evaluable),
    }


@torch.inference_mode()
def evaluate_mlm(
    checkpoint_path: str | Path,
    tokenizer_path: str | Path,
    text_path: str | Path,
    batch_size: int = 32,
    max_sequence_length: int = 512,
    seed: int = 13,
) -> dict[str, float | int]:
    cpu_rng_state = torch.random.get_rng_state()
    cuda_rng_state = torch.cuda.get_rng_state_all() if torch.cuda.is_available() else None
    torch.manual_seed(seed)
    tokenizer = load_tokenizer(tokenizer_path)
    model = PrismForMaskedLM.from_checkpoint(checkpoint_path).eval()
    if max_sequence_length > model.config.max_position_embeddings:
        raise ValueError(
            "max_sequence_length exceeds model positional embedding capacity"
        )
    if tokenizer.get_piece_size() != model.config.vocab_size:
        raise ValueError("Tokenizer vocabulary size does not match checkpoint model vocabulary size")
    checkpoint = torch.load(checkpoint_path, map_location="cpu", weights_only=True)
    expected_hash = checkpoint.get("tokenizer_sha256")
    if expected_hash is not None and expected_hash != tokenizer_fingerprint(tokenizer_path):
        raise ValueError("Tokenizer fingerprint does not match checkpoint")
    if expected_hash is None:
        warnings.warn(
            "Checkpoint has no tokenizer_sha256; tokenizer compatibility is not cryptographically verified",
            RuntimeWarning,
            stacklevel=2,
        )
    pad_id = tokenizer.pad_id()
    separator_id = tokenizer.piece_to_id("[SEP]")
    mask_id = tokenizer.piece_to_id("[MASK]")
    special_ids = {
        tokenizer.unk_id(),
        tokenizer.piece_to_id("[CLS]"),
        separator_id,
        mask_id,
    }
    sequence_iterator = (
        torch.tensor(ids, dtype=torch.long)
        for ids in pack_token_ids(
            iter_text(Path(text_path)),
            tokenizer,
            max_sequence_length,
            separator_id,
            pad_id,
        )
    )
    total_loss = 0.0
    total_masked = 0
    top1 = top5 = 0
    top5_limit = 5
    documents = 0
    while True:
        batch_items = []
        for _ in range(batch_size):
            try:
                batch_items.append(next(sequence_iterator))
            except StopIteration:
                break
        if not batch_items:
            break
        documents += len(batch_items)
        batch = torch.stack(batch_items)
        masked, labels = mask_tokens(
            batch.clone(),
            tokenizer.get_piece_size(),
            mask_id,
            special_ids,
            pad_id,
        )
        logits = model(masked, batch.ne(pad_id))["logits"]
        selected = labels.ne(-100)
        if not selected.any():
            continue
        target = labels[selected]
        selected_logits = logits[selected]
        loss = torch.nn.functional.cross_entropy(
            selected_logits, target, reduction="sum"
        )
        total_loss += float(loss)
        total_masked += int(selected.sum())
        top1 += int(selected_logits.argmax(dim=-1).eq(target).sum())
        top5 += int(selected_logits.topk(5, dim=-1).indices.eq(target.unsqueeze(1)).any(dim=1).sum())
    if total_masked == 0:
        torch.random.set_rng_state(cpu_rng_state)
        if cuda_rng_state is not None:
            torch.cuda.set_rng_state_all(cuda_rng_state)
        raise ValueError("evaluation text produced no eligible masked tokens")
    mean_loss = total_loss / total_masked
    torch.random.set_rng_state(cpu_rng_state)
    if cuda_rng_state is not None:
        torch.cuda.set_rng_state_all(cuda_rng_state)
    return {
        "loss": mean_loss,
        "perplexity": math.exp(min(mean_loss, 100.0)),
        "top1_accuracy": top1 / total_masked,
        "top5_accuracy": top5 / total_masked,
        "masked_tokens": total_masked,
        "documents": documents,
        "packed_sequences": documents,
    }


def evaluate_candidate_ranking(
    examples_path: str | Path,
    checkpoint_path: str | Path,
    tokenizer_path: str | Path,
) -> dict[str, float | int | str]:
    examples = []
    with Path(examples_path).open("r", encoding="utf-8") as source:
        for line in source:
            if line.strip():
                examples.append(json.loads(line))
    if not examples:
        raise ValueError("candidate evaluation file is empty")
    scorer = PrismScorer(checkpoint_path, tokenizer_path)
    positions: list[int] = []
    candidate_counts: list[int] = []
    for example in examples:
        required = ("context", "candidates", "correct")
        if any(key not in example for key in required):
            raise ValueError("candidate example requires context, candidates, and correct")
        context = PrismScorer.normalize(example["context"])
        candidates = list(dict.fromkeys(
            PrismScorer.normalize(candidate) for candidate in example["candidates"]
        ))
        correct = PrismScorer.normalize(example["correct"])
        if correct not in candidates:
            raise ValueError("correct candidate is not present in candidate options")
        ranked = scorer.score_candidates(context, candidates)
        ranking = [item["candidate"] for item in ranked]
        try:
            position = ranking.index(correct) + 1
        except ValueError:
            position = len(ranking) + 1
        positions.append(position)
        candidate_counts.append(len(ranking))
    count = len(examples)
    metrics = ranking_metrics(positions, candidate_counts)
    return {
        "top1_accuracy": metrics["top1_accuracy"],
        "top5_accuracy": metrics["top5_accuracy"],
        "mrr": metrics["mrr"],
        "examples": count,
        "top5_evaluable_examples": metrics["top5_evaluable_examples"],
        "status": "measured",
    }
