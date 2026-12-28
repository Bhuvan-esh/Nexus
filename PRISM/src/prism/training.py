from __future__ import annotations

import json
import math
import random
import os
import tempfile
import warnings
from pathlib import Path
from typing import Iterator

import torch
from torch import Tensor
from torch.utils.data import DataLoader, IterableDataset

from prism.config import ModelConfig
from prism.data import iter_text, pack_token_ids, sha256_file
from prism.masking import mask_tokens
from prism.model import PrismForMaskedLM
from prism.tokenizer import load_tokenizer
from prism.tokenizer import tokenizer_fingerprint


class PackedTextDataset(IterableDataset[Tensor]):
    def __init__(
        self,
        text_path: Path,
        tokenizer_path: Path,
        sequence_length: int,
        pad_token_id: int,
        separator_token_id: int,
        shuffle_buffer_size: int = 8192,
        seed: int = 13,
    ) -> None:
        super().__init__()
        self.text_path = text_path
        self.tokenizer_path = tokenizer_path
        self.sequence_length = sequence_length
        self.pad_token_id = pad_token_id
        self.separator_token_id = separator_token_id
        self.shuffle_buffer_size = shuffle_buffer_size
        self.seed = seed
        self._epoch = 0

    def __iter__(self) -> Iterator[Tensor]:
        tokenizer = load_tokenizer(self.tokenizer_path)
        self._epoch += 1
        generator = random.Random(self.seed + self._epoch)
        buffer: list[str] = []
        def shuffled_texts() -> Iterator[str]:
            for text in iter_text(self.text_path):
                if len(buffer) < self.shuffle_buffer_size:
                    buffer.append(text)
                else:
                    index = generator.randrange(len(buffer))
                    outgoing = buffer[index]
                    buffer[index] = text
                    yield outgoing
            generator.shuffle(buffer)
            yield from buffer

        for ids in pack_token_ids(
            shuffled_texts(),
            tokenizer,
            self.sequence_length,
            self.separator_token_id,
            self.pad_token_id,
        ):
            yield torch.tensor(ids, dtype=torch.long)


def _device_from_arg(device: str) -> torch.device:
    chosen = torch.device(device)
    if chosen.type == "cuda" and not torch.cuda.is_available():
        raise RuntimeError("CUDA was requested but is not available")
    return chosen


def validation_loss(
    model: PrismForMaskedLM,
    data_path: Path,
    tokenizer_path: Path,
    sequence_length: int,
    pad_token_id: int,
    separator_token_id: int,
    mask_token_id: int,
    special_token_ids: set[int],
    device: torch.device,
) -> float:
    tokenizer = load_tokenizer(tokenizer_path)
    model.eval()
    random_state = torch.random.get_rng_state()
    cuda_state = torch.cuda.get_rng_state_all() if torch.cuda.is_available() else None
    torch.manual_seed(13)
    total_loss = 0.0
    total_tokens = 0
    try:
        with torch.no_grad():
            for ids in pack_token_ids(
                iter_text(data_path),
                tokenizer,
                sequence_length,
                separator_token_id,
                pad_token_id,
            ):
                input_ids = torch.tensor([ids], dtype=torch.long, device=device)
                masked, labels = mask_tokens(
                    input_ids.clone(),
                    tokenizer.get_piece_size(),
                    mask_token_id,
                    special_token_ids,
                    pad_token_id,
                    probability=0.15,
                )
                output = model(masked, input_ids.ne(pad_token_id), labels)
                selected = labels.ne(-100).sum()
                if selected:
                    total_loss += float(output["loss"]) * int(selected)
                    total_tokens += int(selected)
    finally:
        model.train()
        torch.random.set_rng_state(random_state)
        if cuda_state is not None:
            torch.cuda.set_rng_state_all(cuda_state)
    if total_tokens == 0:
        raise RuntimeError("Validation text produced no eligible masked tokens")
    return total_loss / total_tokens


