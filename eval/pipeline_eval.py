"""Production-faithful dev evaluation of the complete NEXUS pipeline (evaluation only).

One pass over a labelled dev file (English word inside real Kannada context):

* **C -- complete production**: ``POST /api/v1/transliterate`` through the FastAPI
  app (normalization, token-level routing, tokenization, phonetic + STAIR,
  two-pass PRISM context, fusion, reconstruction). Correct when the word
  result at the target token equals the gold spelling.
* **B -- sentence level**: ``PipelineOrchestrator.transliterate_tokens`` on the
  tokenized sentence (below the routing step).
* **A -- per word**: ``CandidateFusion.fuse`` of the exact evaluation that
  production computed for the target word (a recording coordinator captures
  it), with PRISM on (A) and off (A_noprism).

Sentence invariants are checked for every example: Kannada tokens and protected
spans unchanged, every Latin word transliterated, order preserved.

The captured evaluations are pickled (``evaluations.pkl``) so fusion-weight
experiments (``eval/fusion_cv.py``) reuse the same PRISM scores.

Usage::

    python eval/pipeline_eval.py --data eval/data/translit_dev.jsonl --out <dir> [--weights <json>]
"""

from __future__ import annotations

import argparse
import json
import math
import os
import pickle
import resource
import statistics
import sys
import time
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("TESTING", "1")
os.environ.setdefault("REDIS_PORT", "1")  # never touch a shared Redis: in-process LRU only

FORBIDDEN = ("translit_test", "prism_ranking_test", "dataset.json", "kannada_benchmark")


