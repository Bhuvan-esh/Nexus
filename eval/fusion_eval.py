"""Evaluate and tune NEXUS candidate fusion on labelled English->Kannada data.

Datasets are JSONL files from ``eval/build_transliteration_sets.py`` (fields
``english``, ``kannada``, ``left_context``, ``right_context``) or the
team-authored ``eval/dataset.json`` (``source``/``reference``; no context,
single words only are used here).

For every example the engine outputs are computed once and cached:
phonetic candidates, STAIR retrievals and PRISM scores of the candidate pool
in the example's Kannada context. Fusion configurations are then cheap to
compare. Four systems are evaluated, each with weights tuned on the dev split
only:

* ``phonetic``        -- Engine 1 alone (its own ranking)
* ``phonetic+prism``  -- Engines 1 + 2
* ``phonetic+stair``  -- Engines 1 + 3
* ``combined``        -- all three

Metrics: top-1 accuracy, top-3/top-5 accuracy, MRR (reciprocal rank 0 when
the gold spelling is not among the candidates) and oracle coverage (gold
present in the candidate pool at all). Spellings are compared after NFC and
removal of ZWJ/ZWNJ, which do not change the rendered word.

Usage::

    python eval/fusion_eval.py tune      # tune on dev, write app/core/fusion_weights.json
    python eval/fusion_eval.py report    # evaluate tuned systems on test
"""

from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import math
import pickle
import sys
import time
import unicodedata
from dataclasses import replace
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.pipeline.postprocessor.fusion import CandidateFusion, FusionWeights  # noqa: E402
from app.pipeline.structural_intelligence.coordinator import TriBranchCoordinator  # noqa: E402

DATA = ROOT / "eval" / "data"
RESULTS = ROOT / "eval" / "results"
CACHE = ROOT / "eval" / ".cache"
WEIGHTS_FILE = ROOT / "app" / "core" / "fusion_weights.json"
SYSTEMS = {
    "phonetic": dict(use_stair=False, use_prism=False),
    "phonetic+prism": dict(use_stair=False, use_prism=True),
    "phonetic+stair": dict(use_stair=True, use_prism=False),
    "combined": dict(use_stair=True, use_prism=True),
}


def canonical(text: str) -> str:
    text = unicodedata.normalize("NFC", text).replace("‌", "").replace("‍", "")
    return " ".join(text.split())


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_examples(path: Path) -> List[Dict[str, Any]]:
    if path.suffix == ".jsonl":
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    data = json.loads(path.read_text(encoding="utf-8"))
    rows = []
    for item in data["items"]:
        if " " in item["source"].strip():
            continue  # phrases are evaluated end-to-end by eval/run_eval.py
        rows.append({"id": item["id"], "english": item["source"], "kannada": item["reference"],
                     "left_context": "", "right_context": "", "category": item.get("category")})
    return rows


def compute_evaluations(path: Path, coordinator: TriBranchCoordinator, use_context: bool = True) -> List[Dict[str, Any]]:
    """Run the engines once per example (cached on disk, keyed by data + model identity)."""
    prism_status = coordinator.prism.status()
    key_material = json.dumps(
        {
            "data": sha256(path),
            "context": use_context,
            "prism": prism_status.get("model", {}).get("checkpoint_step"),
            "prism_ckpt": prism_status.get("checkpoint"),
            "prism_sha": prism_status.get("model", {}).get("tokenizer_sha256"),
            "prism_mtime": Path(prism_status["checkpoint"]).stat().st_mtime if prism_status.get("available") else None,
            "stair": coordinator.retriever.stats(),
            "method": prism_status.get("scoring_method"),
        },
        sort_keys=True,
    )
    cache_file = CACHE / f"{path.stem}-{hashlib.sha1(key_material.encode()).hexdigest()[:16]}.pkl"
    if cache_file.is_file():
        return pickle.loads(cache_file.read_bytes())
    rows = []
    started = time.perf_counter()
    for example in load_examples(path):
        evaluation = coordinator.candidates(example["english"])
        left = example.get("left_context", "") if use_context else ""
        right = example.get("right_context", "") if use_context else ""
        evaluation = coordinator.score_context(evaluation, left, right)
        rows.append({"example": example, "evaluation": evaluation})
    elapsed = time.perf_counter() - started
    CACHE.mkdir(parents=True, exist_ok=True)
    cache_file.write_bytes(pickle.dumps(rows))
    print(f"computed {len(rows)} evaluations for {path.name} in {elapsed:.1f}s ({1000 * elapsed / max(1, len(rows)):.1f} ms/example)")
    return rows