def train(
    data_path: Path,
    tokenizer_path: Path,
    output_dir: Path,
    preset: str = "S",
    max_steps: int = 10_000,
    batch_size: int = 16,
    gradient_accumulation_steps: int = 4,
    learning_rate: float = 5e-4,
    weight_decay: float = 0.01,
    warmup_ratio: float = 0.05,
    save_every: int = 500,
    max_sequence_length: int = 512,
    seed: int = 13,
    device: str = "auto",
    resume_from: Path | None = None,
    validation_path: Path | None = None,
    validation_every: int = 0,
) -> Path:
    if (validation_path is None) != (validation_every <= 0):
        if validation_path is None:
            raise ValueError("--validation-every requires --validation-data")
        raise ValueError("--validation-data requires a positive --validation-every")
    if max_steps <= 0 or batch_size <= 0 or gradient_accumulation_steps <= 0:
        raise ValueError("max_steps, batch_size and gradient accumulation must be positive")
    if save_every <= 0:
        raise ValueError("save_every must be positive")
    if not 0 <= warmup_ratio < 1:
        raise ValueError("warmup_ratio must be in [0, 1)")
    random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)

    tokenizer = load_tokenizer(tokenizer_path)
    vocab_size = tokenizer.get_piece_size()
    config = ModelConfig.preset(preset, vocab_size=vocab_size)
    if max_sequence_length > config.max_position_embeddings:
        raise ValueError("max_sequence_length exceeds model positional embedding capacity")
    pad_id = tokenizer.pad_id()
    separator_id = tokenizer.piece_to_id("[SEP]")
    mask_id = tokenizer.piece_to_id("[MASK]")
    special_ids = {
        tokenizer.unk_id(),
        tokenizer.piece_to_id("[CLS]"),
        separator_id,
        mask_id,
    }
    if pad_id != config.pad_token_id:
        config = ModelConfig(**{**config.to_dict(), "pad_token_id": pad_id})

    selected_device = _device_from_arg(
        ("cuda" if torch.cuda.is_available() else "cpu") if device == "auto" else device
    )
    model = PrismForMaskedLM(config).to(selected_device)
    decay_parameters = []
    no_decay_parameters = []
    for name, parameter in model.named_parameters():
        if not parameter.requires_grad:
            continue
        if parameter.ndim == 1 or name.endswith(".bias"):
            no_decay_parameters.append(parameter)
        else:
            decay_parameters.append(parameter)
    optimizer = torch.optim.AdamW(
        [
            {"params": decay_parameters, "weight_decay": weight_decay},
            {"params": no_decay_parameters, "weight_decay": 0.0},
        ],
        lr=learning_rate,
        betas=(0.9, 0.98),
    )
    decay_steps = max(1, max_steps - int(max_steps * warmup_ratio))

    def schedule(step: int) -> float:
        warmup_steps = int(max_steps * warmup_ratio)
        if warmup_steps and step < warmup_steps:
            return (step + 1) / warmup_steps
        progress = min(1.0, max(0.0, (step - warmup_steps) / decay_steps))
        return 0.5 * (1.0 + math.cos(math.pi * progress))

    scheduler = torch.optim.lr_scheduler.LambdaLR(optimizer, schedule)
    start_step = 0
    use_bf16 = selected_device.type == "cuda" and torch.cuda.is_bf16_supported()
    amp_dtype = torch.bfloat16 if use_bf16 else torch.float16
    scaler = torch.amp.GradScaler(
        "cuda", enabled=selected_device.type == "cuda" and not use_bf16
    )
    batches_seen = 0
    data_sha256 = sha256_file(data_path)
    if resume_from is not None:
        checkpoint = torch.load(resume_from, map_location="cpu", weights_only=True)
        if checkpoint["config"] != config.to_dict():
            raise ValueError("Checkpoint model configuration does not match tokenizer/preset")
        tokenizer_hash = tokenizer_fingerprint(tokenizer_path)
        if "tokenizer_sha256" in checkpoint and checkpoint["tokenizer_sha256"] != tokenizer_hash:
            raise ValueError("Checkpoint tokenizer fingerprint does not match tokenizer")
        if "tokenizer_sha256" not in checkpoint:
            warnings.warn(
                "Checkpoint has no tokenizer_sha256; tokenizer compatibility is not cryptographically verified",
                RuntimeWarning,
                stacklevel=2,
            )
        if "data_sha256" in checkpoint:
            actual_data_hash = data_sha256
            if checkpoint["data_sha256"] != actual_data_hash:
                raise ValueError("Checkpoint data fingerprint does not match training data")
        for setting in ("batch_size", "gradient_accumulation_steps", "max_sequence_length", "data_path", "seed"):
            if setting in checkpoint and checkpoint[setting] != {
                "batch_size": batch_size,
                "gradient_accumulation_steps": gradient_accumulation_steps,
                "max_sequence_length": max_sequence_length,
                "data_path": str(data_path.resolve()),
                "seed": seed,
            }[setting]:
                raise ValueError(f"Checkpoint {setting} does not match the resume settings")
        for setting, expected in (
            ("max_steps", max_steps),
            ("warmup_ratio", warmup_ratio),
            ("weight_decay", weight_decay),
            ("learning_rate", learning_rate),
        ):
            if setting in checkpoint and checkpoint[setting] != expected:
                raise ValueError(f"Checkpoint {setting} does not match the resume settings")
        model.load_state_dict(checkpoint["model"])
        optimizer.load_state_dict(checkpoint["optimizer"])
        scheduler.load_state_dict(checkpoint["scheduler"])
        start_step = int(checkpoint["step"])
        if checkpoint.get("scaler"):
            scaler.load_state_dict(checkpoint["scaler"])
        batches_seen = int(
            checkpoint.get("batches_seen", start_step * gradient_accumulation_steps)
        )

    dataset = PackedTextDataset(
        data_path,
        tokenizer_path,
        max_sequence_length,
        pad_id,
        separator_id,
        seed=seed,
    )
    loader_generator = torch.Generator()
    loader_generator.manual_seed(seed)
    loader = DataLoader(dataset, batch_size=batch_size, generator=loader_generator)
    iterator = iter(loader)
    for _ in range(batches_seen):
        try:
            next(iterator)
        except StopIteration:
            iterator = iter(loader)
            next(iterator)
    if resume_from is not None:
        checkpoint = torch.load(resume_from, map_location="cpu", weights_only=True)
        if "random_state" in checkpoint:
            random.setstate(checkpoint["random_state"]["python"])
            torch.random.set_rng_state(checkpoint["random_state"]["torch"])
            if "cuda" in checkpoint["random_state"] and selected_device.type == "cuda":
                torch.cuda.set_rng_state_all(checkpoint["random_state"]["cuda"])
    output_dir.mkdir(parents=True, exist_ok=True)
    metrics_path = output_dir / "metrics.jsonl"
    if resume_from is not None and metrics_path.is_file():
        retained = []
        for line in metrics_path.read_text(encoding="utf-8").splitlines():
            try:
                record = json.loads(line)
                if int(record["step"]) <= start_step:
                    retained.append(line)
            except (json.JSONDecodeError, KeyError, TypeError, ValueError):
                retained.append(line)
        metrics_path.write_text(
            "".join(line + "\n" for line in retained),
            encoding="utf-8",
        )
    model.train()
    step = start_step
    consecutive_nonfinite_loss = 0
    consecutive_nonfinite_gradient = 0
    consecutive_no_progress = 0
    with metrics_path.open("a", encoding="utf-8") as metrics:
        while step < max_steps:
            optimizer.zero_grad(set_to_none=True)
            accumulated_loss = 0.0
            for _ in range(gradient_accumulation_steps):
                try:
                    input_ids = next(iterator).to(selected_device)
                    batches_seen += 1
                except StopIteration:
                    iterator = iter(loader)
                    try:
                        input_ids = next(iterator).to(selected_device)
                        batches_seen += 1
                    except StopIteration as error:
                        raise RuntimeError("Training text produced no token sequences") from error
                masked_ids, labels = mask_tokens(
                    input_ids.clone(),
                    vocab_size,
                    mask_id,
                    special_ids,
                    pad_id,
                )
                attention_mask = input_ids.ne(pad_id)
                with torch.autocast(
                    device_type=selected_device.type,
                    dtype=amp_dtype,
                    enabled=selected_device.type == "cuda",
                ):
                    output = model(masked_ids, attention_mask, labels)
                    loss = output["loss"] / gradient_accumulation_steps
                scaler.scale(loss).backward()
                accumulated_loss += float(loss.detach()) * gradient_accumulation_steps
            if not math.isfinite(accumulated_loss):
                consecutive_nonfinite_loss += 1
                consecutive_no_progress += 1
                consecutive_nonfinite_gradient = 0
                optimizer.zero_grad(set_to_none=True)
                if scaler.is_enabled():
                    if consecutive_nonfinite_loss >= 100 or consecutive_no_progress >= 100:
                        raise RuntimeError("Repeated non-finite training losses")
                    continue
                raise RuntimeError("Training loss became non-finite")
            consecutive_nonfinite_loss = 0
            scaler.unscale_(optimizer)
            grad_norm = torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            if not torch.isfinite(grad_norm):
                if scaler.is_enabled():
                    consecutive_nonfinite_gradient += 1
                    consecutive_no_progress += 1
                    optimizer.zero_grad(set_to_none=True)
                    scaler.update()
                    if consecutive_nonfinite_gradient >= 100 or consecutive_no_progress >= 100:
                        raise RuntimeError("Repeated non-finite gradient updates")
                    continue
                raise RuntimeError("Gradient norm became non-finite")
            consecutive_nonfinite_gradient = 0
            consecutive_no_progress = 0
            scale_before = scaler.get_scale()
            scaler.step(optimizer)
            scaler.update()
            scale_after = scaler.get_scale()
            if scale_after < scale_before:
                continue
            scheduled_learning_rate = optimizer.param_groups[0]["lr"]
            scheduler.step()
            step += 1
            metric_record: dict[str, float | int] = {
                "step": step,
                "loss": accumulated_loss / gradient_accumulation_steps,
                "learning_rate": scheduled_learning_rate,
            }
            if (
                validation_path is not None
                and validation_every > 0
                and (step % validation_every == 0 or step == max_steps)
            ):
                metric_record["validation_loss"] = validation_loss(
                    model,
                    validation_path,
                    tokenizer_path,
                    max_sequence_length,
                    pad_id,
                    separator_id,
                    mask_id,
                    special_ids,
                    selected_device,
                )
            metrics.write(
                json.dumps(metric_record)
                + "\n"
            )
            metrics.flush()
            if step % save_every == 0 or step == max_steps:
                save_checkpoint(
                    output_dir / f"checkpoint-{step}.pt",
                    model,
                    optimizer,
                    scheduler,
                    step,
                    config,
                    tokenizer_path,
                    seed,
                    scaler,
                    batches_seen,
                    batch_size,
                    gradient_accumulation_steps,
                    max_sequence_length,
                    data_path,
                    max_steps,
                    learning_rate,
                    warmup_ratio,
                    weight_decay,
                    data_sha256,
                )
    if resume_from is not None and step >= max_steps:
        if resume_from.is_file():
            return resume_from
    return output_dir / f"checkpoint-{step}.pt"


