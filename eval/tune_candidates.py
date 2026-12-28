"""Choose candidate-generation settings on the TRAIN split only (evaluation tool).

Compares phonetic-engine configurations on a fixed random sample of unique
(English, Kannada) train pairs:

* phonetic recall (all candidates and the PRISM-scored top-7);
* mean number of candidates (candidate-explosion guard);
* an out-of-lexicon proxy: fusion top-1 / MRR with STAIR's attested lexicon
  switched off (train words are all in that lexicon by construction) and
  PRISM disabled, using the current production fusion weights.

Dev and test data are never read. Usage::

    python eval/tune_candidates.py --out <dir> [--sample 3000]
"""

from __future__ import annotations

import argparse
import json
import random
import sys
import time
import unicodedata
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.pipeline.postprocessor.fusion import CandidateFusion  # noqa: E402
from app.pipeline.structural_intelligence.attention.prism_adapter import PrismAdapter, PrismConfig  # noqa: E402
from app.pipeline.structural_intelligence.coordinator import PRISM_PHONETIC_CANDIDATES, TriBranchCoordinator  # noqa: E402
from app.pipeline.structural_intelligence.phonetic import indic_romanization, phonetic_engine as pe  # noqa: E402
from app.pipeline.structural_intelligence.retrieval.stair_retriever import STAIRRetriever  # noqa: E402

INF = 99.0
CONFIGS = {
    "baseline": dict(spelling=False, final_a=INF, final_u=INF),
    "spelling": dict(spelling=True, final_a=INF, final_u=INF),
    "final_vowel_0.9_1.0": dict(spelling=False, final_a=0.9, final_u=1.0),
    "final_vowel_1.3_1.5": dict(spelling=False, final_a=1.3, final_u=1.5),
    "spelling+final_0.9_1.0": dict(spelling=True, final_a=0.9, final_u=1.0),
    "spelling+final_1.3_1.5": dict(spelling=True, final_a=1.3, final_u=1.5),
    "spelling+final_1.3_1.5+indic10": dict(spelling=True, final_a=1.3, final_u=1.5, max_indic=10),
    "spelling_f0.85+final_1.3_1.5": dict(spelling=True, final_a=1.3, final_u=1.5, factor=0.85),
    "spelling_f0.97+final_1.3_1.5": dict(spelling=True, final_a=1.3, final_u=1.5, factor=0.97),
    "spelling_f1.0+final_1.3_1.5": dict(spelling=True, final_a=1.3, final_u=1.5, factor=1.0),
}


def canonical(t: str) -> str:
    return " ".join(unicodedata.normalize("NFC", t).replace("‌", "").replace("‍", "").split())


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--sample", type=int, default=3000)
    ap.add_argument("--seed", type=int, default=13)
    args = ap.parse_args()
    rows = [json.loads(l) for l in (ROOT / "eval/data/translit_train.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    seen, unique = set(), []
    for r in rows:
        k = (r["english"].lower(), canonical(r["kannada"]))
        if k not in seen:
            seen.add(k)
            unique.append(r)
    sample = random.Random(args.seed).sample(unique, min(args.sample, len(unique)))
    retriever = STAIRRetriever(load_attested=False)  # verified entries + frequencies only
    coordinator = TriBranchCoordinator(retriever=retriever, prism=PrismAdapter(PrismConfig(enabled=False)))
    base_config = pe.PhoneticConfig()
    results = {}
    for name, cfg in CONFIGS.items():
        indic_romanization.FINAL_INHERENT_A_PENALTY = cfg["final_a"]
        indic_romanization.FINAL_U_PENALTY = cfg["final_u"]
        factor = cfg.get("factor")
        config = replace(base_config, spelling_enabled=cfg["spelling"], max_indic_candidates=cfg.get("max_indic", 8),
                         **({} if factor is None else {"spelling_factor": factor, "spelling_final_factor": factor,
                                                       "spelling_o_factor": round(factor - 0.03, 2)}))
        coordinator.phonetic = pe.PhoneticEngine(config)
        pe._analyze_cached.cache_clear()
        t = time.perf_counter()
        n = len(sample)
        rec = rec7 = top1 = 0
        mrr = 0.0
        cands = 0
        for r in sample:
            gold = canonical(r["kannada"])
            ev = coordinator.candidates(r["english"])
            phon = list(dict.fromkeys(canonical(x) for x, _ in ev.rule_candidates))
            cands += len(phon)
            rec += gold in phon
            rec7 += gold in phon[:PRISM_PHONETIC_CANDIDATES]
            fused = [canonical(c["text"]) for c in CandidateFusion.fuse(ev, use_prism=False)]
            if gold in fused:
                pos = fused.index(gold) + 1
                top1 += pos == 1
                mrr += 1 / pos
        results[name] = {"config": cfg, "examples": n, "phonetic_recall": round(rec / n, 4),
                         "phonetic_recall_top7": round(rec7 / n, 4), "mean_candidates": round(cands / n, 2),
                         "oov_proxy_top1": round(top1 / n, 4), "oov_proxy_mrr": round(mrr / n, 4),
                         "seconds": round(time.perf_counter() - t, 1)}
        print(name, results[name], flush=True)
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "train_config_sweep.json").write_text(json.dumps({
        "data": "eval/data/translit_train.jsonl (unique pairs, random sample)", "sample": len(sample), "seed": args.seed,
        "proxy": "fusion top-1 with STAIR attested lexicon disabled, PRISM disabled, production fusion weights",
        "results": results}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
