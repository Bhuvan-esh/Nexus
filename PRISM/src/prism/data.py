from __future__ import annotations

import hashlib
import json
import sqlite3
import tempfile
import unicodedata
import re
from contextlib import closing
from pathlib import Path
from typing import Iterator, Sequence

import pyarrow.parquet as pq

TEXT_COLUMNS = ("text", "sentence", "content", "document")
KANNADA_RANGE = re.compile(r"[\u0C80-\u0CFF]")
HTML_TAG = re.compile(r"</?[A-Za-z][^>]*>")
CONTROL_CHARS = re.compile(r"[\x00-\x08\x0B\x0C\x0E-\x1F\x7F]")


def normalize_text(text: str) -> str:
    text = text.translate(str.maketrans("", "", "\ufeff\u200b\u00ad"))
    return " ".join(unicodedata.normalize("NFC", text).split())


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def filter_text_record(
    text: str,
    *,
    min_kannada_characters: int = 1,
    min_kannada_ratio: float = 0.0,
    min_length: int = 2,
) -> tuple[bool, str]:
    if not isinstance(text, str):
        return False, "non-string-record"
    if CONTROL_CHARS.search(text):
        return False, "control-characters"
    normalized = normalize_text(text)
    if len(normalized) < min_length:
        return False, "too-short"
    if CONTROL_CHARS.search(normalized):
        return False, "control-characters"
    if HTML_TAG.search(normalized):
        return False, "html"
    has_joiners = "\u200c" in normalized or "\u200d" in normalized
    if has_joiners and (
        normalized.startswith(("\u200c", "\u200d"))
        or normalized.endswith(("\u200c", "\u200d"))
    ):
        return False, "invalid-joiner-position"
    text_without_joiners = normalized.replace("\u200c", "").replace("\u200d", "")
    if not text_without_joiners.isprintable():
        return False, "non-printable"
    if any(token in normalized for token in ("[PAD]", "[UNK]", "[CLS]", "[SEP]", "[MASK]")):
        return False, "special-token-literal"
    kannada_characters = len(KANNADA_RANGE.findall(normalized))
    if kannada_characters < min_kannada_characters:
        return False, "no-kannada-script"
    if min_kannada_ratio > 0.0:
        script_ratio = kannada_characters / max(1, len(normalized))
        if script_ratio < min_kannada_ratio:
            return False, "insufficient-kannada-script"
    return True, normalized


def parquet_text_column(path: Path, requested: str | None = None) -> str:
    names = pq.ParquetFile(path).schema_arrow.names
    if requested:
        if requested not in names:
            raise ValueError(f"{path}: text column {requested!r} not found; columns: {names}")
        return requested
    matches = [name for name in TEXT_COLUMNS if name in names]
    if len(matches) == 1:
        return matches[0]
    if len(names) == 1:
        return names[0]
    raise ValueError(
        f"{path}: cannot determine text column from {names}; pass --text-column explicitly"
    )


def audit_parquet(paths: Sequence[Path], text_column: str | None = None) -> list[dict[str, int | str]]:
    reports = []
    for path in paths:
        parquet = pq.ParquetFile(path)
        column = parquet_text_column(path, text_column)
        rows = words = characters = 0
        for batch in parquet.iter_batches(columns=[column], batch_size=50_000):
            for value in batch.column(0).to_pylist():
                if isinstance(value, str) and value:
                    rows += 1
                    words += len(value.split())
                    characters += len(value)
        reports.append(
            {
                "path": str(path),
                "text_column": column,
                "rows": parquet.metadata.num_rows,
                "nonempty_documents": rows,
                "words": words,
                "characters": characters,
            }
        )
    return reports


def _split_for_text(text: str, seed: int, train: int, validation: int) -> str:
    digest = hashlib.sha256(f"{seed}:{text}".encode("utf-8")).digest()
    value = int.from_bytes(digest[:8], "big") % 100
    if value < train:
        return "train"
    if value < train + validation:
        return "validation"
    return "test"


def iter_parquet_round_robin(
    paths: Sequence[Path],
    text_column: str | None = None,
) -> Iterator[tuple[str, object]]:
    states: list[dict[str, object] | None] = []
    for path in paths:
        column = parquet_text_column(path, text_column)
        parquet = pq.ParquetFile(path)
        states.append(
            {
                "path": str(path),
                "batches": iter(
                    parquet.iter_batches(columns=[column], batch_size=50_000)
                ),
                "values": [],
                "index": 0,
            }
        )
    active = True
    while active:
        active = False
        for state_index, state in enumerate(states):
            if state is None:
                continue
            values = state["values"]
            index = int(state["index"])
            if index >= len(values):
                try:
                    batch = next(state["batches"])  # type: ignore[arg-type]
                    values = batch.column(0).to_pylist()
                    index = 0
                except StopIteration:
                    states[state_index] = None
                    continue
            if index < len(values):
                state["values"] = values
                state["index"] = index + 1
                yield str(state["path"]), values[index]
                active = True


