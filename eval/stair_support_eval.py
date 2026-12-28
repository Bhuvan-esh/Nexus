"""Evaluate support-aware STAIR scoring (fusion ``stair_support_beta``), dev/train only.

Selection data: a fixed random sample of unique (English, Kannada) pairs from
``translit_train.jsonl`` with their real Kannada contexts, scored once by the
production engines (phonetic + STAIR + real PRISM). Because the attested lexicon
and the frequency lexicon were *built from the train split*, every train example
is scored **leave-one-out**: its own gloss attestation is removed from the
STAIR evidence (count - 1, total - 1, the lexicon keep rule re-applied) and its
own occurrence from the corpus frequency. Train words are then as unseen as
dev words for the lexicon.

Confirmation data: dev production evaluations (``eval/pipeline_eval.py``
``evaluations.pkl``), already held out (dev comes from the validation split).
Dev is used once, for confirmation; nothing is selected on dev.

Usage::

    python eval/stair_support_eval.py --out <dir> --dev-evaluations <evaluations.pkl> [--sample 3000]
"""

from __future__ import annotations

import argparse
import copy
import json
import math
import pickle
import random
import sys
import time
import unicodedata
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.pipeline.postprocessor.fusion import CandidateFusion, FusionWeights  # noqa: E402

BETAS = (0.0, 0.5, 1.0, 2.0, 3.0, 4.0, 6.0)
MODES = ("power", "linear")
ATTESTATION_SATURATION = 20
FREQUENCY_MIN = 3  # kannada_word_frequencies.tsv.gz keeps counts >= 3


def canonical(t: str) -> str:
    return " ".join(unicodedata.normalize("NFC", t).replace("‌", "").replace("‍", "").split())


def attested_confidence(count: int, total: int) -> float:
    share = count / max(1, total)
    support = min(1.0, math.log1p(count) / math.log1p(ATTESTATION_SATURATION))
    return round(min(0.95, 0.45 + 0.5 * share * support), 4)


