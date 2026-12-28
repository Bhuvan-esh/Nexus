"""CPU / memory / latency benchmark of the production pipeline (evaluation only).

Runs ``PipelineOrchestrator.process`` (the code path behind the public API) on
real dev sentences (English word inside Kannada context) in a fresh process:

* import time, PRISM model load time, first-request (cold) latency;
* warm latency over N sentences: mean / P50 / P95 / max;
* RSS after import, after model load, after the run (VmRSS / VmHWM);
* CPU utilization (process CPU time / wall time);
* optional cProfile of the warm phase (top functions by cumulative time).

Usage::

    python eval/benchmark_performance.py --out <dir> [--label x] [--limit 200] [--profile]
"""

from __future__ import annotations

import argparse
import json
import os
import statistics
import sys
import time
from pathlib import Path

T_START = time.perf_counter()
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("TESTING", "1")


def rss_mb() -> dict:
    out = {}
    for line in Path("/proc/self/status").read_text().splitlines():
        if line.startswith(("VmRSS", "VmHWM")):
            key, value = line.split(":")
            out[key] = round(int(value.split()[0]) / 1024, 1)
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--label", default="benchmark")
    ap.add_argument("--limit", type=int, default=200)
    ap.add_argument("--profile", action="store_true")
    ap.add_argument("--warmup", action="store_true", help="call orchestrator.warm_up() (as app startup does) before the first request")
    args = ap.parse_args()

    t0 = time.perf_counter()
    from app.pipeline.orchestrator import orchestrator
    import_seconds = time.perf_counter() - t0
    rss_import = rss_mb()

    t0 = time.perf_counter()
    status = orchestrator.coordinator.prism.status()
    prism_load = time.perf_counter() - t0
    rss_model = rss_mb()

    warmup = None
    if args.warmup:
        t0 = time.perf_counter()
        warmup = {"steps": orchestrator.warm_up(), "seconds": round(time.perf_counter() - t0, 2)}

    rows = [json.loads(l) for l in (ROOT / "eval/data/translit_dev.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    sentences = [" ".join(p for p in (r["left_context"], r["english"], r["right_context"]) if p) for r in rows][: args.limit]

    cpu0, t0 = time.process_time(), time.perf_counter()
    first = orchestrator.process(sentences[0])
    cold_ms = 1000 * (time.perf_counter() - t0)
    cold_cpu = time.process_time() - cpu0

    profiler = None
    if args.profile:
        import cProfile
        profiler = cProfile.Profile()
    latencies, words = [], 0
    cpu0, wall0 = time.process_time(), time.perf_counter()
    if profiler:
        profiler.enable()
    for text in sentences[1:]:
        t = time.perf_counter()
        response = orchestrator.process(text)
        latencies.append(1000 * (time.perf_counter() - t))
        words += len(response.words)
    if profiler:
        profiler.disable()
    wall = time.perf_counter() - wall0
    cpu = time.process_time() - cpu0
    lat = sorted(latencies)
    result = {
        "label": args.label, "sentences_warm": len(latencies), "latin_words_warm": words,
        "prism_available": status.get("available"), "prism_threads": orchestrator.coordinator.prism.config.threads,
        "cpu_count": os.cpu_count(),
        "import_seconds": round(import_seconds, 2), "prism_load_seconds": round(prism_load, 2),
        "process_start_to_ready_seconds": round(time.perf_counter() - T_START - wall - cold_ms / 1000, 2),
        "warmup": warmup,
        "cold_first_request_ms": round(cold_ms, 1), "cold_first_request_cpu_s": round(cold_cpu, 2),
        "warm_latency_ms": {"mean": round(statistics.mean(lat), 1), "p50": round(lat[len(lat) // 2], 1),
                            "p95": round(lat[int(0.95 * (len(lat) - 1))], 1), "max": round(lat[-1], 1)},
        "warm_ms_per_latin_word": round(sum(lat) / max(1, words), 1),
        "cpu_utilization_cores": round(cpu / wall, 2),
        "rss_mb": {"after_import": rss_import, "after_prism_load": rss_model, "after_run": rss_mb()},
    }
    args.out.mkdir(parents=True, exist_ok=True)
    if profiler:
        import io
        import pstats
        stream = io.StringIO()
        pstats.Stats(profiler, stream=stream).sort_stats("cumulative").print_stats(35)
        (args.out / f"{args.label}_profile.txt").write_text(stream.getvalue(), encoding="utf-8")
    (args.out / f"{args.label}.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result))


if __name__ == "__main__":
    main()