def prepare_parquet(
    paths: Sequence[Path],
    output_dir: Path,
    text_column: str | None = None,
    train_percent: int = 90,
    validation_percent: int = 5,
    seed: int = 13,
) -> dict[str, int]:
    if train_percent <= 0 or validation_percent <= 0:
        raise ValueError("train and validation percentages must be positive")
    if train_percent + validation_percent >= 100:
        raise ValueError("train and validation percentages must sum to less than 100")
    output_dir.mkdir(parents=True, exist_ok=True)
    paths_by_split = {
        split: output_dir / f"{split}.txt" for split in ("train", "validation", "test")
    }
    counts = {split: 0 for split in paths_by_split}
    rejected: dict[str, int] = {}
    source_checksums: dict[str, str] = {}
    raw_records = 0
    with tempfile.TemporaryDirectory(dir=output_dir) as temporary_dir:
        temporary_root = Path(temporary_dir)
        temporary_splits = {
            split: temporary_root / f"{split}.txt" for split in paths_by_split
        }
        with closing(sqlite3.connect(temporary_root / "seen.sqlite3")) as seen:
            seen.execute("CREATE TABLE documents (digest TEXT PRIMARY KEY)")
            with (
                temporary_splits["train"].open("w", encoding="utf-8") as train_file,
                temporary_splits["validation"].open("w", encoding="utf-8") as validation_file,
                temporary_splits["test"].open("w", encoding="utf-8") as test_file,
            ):
                outputs = {
                    "train": train_file,
                    "validation": validation_file,
                    "test": test_file,
                }
                for path in paths:
                    digest = sha256_file(path)
                    source_checksums[str(path)] = digest
                for _source, value in iter_parquet_round_robin(paths, text_column):
                    raw_records += 1
                    if not isinstance(value, str):
                        rejected["non-string-record"] = rejected.get("non-string-record", 0) + 1
                        continue
                    if CONTROL_CHARS.search(value):
                        rejected["control-characters"] = rejected.get("control-characters", 0) + 1
                        continue
                    accepted, filtered_text = filter_text_record(value)
                    if not accepted:
                        rejected[filtered_text] = rejected.get(filtered_text, 0) + 1
                        continue
                    text = filtered_text
                    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
                    inserted = seen.execute(
                        "INSERT OR IGNORE INTO documents (digest) VALUES (?)",
                        (digest,),
                    ).rowcount
                    if not inserted:
                        rejected["exact-duplicate"] = rejected.get("exact-duplicate", 0) + 1
                        continue
                    split = _split_for_text(text, seed, train_percent, validation_percent)
                    outputs[split].write(text + "\n")
                    counts[split] += 1
                seen.commit()
        for split, temporary_path in temporary_splits.items():
            temporary_path.replace(paths_by_split[split])
    manifest = {
        "schema": "prism-corpus-v1",
        "seed": seed,
        "sources": source_checksums,
        "split_by": "document_content_sha256",
        "normalization": "NFC",
        "train_percent": train_percent,
        "validation_percent": validation_percent,
        "raw_records": raw_records,
        "counts": counts,
        "rejected": rejected,
        "near_duplicate_method": "not-implemented; exact deduplication only",
        "split_overlap_check": "not-run",
    }
    temporary_manifest = output_dir / "manifest.json.tmp"
    temporary_manifest.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    temporary_manifest.replace(output_dir / "manifest.json")
    return counts


def iter_text(path: Path) -> Iterator[str]:
    with path.open(encoding="utf-8") as source:
        for line in source:
            if CONTROL_CHARS.search(line):
                continue
            text = normalize_text(line)
            accepted, filtered = filter_text_record(text)
            if accepted:
                yield filtered


def pack_token_ids(
    texts: Iterator[str],
    tokenizer: object,
    sequence_length: int,
    separator_id: int,
    pad_id: int,
) -> Iterator[list[int]]:
    if sequence_length <= 0:
        raise ValueError("sequence_length must be positive")
    buffer: list[int] = []
    for text in texts:
        token_ids = tokenizer.encode(text, out_type=int)  # type: ignore[attr-defined]
        if not token_ids:
            continue
        if buffer:
            buffer.append(separator_id)
        start = 0
        while start < len(token_ids):
            available = sequence_length - len(buffer)
            take = min(available, len(token_ids) - start)
            buffer.extend(token_ids[start : start + take])
            start += take
            if len(buffer) == sequence_length:
                yield buffer
                buffer = []
    if buffer:
        buffer.extend([pad_id] * (sequence_length - len(buffer)))
        yield buffer