def compute_train(sample: int, seed: int, cache_file: Path):
    if cache_file.is_file():
        return pickle.loads(cache_file.read_bytes())
    from app.pipeline.structural_intelligence.coordinator import TriBranchCoordinator

    rows = [json.loads(l) for l in (ROOT / "eval/data/translit_train.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    seen, unique = set(), []
    for r in rows:
        k = (r["english"].lower(), canonical(r["kannada"]))
        if k not in seen:
            seen.add(k)
            unique.append(r)
    chosen = random.Random(seed).sample(unique, min(sample, len(unique)))
    coordinator = TriBranchCoordinator()
    assert coordinator.prism.available, "real PRISM required"
    out = []
    started = time.perf_counter()
    for r in chosen:
        ev = coordinator.score_context(coordinator.candidates(r["english"]), r["left_context"], r["right_context"])
        out.append({"example": r, "evaluation": ev})
    print(f"computed {len(out)} train evaluations in {time.perf_counter() - started:.0f}s", flush=True)
    cache_file.write_bytes(pickle.dumps(out))
    return out


def leave_one_out(row, lexicon):
    """Copy of the evaluation with this example's own attestation and corpus occurrence removed."""
    ev = copy.copy(row["evaluation"])
    gold = canonical(row["example"]["kannada"])
    key = row["example"]["english_lower"]
    entry = lexicon.get(key)
    retrieved = []
    still_in_lexicon = False
    for item in ev.retrieval_candidates:
        item = copy.copy(item)
        if item.tier == "attested" and item.match == "exact" and entry:
            total = max(0, int(entry.get("total", 0)) - 1)
            count = item.evidence_count - (1 if canonical(item.canonical_kannada) == gold else 0)
            share = count / total if total else 0.0
            if count <= 0 or not (count >= 2 or share >= 0.5):
                continue  # this spelling would not have entered the lexicon without the example
            item.evidence_count, item.confidence = count, attested_confidence(count, total)
            still_in_lexicon = True
        retrieved.append(item)
    ev.retrieval_candidates = retrieved
    freqs = dict(ev.lexicon_frequencies)
    for text in list(freqs):
        if canonical(text) == gold and freqs[text]:
            freqs[text] = freqs[text] - 1 if freqs[text] - 1 >= FREQUENCY_MIN else 0
    ev.lexicon_frequencies = freqs
    return {"example": row["example"], "evaluation": ev, "in_lexicon": still_in_lexicon}


def score(rows, weights, in_lex_key):
    ranks = []
    for row in rows:
        texts = [canonical(c["text"]) for c in CandidateFusion.fuse(row["evaluation"], weights)]
        gold = canonical(row["example"]["kannada"])
        ranks.append(texts.index(gold) + 1 if gold in texts else 0)
    flags = [bool(r[in_lex_key] if in_lex_key in r else r["example"].get("in_attested_lexicon")) for r in rows]
    top1 = [x == 1 for x in ranks]
    groups = [[t for t, f in zip(top1, flags) if f is g] for g in (True, False)]
    groups = [g for g in groups if g]
    return ranks, {
        "examples": len(rows), "top1": round(sum(top1) / len(rows), 4),
        "top3": round(sum(0 < x <= 3 for x in ranks) / len(rows), 4),
        "mrr": round(sum(1 / x for x in ranks if x) / len(rows), 4),
        "macro_top1": round(sum(sum(g) / len(g) for g in groups) / len(groups), 4),
        "top1_in_lexicon": round(sum(groups[0]) / len(groups[0]), 4) if groups else None,
        "n_in_lexicon": sum(flags), "n_out_of_lexicon": len(flags) - sum(flags),
    }


def bootstrap_delta(rows, ranks_a, ranks_b, seed=13, n=2000):
    by_word = {}
    for i, r in enumerate(rows):
        by_word.setdefault(r["example"]["english"].lower(), []).append(i)
    words = sorted(by_word)
    rng = random.Random(seed)
    deltas = []
    for _ in range(n):
        idx = [i for w in (rng.choice(words) for _ in words) for i in by_word[w]]
        deltas.append(sum((ranks_b[i] == 1) - (ranks_a[i] == 1) for i in idx) / len(idx))
    deltas.sort()
    return [round(deltas[int(0.025 * n)], 4), round(deltas[int(0.975 * n)], 4)]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--dev-evaluations", type=Path, required=True)
    ap.add_argument("--sample", type=int, default=3000)
    ap.add_argument("--seed", type=int, default=13)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    base = FusionWeights.load()
    lexicon = json.loads((ROOT / "data/stair/attested_lexicon.json").read_text(encoding="utf-8"))["entries"]
    train = [leave_one_out(r, lexicon) for r in compute_train(args.sample, args.seed, args.out / "train_evaluations.pkl")]
    dev = pickle.loads(args.dev_evaluations.read_bytes())

    results = {"train_loo": {}, "dev": {}}
    base_train_ranks, base_train = score(train, base, "in_lexicon")
    base_dev_ranks, base_dev = score(dev, base, "in_attested_lexicon")
    grid = [(mode, beta, 0.0) for mode in MODES for beta in BETAS] + \
           [(mode, beta, 0.9) for mode in MODES for beta in (1.0, 2.0, 4.0)]
    for mode, beta, min_p in grid:
            w = replace(base, stair_support_beta=beta, stair_support_mode=mode, stair_support_min_p=min_p)
            name = f"{mode}_minp{min_p}_beta{beta}"
            ranks, metrics = score(train, w, "in_lexicon")
            metrics["corrections_vs_baseline"] = sum(a != 1 and b == 1 for a, b in zip(base_train_ranks, ranks))
            metrics["regressions_vs_baseline"] = sum(a == 1 and b != 1 for a, b in zip(base_train_ranks, ranks))
            metrics["top1_delta_bootstrap95"] = bootstrap_delta(train, base_train_ranks, ranks) if beta else [0.0, 0.0]
            results["train_loo"][name] = metrics
    # Selection on train-LOO only: macro top-1, then top-1, then smaller beta.
    best = max(results["train_loo"].items(), key=lambda kv: (kv[1]["macro_top1"], kv[1]["top1"], -float(kv[0].split("beta")[1])))
    best_name = best[0]
    mode, rest = best_name.split("_minp")
    min_p, beta = float(rest.split("_beta")[0]), float(rest.split("_beta")[1])
    selected = replace(base, stair_support_beta=beta, stair_support_mode=mode, stair_support_min_p=min_p)
    dev_ranks, dev_metrics = score(dev, selected, "in_attested_lexicon")
    dev_changes = []
    for row, a, b in zip(dev, base_dev_ranks, dev_ranks):
        if (a == 1) != (b == 1):
            dev_changes.append({"english": row["example"]["english"], "gold": canonical(row["example"]["kannada"]),
                                "outcome": "correction" if b == 1 else "regression"})
    train_delta = best[1]["top1"] - base_train["top1"]
    adopt = (beta > 0 and train_delta >= 0.003 and best[1]["macro_top1"] >= base_train["macro_top1"]
             and best[1]["top1_delta_bootstrap95"][0] >= 0
             and dev_metrics["top1"] >= base_dev["top1"] and dev_metrics["macro_top1"] >= base_dev["macro_top1"])
    report = {
        "selection_data": "train sample, unique pairs, leave-one-out STAIR/frequency evidence, real PRISM",
        "confirmation_data": "dev production evaluations (held out; used once)",
        "decision_rule": "select on train-LOO by macro top-1, top-1, smaller beta; adopt iff train-LOO top-1 gain >= 0.3 pp, "
                         "macro not lower, bootstrap 95% lower bound >= 0, and dev top-1 and macro not lower",
        "baseline_train_loo": base_train, "baseline_dev": base_dev,
        "grid_train_loo": results["train_loo"],
        "selected": {"mode": mode, "beta": beta, "min_p": min_p, "train_loo": best[1], "dev": dev_metrics, "dev_changes": dev_changes},
        "adopt": bool(adopt),
    }
    (args.out / "stair_support_results.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "grid_train_loo"}, ensure_ascii=False, indent=1))
    for name, m in results["train_loo"].items():
        print(f"{name:18s} top1={m['top1']:.4f} macro={m['macro_top1']:.4f} mrr={m['mrr']:.4f} +{m['corrections_vs_baseline']} -{m['regressions_vs_baseline']} ci={m['top1_delta_bootstrap95']}")


if __name__ == "__main__":
    main()