def save_checkpoint(
    path: Path,
    model: PrismForMaskedLM,
    optimizer: torch.optim.Optimizer,
    scheduler: torch.optim.lr_scheduler.LRScheduler,
    step: int,
    config: ModelConfig,
    tokenizer_path: Path,
    seed: int,
    scaler: torch.amp.GradScaler | None = None,
    batches_seen: int = 0,
    batch_size: int = 1,
    gradient_accumulation_steps: int = 1,
    max_sequence_length: int = 512,
    data_path: Path | None = None,
    max_steps: int = 10_000,
    learning_rate: float = 5e-4,
    warmup_ratio: float = 0.05,
    weight_decay: float = 0.01,
    data_sha256: str | None = None,
    tokenizer_sha256: str | None = None,
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
            "model": model.state_dict(),
            "optimizer": optimizer.state_dict(),
            "scheduler": scheduler.state_dict(),
            "step": step,
            "config": config.to_dict(),
            "tokenizer_path": str(tokenizer_path),
            "seed": seed,
            "random_state": {
                "python": random.getstate(),
                "torch": torch.random.get_rng_state().cpu(),
                "cuda": (
                    torch.cuda.get_rng_state_all()
                    if torch.cuda.is_available()
                    else []
                ),
            },
            "scaler": scaler.state_dict() if scaler is not None else None,
            "batches_seen": batches_seen,
            "batch_size": batch_size,
            "gradient_accumulation_steps": gradient_accumulation_steps,
            "max_sequence_length": max_sequence_length,
            "data_path": str(data_path.resolve()) if data_path is not None else None,
            "data_sha256": data_sha256 if data_sha256 is not None else (
                sha256_file(data_path) if data_path is not None else None
            ),

            "max_steps": max_steps,
            "learning_rate": learning_rate,
            "warmup_ratio": warmup_ratio,
            "weight_decay": weight_decay,
            "tokenizer_sha256": (
                tokenizer_sha256
                if tokenizer_sha256 is not None
                else tokenizer_fingerprint(tokenizer_path)
            ),
    }
    file_descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=path.parent
    )
    os.close(file_descriptor)
    temporary_path = Path(temporary_name)
    try:
        torch.save(payload, temporary_path)
        with temporary_path.open("rb") as checkpoint_file:
            os.fsync(checkpoint_file.fileno())
        os.replace(temporary_path, path)
    finally:
        temporary_path.unlink(missing_ok=True)

