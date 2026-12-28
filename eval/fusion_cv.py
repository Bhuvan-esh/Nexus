"""Fusion-weight optimization with nested, word-grouped cross-validation (dev only).

Input: ``evaluations.pkl`` from ``eval/pipeline_eval.py`` (production evaluations
with step-9000 PRISM scores). The production weights file is never written;
experimental weights are saved to ``--out``.

Method (fixed before results were seen):

* search space: simplex step 0.05 over (P, L, F, X) x PRISM temperature
  {0.5, 1, 2, 4} x STAIR-only phonetic factor {0, 0.5, 1}; gating by P kept on;
* objective: macro top-1 (mean of in-lexicon and out-of-lexicon accuracy, as in
  the original tuner), then MRR, then smallest L1 distance to the current
  weights (prefer the incumbent when tied);
* generalization estimate: nested CV, 5 outer folds grouped by English word
  (repeated words never straddle folds), 3 seeds; each outer fold is tuned on
  the other four and scored on the held-out fold, next to the current weights;
* decision rule: adopt only if the nested-CV macro top-1 gain is >= 1.0 pp, its
  word-level bootstrap 95% CI lower bound is > 0, and micro top-1 does not drop.

Usage::

    python eval/fusion_cv.py --evaluations <dir>/evaluations.pkl --out <dir>
"""

from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import math
import pickle
import random
import sys
import time
import unicodedata
from dataclasses import replace
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.pipeline.postprocessor.fusion import CandidateFusion, FusionWeights  # noqa: E402

FEATURES = ("P", "L", "F", "X")
TEMPERATURES = (0.5, 1.0, 2.0, 4.0)
FACTORS = (0.0, 0.5, 1.0)
STEP = 0.05
MIN_GAIN = 0.01


def canonical(t: str) -> str:
    return " ".join(unicodedata.normalize("NFC", t).replace("‌", "").replace("‍", "").split())


def simplex(step: float) -> np.ndarray:
    units = int(round(1 / step))
    return np.array([c for c in itertools.product(range(units + 1), repeat=4) if sum(c) == units], dtype=float) / units


def tables(rows, temperature, factor):
    """Per example: feature matrix [n, 4], tie-break columns, gold index (-1 if absent)."""
    probe = FusionWeights(alpha_phonetic=1, beta_stair=1, gamma_prism=1, delta_frequency=1,
                          prism_temperature=temperature, stair_only_phonetic_factor=factor)
    out = []
    for row in rows:
        fused = CandidateFusion.fuse(row["evaluation"], probe)
        gold = canonical(row["example"]["kannada"])
        texts = [canonical(c["text"]) for c in fused]
        matrix = np.array([[c["features"][k] for k in FEATURES] for c in fused]) if fused else np.zeros((1, 4))
        out.append((matrix, texts.index(gold) if gold in texts else -1))
    return out


def ranks(table, weights):
    """Gold rank per example for every weight vector: [examples, n_weights] (0 = not in pool)."""
    result = np.zeros((len(table), len(weights)), dtype=int)
    for e, (matrix, gold) in enumerate(table):
        if gold < 0:
            continue
        # Runtime rounds the score to 6 decimals and breaks ties by L then P.
        scores = np.round(matrix @ weights.T, 6) + 1e-8 * matrix[:, [1]] + 1e-10 * matrix[:, [0]]
        result[e] = 1 + (scores > scores[gold]).sum(axis=0)
    return result