def evaluate(rows: List[Dict[str, Any]], weights: FusionWeights, system: str) -> Dict[str, Any]:
    flags = SYSTEMS[system]
    hits1 = hits3 = hits5 = covered = 0
    reciprocal = 0.0
    nll = 0.0
    per_example = []
    for row in rows:
        gold = canonical(row["example"]["kannada"])
        fused = CandidateFusion.fuse(row["evaluation"], weights, **flags)
        ranking = [canonical(c["text"]) for c in fused]
        position = ranking.index(gold) + 1 if gold in ranking else None
        pool = {canonical(t) for t, _ in row["evaluation"].rule_candidates}
        if flags["use_stair"]:
            pool |= {canonical(r.canonical_kannada) for r in row["evaluation"].retrieval_candidates}
        covered += gold in pool
        if position:
            reciprocal += 1.0 / position
            hits1 += position == 1
            hits3 += position <= 3
            hits5 += position <= 5
            nll -= math.log(max(1e-9, fused[position - 1]["confidence"]))
        per_example.append({"id": row["example"].get("id"), "english": row["example"]["english"], "gold": gold,
                            "predicted": ranking[0] if ranking else None, "rank": position,
                            "in_lexicon": row["example"].get("in_attested_lexicon")})
    n = max(1, len(rows))
    groups = {}
    for item in per_example:
        if item["in_lexicon"] is not None:
            groups.setdefault(item["in_lexicon"], []).append(item["rank"] == 1)
    macro = (sum(sum(v) / len(v) for v in groups.values()) / len(groups)) if len(groups) == 2 else None
    return {
        "examples": len(rows),
        "top1": hits1 / n,
        "macro_top1": macro,
        "top3": hits3 / n,
        "top5": hits5 / n,
        "mrr": reciprocal / n,
        "oracle_coverage": covered / n,
        "gold_nll": nll / max(1, sum(1 for e in per_example if e["rank"])),
        "per_example": per_example,
    }


FEATURES = ("P", "L", "F", "X")
SYSTEM_FEATURES = {
    "phonetic": ("P",),
    "phonetic+prism": ("P", "X"),
    "phonetic+stair": ("P", "L", "F"),
    "combined": ("P", "L", "F", "X"),
}


def _simplex(dimensions: int, step: float) -> "np.ndarray":
    import numpy as np

    units = int(round(1 / step))
    points = [c for c in itertools.product(range(units + 1), repeat=dimensions) if sum(c) == units]
    return np.array(points, dtype=float) / units


def _feature_tables(rows, system, temperature, factor):
    """Per example: (feature matrix [n, 4], tie-break keys, gold index or -1)."""
    import numpy as np

    flags = SYSTEMS[system]
    probe = FusionWeights(alpha_phonetic=1, beta_stair=1, gamma_prism=1, delta_frequency=1,
                          prism_temperature=temperature, stair_only_phonetic_factor=factor)
    tables = []
    for row in rows:
        fused = CandidateFusion.fuse(row["evaluation"], probe, **flags)
        gold = canonical(row["example"]["kannada"])
        if not fused:
            tables.append((np.zeros((1, 4)), -1))
            continue
        matrix = np.array([[c["features"][k] for k in FEATURES] for c in fused])
        texts = [canonical(c["text"]) for c in fused]
        tables.append((matrix, texts.index(gold) if gold in texts else -1))
    return tables


def tune(rows: List[Dict[str, Any]], system: str, base: FusionWeights, step: float = 0.05) -> tuple[FusionWeights, Dict[str, Any]]:
    """Grid search over the weight simplex of the system's features (dev data only)."""
    import numpy as np

    flags = SYSTEMS[system]
    used = SYSTEM_FEATURES[system]
    simplex = _simplex(len(used), step)
    weights_full = np.zeros((len(simplex), 4))
    for column, name in enumerate(used):
        weights_full[:, FEATURES.index(name)] = simplex[:, column]
    # Macro objective: words inside and outside STAIR's lexicon count equally,
    # so the weights are not tuned only for words STAIR already knows.
    groups = [r["example"].get("in_attested_lexicon", True) for r in rows]
    group_weight = {flag: (0.5 / groups.count(flag) if groups.count(flag) else 0.0) for flag in (True, False)}
    if not all(group_weight.values()):
        group_weight = {True: 1.0, False: 1.0}
    temperatures = [0.25, 0.5, 1.0, 2.0, 4.0] if flags["use_prism"] else [1.0]
    factors = [0.0, 0.5, 0.8, 1.0] if flags["use_stair"] else [base.stair_only_phonetic_factor]
    best = None
    for temperature in temperatures:
        for factor in factors:
            tables = _feature_tables(rows, system, temperature, factor)
            hits = np.zeros(len(simplex))
            reciprocal = np.zeros(len(simplex))
            for (matrix, gold), row in zip(tables, rows):
                if gold < 0:
                    continue
                weight = group_weight[row["example"].get("in_attested_lexicon", True)]
                # Tie-break like CandidateFusion: score, then L, then P.
                scores = matrix @ weights_full.T + 1e-7 * matrix[:, [1]] + 1e-9 * matrix[:, [0]]
                gold_scores = scores[gold]
                rank = 1 + (scores > gold_scores).sum(axis=0)
                hits += weight * (rank == 1)
                reciprocal += weight * (1.0 / rank)
            for index in range(len(simplex)):
                # Prefer accuracy, then MRR, then a larger phonetic weight (simpler model).
                objective = (round(float(hits[index]), 6), round(float(reciprocal[index]), 6), float(weights_full[index, 0]))
                if best is None or objective > best[0]:
                    best = (objective, temperature, factor, weights_full[index].copy())
    assert best is not None
    _, temperature, factor, vector = best
    weights = replace(
        base,
        alpha_phonetic=round(float(vector[0]), 4), beta_stair=round(float(vector[1]), 4),
        delta_frequency=round(float(vector[2]), 4), gamma_prism=round(float(vector[3]), 4),
        prism_temperature=temperature, stair_only_phonetic_factor=factor,
    )
    # Fit the confidence temperature by gold negative log-likelihood on dev.
    best_t, best_nll = weights.confidence_temperature, math.inf
    for t in [0.02, 0.03, 0.05, 0.075, 0.1, 0.15, 0.2, 0.3, 0.5]:
        metrics = evaluate(rows, replace(weights, confidence_temperature=t), system)
        if metrics["gold_nll"] < best_nll:
            best_t, best_nll = t, metrics["gold_nll"]
    weights = replace(weights, confidence_temperature=best_t)
    return weights, evaluate(rows, weights, system)