def canonical(text: str) -> str:
    return " ".join(unicodedata.normalize("NFC", text).replace("‌", "").replace("‍", "").split())


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--weights", type=Path, default=None, help="fusion weights JSON (default: production file)")
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()
    if any(f in str(args.data.resolve()) for f in FORBIDDEN):
        raise SystemExit(f"refusing to read protected evaluation data: {args.data}")
    if args.weights:
        os.environ["NEXUS_FUSION_WEIGHTS"] = str(args.weights.resolve())

    from fastapi.testclient import TestClient
    from app.main import app
    from app.pipeline import orchestrator as orchestrator_module
    from app.pipeline.extraction.tokenizer import AksharaTokenizer
    from app.pipeline.postprocessor.fusion import CandidateFusion
    from app.pipeline.preprocessor.normalizer import KannadaNormalizer
    from app.pipeline.structural_intelligence.coordinator import PRISM_PHONETIC_CANDIDATES, TriBranchCoordinator

    CandidateFusion.reload_weights(args.weights)

    class Recording(TriBranchCoordinator):
        def __init__(self, base):
            super().__init__(phonetic=base.phonetic, retriever=base.retriever, prism=base.prism)
            self.records = []

        def score_context(self, evaluation, left_context="", right_context=""):
            ev = super().score_context(evaluation, left_context, right_context)
            self.records.append(ev)
            return ev

    orch = orchestrator_module.orchestrator
    recording = Recording(orch.coordinator)
    orch.coordinator = recording
    t_load = time.perf_counter()
    prism_status = recording.prism.status()
    load_seconds = time.perf_counter() - t_load

    rows = [json.loads(l) for l in args.data.read_text(encoding="utf-8").splitlines() if l.strip()]
    if args.limit:
        rows = rows[: args.limit]
    client = TestClient(app)
    per_example, evaluations, latencies = [], [], []
    started = time.perf_counter()
    for row in rows:
        gold = canonical(row["kannada"])
        raw = " ".join(p for p in (row["left_context"], row["english"], row["right_context"]) if p)
        # v1.0: the pipeline tokenizes and preserves the ORIGINAL text, so word indices
        # refer to tokens of the raw sentence (v0 used the normalized text).
        tokens = AksharaTokenizer.tokenize_text(raw)
        prefix = len(row["left_context"]) if row["left_context"] else 0
        offset, target = 0, None
        for i, tok in enumerate(tokens):
            if target is None and offset >= prefix and tok.get("script") == "latn" and tok["value"] == row["english"]:
                target = i
            offset += len(tok["value"])
        latin = [i for i, t in enumerate(tokens) if t.get("transliterable") and t.get("script") == "latn"]
        # C: public API (complete production pipeline)
        recording.records = []
        t0 = time.perf_counter()
        response = client.post("/api/v1/transliterate", json={"text": raw})
        latencies.append(time.perf_counter() - t0)
        body = response.json()
        words = {w["index"]: w for w in body.get("words", [])}
        c_pred = canonical(words[target]["kannada"]) if target in words else None
        ev = recording.records[latin.index(target)] if target in latin and len(recording.records) == len(latin) else None
        # Sentence invariants on the production output.
        out_tokens_ok = True
        rebuilt = []
        for i, tok in enumerate(tokens):
            if i in words:
                rebuilt.append(words[i]["kannada"])
                out_tokens_ok &= tok.get("script") == "latn"
            else:
                rebuilt.append(tok["value"])
                out_tokens_ok &= not (tok.get("script") == "latn" and tok.get("transliterable"))
        invariant = out_tokens_ok and canonical("".join(rebuilt)) == canonical(body["primary_output"])
        # B: sentence level below routing
        recording.records = []
        outputs, results, _ = orch.transliterate_tokens(tokens)
        b_pred = canonical(results[latin.index(target)].kannada) if target in latin else None
        item = {"id": row["id"], "english": row["english"], "gold": gold, "in_attested_lexicon": row.get("in_attested_lexicon"),
                "status": response.status_code, "detected_language": body.get("detected_language"),
                "C_predicted": c_pred, "C_correct": c_pred == gold, "B_predicted": b_pred, "B_correct": b_pred == gold,
                "sentence_invariants_ok": invariant, "other_latin_words": len(latin) - 1,
                "latency_ms": round(1000 * latencies[-1], 1)}
        if ev is not None:
            fa = CandidateFusion.fuse(ev)
            fb = CandidateFusion.fuse(ev, use_prism=False)
            ra = [canonical(c["text"]) for c in fa]
            rb = [canonical(c["text"]) for c in fb]
            phon = [canonical(t) for t, _ in ev.rule_candidates]
            stair = [canonical(r.canonical_kannada) for r in ev.retrieval_candidates]
            item.update({
                "A_rank": ra.index(gold) + 1 if gold in ra else None, "A_predicted": ra[0] if ra else None,
                "A_noprism_rank": rb.index(gold) + 1 if gold in rb else None, "A_noprism_predicted": rb[0] if rb else None,
                "gold_in_pool": gold in ra, "gold_in_phonetic": gold in phon,
                "gold_in_phonetic_top7": gold in phon[:PRISM_PHONETIC_CANDIDATES], "gold_in_stair": gold in stair,
                "pool_size": len(ra), "A_ranking": [{"text": c["text"], "fused_score": c["fused_score"], "features": c["features"],
                                                      "sources": c["sources"]} for c in fa[:10]],
            })
            evaluations.append({"example": row, "evaluation": ev})
        per_example.append(item)
    seconds = time.perf_counter() - started

    def rate(key, items=None, flag=None):
        items = per_example if items is None else items
        if flag is not None:
            items = [i for i in items if i["in_attested_lexicon"] is flag]
        return round(sum(1 for i in items if i.get(key)) / max(1, len(items)), 4)

    def rank_metrics(rank_key):
        ranks = [i.get(rank_key) for i in per_example]
        n = len(ranks)
        top1_in = [i.get(rank_key) == 1 for i in per_example if i["in_attested_lexicon"] is True]
        top1_out = [i.get(rank_key) == 1 for i in per_example if i["in_attested_lexicon"] is False]
        return {"top1": round(sum(r == 1 for r in ranks) / n, 4), "top3": round(sum(bool(r) and r <= 3 for r in ranks) / n, 4),
                "top5": round(sum(bool(r) and r <= 5 for r in ranks) / n, 4), "mrr": round(sum(1 / r for r in ranks if r) / n, 4),
                "top1_in_lexicon": round(sum(top1_in) / max(1, len(top1_in)), 4),
                "top1_out_of_lexicon": round(sum(top1_out) / max(1, len(top1_out)), 4),
                "macro_top1": round((sum(top1_in) / max(1, len(top1_in)) + sum(top1_out) / max(1, len(top1_out))) / 2, 4)}

    lat = sorted(latencies)
    summary = {
        "data": str(args.data), "examples": len(per_example),
        "weights": {k: v for k, v in CandidateFusion.weights.to_dict().items() if k != "provenance"},
        "weights_file": str(args.weights or "app/core/fusion_weights.json (production default)"),
        "prism": prism_status.get("model"), "prism_available": prism_status.get("available"),
        "A_per_word_prism": rank_metrics("A_rank"), "A_per_word_no_prism": rank_metrics("A_noprism_rank"),
        "B_sentence_level": {"top1": rate("B_correct"), "top1_in_lexicon": rate("B_correct", flag=True), "top1_out_of_lexicon": rate("B_correct", flag=False)},
        "C_complete_production": {"top1": rate("C_correct"), "top1_in_lexicon": rate("C_correct", flag=True),
                                  "top1_out_of_lexicon": rate("C_correct", flag=False),
                                  "http_200": sum(i["status"] == 200 for i in per_example),
                                  "detected_language": {k: sum(i["detected_language"] == k for i in per_example)
                                                        for k in sorted({i["detected_language"] for i in per_example})}},
        "consistency": {"A_equals_C_top1": sum(i.get("A_predicted") == i["C_predicted"] for i in per_example),
                        "B_equals_C": sum(i["B_predicted"] == i["C_predicted"] for i in per_example),
                        "sentence_invariants_ok": sum(i["sentence_invariants_ok"] for i in per_example)},
        "coverage": {"gold_in_pool": rate("gold_in_pool"), "gold_in_phonetic": rate("gold_in_phonetic"),
                     "gold_in_phonetic_top7": rate("gold_in_phonetic_top7"), "gold_in_stair": rate("gold_in_stair"),
                     "mean_pool_size": round(statistics.mean(i.get("pool_size", 0) for i in per_example), 2)},
        "prism_contribution": {
            "corrections": sum(1 for i in per_example if i.get("A_rank") == 1 and i.get("A_noprism_rank") != 1),
            "regressions": sum(1 for i in per_example if i.get("A_noprism_rank") == 1 and i.get("A_rank") != 1),
            "top1_changed": sum(1 for i in per_example if i.get("A_predicted") != i.get("A_noprism_predicted"))},
        "runtime": {"prism_load_seconds": round(load_seconds, 2), "total_seconds": round(seconds, 1),
                    "api_latency_ms_mean": round(1000 * statistics.mean(lat), 1),
                    "api_latency_ms_p50": round(1000 * lat[len(lat) // 2], 1),
                    "api_latency_ms_p95": round(1000 * lat[min(len(lat) - 1, math.ceil(0.95 * len(lat)) - 1)], 1),
                    "peak_rss_mb": round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1)},
    }
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "metrics.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    with (args.out / "per_example.jsonl").open("w", encoding="utf-8") as handle:
        for item in per_example:
            handle.write(json.dumps(item, ensure_ascii=False) + "\n")
    (args.out / "evaluations.pkl").write_bytes(pickle.dumps(evaluations))
    print(json.dumps({k: summary[k] for k in ("A_per_word_prism", "A_per_word_no_prism", "B_sentence_level", "C_complete_production",
                                              "consistency", "coverage", "prism_contribution", "runtime")}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