def objective(rank_matrix, in_lex, idx):
    sub = rank_matrix[idx]
    flags = in_lex[idx]
    top1 = sub == 1
    groups = [top1[flags == f].mean(axis=0) for f in (True, False) if (flags == f).any()]
    macro = sum(groups) / len(groups)
    rr = np.where(sub > 0, 1.0 / np.maximum(sub, 1), 0.0).mean(axis=0)
    return macro, rr, top1.mean(axis=0)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--evaluations", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--seeds", type=int, default=3)
    ap.add_argument("--folds", type=int, default=5)
    args = ap.parse_args()
    started = time.perf_counter()
    rows = pickle.loads(args.evaluations.read_bytes())
    current = FusionWeights.load()
    cur_vec = np.array([current.alpha_phonetic, current.beta_stair, current.delta_frequency, current.gamma_prism])
    cur_vec = cur_vec / cur_vec.sum()
    grid = simplex(STEP)
    in_lex = np.array([bool(r["example"].get("in_attested_lexicon")) for r in rows])
    words = [r["example"]["english"].lower() for r in rows]

    # Precompute ranks for every (temperature, factor, weight vector).
    configs = [(t, f) for t in TEMPERATURES for f in FACTORS]
    all_ranks = {cfg: ranks(tables(rows, *cfg), grid) for cfg in configs}
    cur_table = tables(rows, current.prism_temperature, current.stair_only_phonetic_factor)
    cur_ranks = ranks(cur_table, cur_vec[None, :])[:, 0]
    noprism_vec = cur_vec.copy(); noprism_vec[3] = 0; noprism_vec /= noprism_vec.sum()
    noprism_ranks = ranks(cur_table, noprism_vec[None, :])[:, 0]

    def select(idx):
        best = None
        for cfg in configs:
            macro, rr, _ = objective(all_ranks[cfg], in_lex, idx)
            dist = np.abs(grid - cur_vec).sum(axis=1)
            for j in range(len(grid)):
                key = (round(float(macro[j]), 6), round(float(rr[j]), 6), -round(float(dist[j]), 6))
                if best is None or key > best[0]:
                    best = (key, cfg, j)
        return best

    # Nested CV.
    unique_words = sorted(set(words))
    outer = []
    per_example_tuned = {s: np.zeros(len(rows), dtype=int) for s in range(args.seeds)}
    for seed in range(args.seeds):
        order = unique_words[:]
        random.Random(seed).shuffle(order)
        fold_of_word = {w: i % args.folds for i, w in enumerate(order)}
        folds = np.array([fold_of_word[w] for w in words])
        for k in range(args.folds):
            train_idx, test_idx = np.where(folds != k)[0], np.where(folds == k)[0]
            key, cfg, j = select(train_idx)
            per_example_tuned[seed][test_idx] = all_ranks[cfg][test_idx, j]
            outer.append({"seed": seed, "fold": k, "n_test": int(len(test_idx)), "temperature": cfg[0], "factor": cfg[1],
                          "weights": dict(zip(FEATURES, map(float, grid[j]))), "inner_macro": key[0]})

    def summarize(rank_vector):
        top1 = rank_vector == 1
        g = [top1[in_lex == f].mean() for f in (True, False)]
        return {"top1": round(float(top1.mean()), 4), "macro_top1": round(float(sum(g) / 2), 4),
                "top1_in_lexicon": round(float(g[0]), 4), "top1_out_of_lexicon": round(float(g[1]), 4),
                "mrr": round(float(np.where(rank_vector > 0, 1.0 / np.maximum(rank_vector, 1), 0).mean()), 4)}

    cv = {f"seed{s}": summarize(per_example_tuned[s]) for s in range(args.seeds)}
    tuned_macro = np.mean([cv[k]["macro_top1"] for k in cv])
    tuned_micro = np.mean([cv[k]["top1"] for k in cv])
    base = summarize(cur_ranks)
    # Word-level paired bootstrap of the macro gain (averaged over seeds).
    gain_per_example = np.mean([(per_example_tuned[s] == 1).astype(float) for s in range(args.seeds)], axis=0) - (cur_ranks == 1)
    by_word = {}
    for i, w in enumerate(words):
        by_word.setdefault(w, []).append(i)
    keys = sorted(by_word)
    rng = random.Random(13)
    boot_macro, boot_micro = [], []
    for _ in range(5000):
        idx = np.array([i for w in (rng.choice(keys) for _ in keys) for i in by_word[w]])
        lex = in_lex[idx]
        g = gain_per_example[idx]
        boot_micro.append(g.mean())
        boot_macro.append(np.mean([g[lex == f].mean() for f in (True, False) if (lex == f).any()]))
    boot_macro.sort(); boot_micro.sort()
    macro_gain = float(tuned_macro - base["macro_top1"])
    micro_gain = float(tuned_micro - base["top1"])
    ci = [round(boot_macro[124], 4), round(boot_macro[4874], 4)]
    adopt = macro_gain >= MIN_GAIN and ci[0] > 0 and micro_gain >= 0

    # Full-dev selection (the experimental weights).
    key, cfg, j = select(np.arange(len(rows)))
    vec = grid[j]
    experimental = replace(current, alpha_phonetic=float(vec[0]), beta_stair=float(vec[1]), delta_frequency=float(vec[2]),
                           gamma_prism=float(vec[3]), prism_temperature=cfg[0], stair_only_phonetic_factor=cfg[1])
    # Confidence temperature by gold NLL (does not change ranking).
    best_t, best_nll = experimental.confidence_temperature, math.inf
    for t in (0.02, 0.03, 0.05, 0.075, 0.1, 0.15, 0.2, 0.3):
        w = replace(experimental, confidence_temperature=t)
        nll, n = 0.0, 0
        for row in rows:
            fused = CandidateFusion.fuse(row["evaluation"], w)
            texts = [canonical(c["text"]) for c in fused]
            gold = canonical(row["example"]["kannada"])
            if gold in texts:
                nll -= math.log(max(1e-9, fused[texts.index(gold)]["confidence"])); n += 1
        if nll / max(1, n) < best_nll:
            best_t, best_nll = t, nll / max(1, n)
    experimental = replace(experimental, confidence_temperature=best_t)

    # Exact runtime check of experimental vs current weights on full dev.
    def runtime_ranks(weights, use_prism=True):
        out = []
        for row in rows:
            texts = [canonical(c["text"]) for c in CandidateFusion.fuse(row["evaluation"], weights, use_prism=use_prism)]
            gold = canonical(row["example"]["kannada"])
            out.append(texts.index(gold) + 1 if gold in texts else 0)
        return np.array(out)
    exp_runtime = summarize(runtime_ranks(experimental))
    cur_runtime = summarize(runtime_ranks(current))
    corrections = int(((runtime_ranks(experimental) == 1) & (runtime_ranks(current) != 1)).sum())
    regressions = int(((runtime_ranks(experimental) != 1) & (runtime_ranks(current) == 1)).sum())

    ev_sha = hashlib.sha256(args.evaluations.read_bytes()).hexdigest()
    dev_sha = hashlib.sha256((ROOT / "eval/data/translit_dev.jsonl").read_bytes()).hexdigest()
    prism_model = next((r["evaluation"].prism_method for r in rows if r["evaluation"].prism_method), None)
    payload = {
        **{k: v for k, v in experimental.to_dict().items() if k != "provenance"},
        "provenance": {
            "status": "EXPERIMENTAL - tuned on dev split (step-9000 PRISM); not the production default",
            "tool": "eval/fusion_cv.py", "evaluations_sha256": ev_sha, "dev_file": "eval/data/translit_dev.jsonl",
            "dev_sha256": dev_sha, "dev_examples": len(rows), "prism_scoring_method": prism_model,
            "prism": {"checkpoint": "/home/s-md-naqeeb/Desktop/PRISM/artifacts/prism-s-v1/best.pt", "checkpoint_step": 9000,
                      "checkpoint_sha256": "d53df1b079a91de657649fb76a3f4afd6bde4252596f1a474c691f7172bb8f62",
                      "tokenizer_sha256": "2a01311ad06fdf15b31e3d67fa4170e0ef47381b0fcf741d6ab799a60a992f56"},
            "method": {"grid_step": STEP, "temperatures": TEMPERATURES, "factors": FACTORS, "gate_by_phonetic": True,
                       "objective": "macro top-1, then MRR, then L1 distance to current weights",
                       "confidence_temperature": "gold NLL on dev"},
            "tuned_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        },
    }
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "experimental_weights_step9000.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    report = {
        "decision_rule": f"adopt iff nested-CV macro gain >= {MIN_GAIN}, bootstrap 95% CI lower bound > 0, micro top-1 not lower",
        "current_weights_full_dev": base, "current_weights_no_prism_full_dev": summarize(noprism_ranks),
        "nested_cv_tuned": {"per_seed": cv, "mean_macro_top1": round(float(tuned_macro), 4), "mean_top1": round(float(tuned_micro), 4)},
        "nested_cv_gain_vs_current": {"macro_top1": round(macro_gain, 4), "top1": round(micro_gain, 4),
                                      "macro_gain_bootstrap95_by_word": ci,
                                      "micro_gain_bootstrap95_by_word": [round(boot_micro[124], 4), round(boot_micro[4874], 4)]},
        "adopt": bool(adopt),
        "experimental_full_dev_runtime": exp_runtime, "current_full_dev_runtime": cur_runtime,
        "experimental_vs_current_full_dev": {"corrections": corrections, "regressions": regressions,
                                             "note": "in-sample (weights fitted on all dev); optimistic by construction"},
        "experimental_weights": {k: v for k, v in payload.items() if k != "provenance"},
        "outer_folds": outer, "seconds": round(time.perf_counter() - started, 1),
    }
    (args.out / "cv_results.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "outer_folds"}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
