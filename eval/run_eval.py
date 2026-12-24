#!/usr/bin/env python3
"""Honest English -> Kannada transliteration evaluation.

Metrics are computed against the manually authored references in
``eval/dataset.json``:

* **Exact match**: NFC-normalized output equals the NFC-normalized reference.
* **Near match**: character error rate (CER) <= ``--near-threshold``.
* **CER**: Levenshtein distance divided by reference length, measured in
  Unicode code points.  Kannada aksharas span multiple code points, so CER is a
  relative diagnostic, not a linguistically perfect distance.

Results are split into:

* ``lexicon``: every word in the item is covered by the curated 13-word
  exception lexicon.
* ``held_out``: at least one word is outside that lexicon.
* ``overall``: all items.

Run from the repository root:

    python eval/run_eval.py

The script writes ``eval/results.json`` and prints a summary.  It never edits
the engine or the dataset.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from src.candidate_generator import CURATED_LEXICON  # noqa: E402
from src.transliteration import transliterate  # noqa: E402

WORD_RE = re.compile(r"[A-Za-z][A-Za-z']*")


def nfc(text: str) -> str:
    return unicodedata.normalize("NFC", text)


def levenshtein(left: str, right: str) -> int:
    """Code-point Levenshtein distance with a two-row dynamic program."""
    if left == right:
        return 0
    if not left:
        return len(right)
    if not right:
        return len(left)
    if len(left) < len(right):
        left, right = right, left
    previous = list(range(len(right) + 1))
    for i, left_char in enumerate(left, start=1):
        current = [i]
        for j, right_char in enumerate(right, start=1):
            insert = current[j - 1] + 1
            delete = previous[j] + 1
            substitute = previous[j - 1] + (left_char != right_char)
            current.append(min(insert, delete, substitute))
        previous = current
    return previous[-1]


def character_error_rate(reference: str, hypothesis: str) -> float:
    if not reference:
        return 0.0 if not hypothesis else 1.0
    return levenshtein(reference, hypothesis) / len(reference)


def is_lexicon_covered(source: str) -> bool:
    words = WORD_RE.findall(source)
    return bool(words) and all(word.lower() in CURATED_LEXICON for word in words)


def pronunciation_sources(events: list[dict[str, Any]]) -> list[str]:
    return [
        event.get("pronunciation_source") or "none"
        for event in events
        if event.get("type") == "token" and event.get("source", "").strip()
        and WORD_RE.fullmatch(event.get("source", ""))
    ]


def _nexus_transliterate(text: str) -> dict[str, Any]:
    """Full NEXUS product pipeline (phonetic + PRISM + STAIR + fusion)."""
    from app.pipeline.orchestrator import orchestrator

    response = orchestrator.process(text)
    return {
        "output": response.primary_output,
        "events": [{"type": "token", "pronunciation_source": w.pronunciation.get("source")} for w in response.words],
        "summary": {"low_confidence": sum(1 for w in response.words if w.confidence_tier.value == "low")},
        "total_ms": response.latency_ms,
        "engines": response.engines,
    }


ENGINE = "nexus"


def evaluate_item(item: dict[str, Any], near_threshold: float) -> dict[str, Any]:
    result = _nexus_transliterate(item["source"]) if ENGINE == "nexus" else transliterate(item["source"])
    events = result.get("events", [])
    output = nfc(result.get("output", ""))
    reference = nfc(item["reference"])
    distance = levenshtein(reference, output)
    cer = character_error_rate(reference, output)

    return {
        "id": item["id"],
        "source": item["source"],
        "reference": reference,
        "output": output,
        "category": item.get("category", "uncategorized"),
        "lexicon_covered": is_lexicon_covered(item["source"]),
        "exact": output == reference,
        "near": cer <= near_threshold,
        "cer": round(cer, 4),
        "edit_distance": distance,
        "pronunciation_sources": pronunciation_sources(events),
        "low_confidence_tokens": result.get("summary", {}).get("low_confidence", 0),
        "total_ms": result.get("total_ms", 0),
    }


def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
    count = len(rows)
    if count == 0:
        return {
            "count": 0,
            "exact": 0,
            "exact_rate": 0.0,
            "near": 0,
            "near_rate": 0.0,
            "mean_cer": 0.0,
        }
    exact = sum(1 for row in rows if row["exact"])
    near = sum(1 for row in rows if row["near"])
    mean_cer = sum(row["cer"] for row in rows) / count
    return {
        "count": count,
        "exact": exact,
        "exact_rate": round(exact / count, 4),
        "near": near,
        "near_rate": round(near / count, 4),
        "mean_cer": round(mean_cer, 4),
    }


def format_metric(label: str, summary: dict[str, Any]) -> str:
    return (
        f"{label:<22} n={summary['count']:>3}  "
        f"exact={summary['exact']:>3} ({summary['exact_rate'] * 100:5.1f}%)  "
        f"near={summary['near']:>3} ({summary['near_rate'] * 100:5.1f}%)  "
        f"mean CER={summary['mean_cer']:.3f}"
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--dataset",
        type=Path,
        default=Path(__file__).with_name("dataset.json"),
        help="Path to the evaluation dataset (default: eval/dataset.json)",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path(__file__).with_name("results.json"),
        help="Where to write machine-readable results (default: eval/results.json)",
    )
    parser.add_argument(
        "--near-threshold",
        type=float,
        default=0.15,
        help="CER threshold for a near match (default: 0.15)",
    )
    parser.add_argument(
        "--quiet",
        action="store_true",
        help="Only print the aggregate summary, not the failure list.",
    )
    parser.add_argument(
        "--engine",
        choices=("nexus", "legacy"),
        default="nexus",
        help="nexus = full product pipeline (app/); legacy = the src/ phonetic-only CLI pipeline",
    )
    args = parser.parse_args()
    global ENGINE
    ENGINE = args.engine

    dataset = json.loads(args.dataset.read_text(encoding="utf-8"))
    items = dataset["items"]

    rows = [evaluate_item(item, args.near_threshold) for item in items]

    overall = summarize(rows)
    lexicon_rows = [row for row in rows if row["lexicon_covered"]]
    held_out_rows = [row for row in rows if not row["lexicon_covered"]]

    by_category: dict[str, dict[str, Any]] = {}
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        grouped[row["category"]].append(row)
    for category in sorted(grouped):
        by_category[category] = summarize(grouped[category])

    provenance = Counter(
        source for row in rows for source in row["pronunciation_sources"]
    )

    results = {
        "dataset": str(args.dataset),
        "engine": args.engine,
        "dataset_version": dataset.get("version"),
        "near_threshold": args.near_threshold,
        "overall": overall,
        "lexicon_covered": summarize(lexicon_rows),
        "held_out_oov": summarize(held_out_rows),
        "by_category": by_category,
        "pronunciation_sources": dict(sorted(provenance.items())),
        "items": rows,
    }
    args.output.write_text(
        json.dumps(results, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    print("English -> Kannada transliteration evaluation")
    print(f"dataset: {args.dataset}  ({len(rows)} items)")
    print()
    print(format_metric("Overall", overall))
    print(format_metric("Lexicon-covered", results["lexicon_covered"]))
    print(format_metric("Held-out (non-lexicon)", results["held_out_oov"]))
    print()
    print("By category:")
    for category, summary in by_category.items():
        print("  " + format_metric(category, summary))
    print()
    print("Pronunciation provenance (word tokens):")
    for source, count in sorted(provenance.items()):
        print(f"  {source:<12} {count}")
    print()
    print(f"Machine-readable results: {args.output}")

    failures = [row for row in rows if not row["exact"]]
    if failures and not args.quiet:
        print()
        print(f"Exact-match failures ({len(failures)}):")
        for row in failures:
            sources = ",".join(row["pronunciation_sources"]) or "-"
            print(
                f"  {row['source']:<18} "
                f"ref={row['reference']:<20} "
                f"out={row['output']:<20} "
                f"CER={row['cer']:.3f} src={sources}"
            )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