def summarize(metrics: Dict[str, Any]) -> Dict[str, Any]:
    return {k: (round(v, 4) if isinstance(v, float) else v) for k, v in metrics.items() if k != "per_example"}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=("tune", "report"))
    parser.add_argument("--dev", type=Path, default=DATA / "translit_dev.jsonl")
    parser.add_argument("--test", type=Path, default=DATA / "translit_test.jsonl")
    parser.add_argument("--gold", type=Path, default=ROOT / "eval" / "dataset.json")
    args = parser.parse_args()
    coordinator = TriBranchCoordinator()
    status = coordinator.prism.status()
    print("PRISM:", "available" if status["available"] else f"UNAVAILABLE ({status.get('reason')})")

    if args.command == "tune":
        dev = compute_evaluations(args.dev, coordinator)
        tuned: Dict[str, Any] = {}
        for system in SYSTEMS:
            weights, metrics = tune(dev, system, FusionWeights())
            tuned[system] = {"weights": {k: v for k, v in weights.to_dict().items() if k != "provenance"}, "dev": summarize(metrics)}
            print(f"{system:16s} dev top1={metrics['top1']:.3f} macro={metrics['macro_top1']:.3f} mrr={metrics['mrr']:.3f} "
                  f"P={weights.alpha_phonetic} L={weights.beta_stair} F={weights.delta_frequency} X={weights.gamma_prism} "
                  f"T={weights.prism_temperature} factor={weights.stair_only_phonetic_factor} conf_T={weights.confidence_temperature}")
        combined = tuned["combined"]["weights"]
        payload = {
            **combined,
            "provenance": {
                "status": "tuned on dev split",
                "tool": "eval/fusion_eval.py tune",
                "dev_file": str(args.dev.relative_to(ROOT)),
                "dev_sha256": sha256(args.dev),
                "dev_examples": len(dev),
                "objective": "macro top-1 (mean of in-STAIR-lexicon and out-of-lexicon dev words), then MRR; confidence temperature by gold NLL",
                "prism": status.get("model"),
                "prism_scoring_method": status.get("scoring_method"),
                "tuned_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
                "all_systems": tuned,
            },
        }
        WEIGHTS_FILE.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"wrote {WEIGHTS_FILE.relative_to(ROOT)}")
        return

    weights_payload = json.loads(WEIGHTS_FILE.read_text(encoding="utf-8"))
    systems = weights_payload["provenance"]["all_systems"]
    report: Dict[str, Any] = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "prism": status.get("model"),
        "prism_available": status["available"],
        "weights_provenance": {k: v for k, v in weights_payload["provenance"].items() if k != "all_systems"},
        "datasets": {},
    }
    for label, path, use_context in (
        ("test_in_context", args.test, True),
        ("test_without_context", args.test, False),
        ("gold_team_words", args.gold, False),
    ):
        rows = compute_evaluations(path, coordinator, use_context=use_context)
        section: Dict[str, Any] = {"file": str(path.relative_to(ROOT)), "sha256": sha256(path), "examples": len(rows), "systems": {}}
        for system, info in systems.items():
            weights = FusionWeights(**info["weights"])
            metrics = evaluate(rows, weights, system)
            entry = {"all": summarize(metrics)}
            if rows and "in_attested_lexicon" in rows[0]["example"]:
                for flag in (True, False):
                    subset = [r for r in rows if r["example"]["in_attested_lexicon"] == flag]
                    if subset:
                        entry["word_in_stair_lexicon" if flag else "word_not_in_stair_lexicon"] = summarize(evaluate(subset, weights, system))
            if system == "combined":
                entry["errors_sample"] = [e for e in metrics["per_example"] if e["rank"] != 1][:40]
            section["systems"][system] = entry
            print(f"{label:22s} {system:16s} top1={metrics['top1']:.3f} top3={metrics['top3']:.3f} mrr={metrics['mrr']:.3f} coverage={metrics['oracle_coverage']:.3f}")
        report["datasets"][label] = section
    RESULTS.mkdir(parents=True, exist_ok=True)
    out = RESULTS / "fusion_report.json"
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
