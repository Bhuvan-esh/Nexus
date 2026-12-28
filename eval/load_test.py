"""Concurrent load test against a running NEXUS server (dev sentences only).

For each concurrency level, sends ``--requests`` distinct dev sentences
(left context + English word + right context; no repeats, so the response cache
does not hide work) with that many requests in flight, and samples the server
process (``--pid``) CPU and RSS from /proc. Also measures whether one slow
request delays short ones (``--isolation``).

Usage::

    python eval/load_test.py --url http://127.0.0.1:8766 --pid <server pid> --out <file.json>
"""

from __future__ import annotations

import argparse
import asyncio
import json
import statistics
import threading
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
CLK = 100  # os.sysconf("SC_CLK_TCK") on Linux


def proc_sample(pid: int):
    with open(f"/proc/{pid}/stat") as handle:
        fields = handle.read().rsplit(")", 1)[1].split()
    cpu = (int(fields[11]) + int(fields[12])) / CLK
    rss = 0.0
    with open(f"/proc/{pid}/status") as handle:
        for line in handle:
            if line.startswith("VmRSS"):
                rss = int(line.split()[1]) / 1024
    return cpu, rss


class Sampler(threading.Thread):
    def __init__(self, pid):
        super().__init__(daemon=True)
        self.pid, self.stop, self.rss = pid, threading.Event(), []

    def run(self):
        while not self.stop.is_set():
            try:
                self.rss.append(proc_sample(self.pid)[1])
            except OSError:
                break
            time.sleep(0.1)


def pct(values, q):
    ordered = sorted(values)
    return round(ordered[min(len(ordered) - 1, int(q * (len(ordered) - 1)))], 1) if ordered else None


async def run_level(client, url, sentences, concurrency, pid):
    semaphore = asyncio.Semaphore(concurrency)
    latencies, statuses = [], {}

    async def one(text):
        async with semaphore:
            started = time.perf_counter()
            response = await client.post(f"{url}/api/v1/transliterate", json={"text": text})
            elapsed = (time.perf_counter() - started) * 1000
            statuses[response.status_code] = statuses.get(response.status_code, 0) + 1
            if response.status_code == 200:
                latencies.append(elapsed)

    cpu0, _ = proc_sample(pid)
    sampler = Sampler(pid)
    sampler.start()
    wall0 = time.perf_counter()
    await asyncio.gather(*(one(t) for t in sentences))
    wall = time.perf_counter() - wall0
    sampler.stop.set()
    cpu1, rss_end = proc_sample(pid)
    return {"concurrency": concurrency, "requests": len(sentences), "statuses": statuses,
            "throughput_rps": round(len(latencies) / wall, 2), "wall_s": round(wall, 2),
            "latency_ms": {"mean": round(statistics.mean(latencies), 1) if latencies else None,
                           "p50": pct(latencies, 0.5), "p95": pct(latencies, 0.95), "max": pct(latencies, 1.0)},
            "server_cpu_cores": round((cpu1 - cpu0) / wall, 2),
            "server_rss_mb": {"max": round(max(sampler.rss or [rss_end]), 1), "end": round(rss_end, 1)}}


async def isolation(client, url):
    """Latency of short requests alone vs. while a long (40-word) request runs."""
    long_text = " ".join(["ನಾನು computer science quantum physics photosynthesis ಕಲಿತೆ"] * 8)
    shorts = [f"ನಿನ್ನೆ {name} ಬಂದ" for name in ("Arjun", "Meera", "Kiran", "Divya", "Suresh", "Anita")]

    async def timed(text):
        started = time.perf_counter()
        response = await client.post(f"{url}/api/v1/transliterate", json={"text": text})
        return (time.perf_counter() - started) * 1000, response.status_code

    alone = [await timed(t + " ಒಬ್ಬನೇ") for t in shorts]
    long_task = asyncio.ensure_future(timed(long_text))
    await asyncio.sleep(0.2)
    during = await asyncio.gather(*(timed(t + " ಜೊತೆ") for t in shorts))
    long_ms, _ = await long_task
    return {"long_request_ms": round(long_ms, 1),
            "short_alone_ms_mean": round(statistics.mean(x for x, _ in alone), 1),
            "short_during_long_ms_mean": round(statistics.mean(x for x, _ in during), 1),
            "short_during_long_ms_max": round(max(x for x, _ in during), 1),
            "short_finished_before_long": sum(x < long_ms - 200 for x, _ in during), "shorts": len(during)}


async def main_async(args):
    rows = [json.loads(l) for l in (ROOT / "eval/data/translit_dev.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    sentences = [" ".join(p for p in (r["left_context"], r["english"], r["right_context"]) if p) for r in rows]
    levels = [int(x) for x in args.levels.split(",")]
    results = {"url": args.url, "levels": [], "isolation": None}
    async with httpx.AsyncClient(timeout=120) as client:
        await client.post(f"{args.url}/api/v1/transliterate", json={"text": "warm up ನಮಸ್ಕಾರ"})
        base = sentences[:args.requests]  # the SAME sentences at every level (comparable workload)
        for level in levels:
            batch = [f"{s} #L{level}-{i}" for i, s in enumerate(base)]  # unique text: no cache hits
            result = await run_level(client, args.url, batch, level, args.pid)
            print(json.dumps(result), flush=True)
            results["levels"].append(result)
        if args.isolation:
            results["isolation"] = await isolation(client, args.url)
            print(json.dumps(results["isolation"]), flush=True)
    Path(args.out).write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", required=True)
    ap.add_argument("--pid", type=int, required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--levels", default="1,2,4,8,16")
    ap.add_argument("--requests", type=int, default=48)
    ap.add_argument("--isolation", action="store_true")
    asyncio.run(main_async(ap.parse_args()))


if __name__ == "__main__":
    main()
