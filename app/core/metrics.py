"""In-process metrics registry (no external dependencies, no user text).

Records request outcomes and latencies per channel (REST, batch, WebSocket),
PRISM model loading and inference time, and process CPU/RAM. Exposed by
``GET /api/v1/metrics`` (JSON) and ``GET /api/v1/metrics/prometheus`` when
``NEXUS_METRICS_ENABLED`` is on. Only counts, durations and sizes are kept:
request text is never stored.
"""

from __future__ import annotations

import os
try:
    import resource
except ImportError:  # Windows has no standard-library resource module
    resource = None  # type: ignore[assignment]
import threading
import time
from collections import defaultdict, deque
from typing import Any, Deque, Dict, Optional

RESERVOIR = 2048  # most recent observations per series (bounded memory)


def _percentile(values, q: float) -> Optional[float]:
    if not values:
        return None
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, int(round(q * (len(ordered) - 1)))))
    return round(ordered[index], 2)


def _proc_status() -> Dict[str, float]:
    out: Dict[str, float] = {}
    try:
        with open("/proc/self/status", encoding="ascii") as handle:
            for line in handle:
                if line.startswith(("VmRSS", "VmHWM")):
                    key, value = line.split(":")
                    out[key.lower() + "_mb"] = round(int(value.split()[0]) / 1024, 1)
    except OSError:  # non-Linux: fall back to peak RSS from getrusage
        if resource is not None:
            out["vmhwm_mb"] = round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1)
    return out


class Metrics:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.started = time.time()
        self._cpu_mark = (time.monotonic(), time.process_time())
        self.reset()

    def reset(self) -> None:
        with self._lock:
            self.requests: Dict[str, Dict[str, int]] = defaultdict(lambda: defaultdict(int))
            self.latency: Dict[str, Deque[float]] = defaultdict(lambda: deque(maxlen=RESERVOIR))
            self.prism_inference: Deque[float] = deque(maxlen=RESERVOIR)
            self.prism_calls = 0
            self.prism_cache_hits = 0
            self.prism_failures = 0
            self.model_load_seconds: Optional[float] = None
            self.model_load_error: Optional[str] = None
            self.in_flight = 0
            self.queued = 0
            self.rejected_busy = 0
            self.timeouts = 0

    # -- recording ------------------------------------------------------
    def record_request(self, channel: str, outcome: str, latency_ms: Optional[float] = None) -> None:
        with self._lock:
            self.requests[channel][outcome] += 1
            if latency_ms is not None and outcome == "ok":
                self.latency[channel].append(latency_ms)

    def record_prism(self, seconds: Optional[float] = None, cache_hit: bool = False, failed: bool = False) -> None:
        with self._lock:
            if failed:
                self.prism_failures += 1
            elif cache_hit:
                self.prism_cache_hits += 1
            elif seconds is not None:
                self.prism_calls += 1
                self.prism_inference.append(seconds * 1000)

    def record_model_load(self, seconds: Optional[float], error: Optional[str] = None) -> None:
        with self._lock:
            self.model_load_seconds = seconds
            self.model_load_error = error

    def gauge(self, name: str, delta: int) -> None:
        with self._lock:
            setattr(self, name, getattr(self, name) + delta)

    # -- export ---------------------------------------------------------
    def process_snapshot(self) -> Dict[str, Any]:
        now_wall, now_cpu = time.monotonic(), time.process_time()
        with self._lock:
            wall0, cpu0 = self._cpu_mark
            self._cpu_mark = (now_wall, now_cpu)
        elapsed = max(1e-6, now_wall - wall0)
        return {"pid": os.getpid(), "uptime_s": round(time.time() - self.started, 1),
                "cpu_seconds_total": round(now_cpu, 2),
                "cpu_cores_used_since_last_scrape": round((now_cpu - cpu0) / elapsed, 2),
                "threads": threading.active_count(), **_proc_status()}

    def snapshot(self, cache: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        with self._lock:
            requests = {channel: dict(outcomes) for channel, outcomes in self.requests.items()}
            latency = {channel: {"count": len(values), "mean_ms": round(sum(values) / len(values), 2) if values else None,
                                 "p50_ms": _percentile(values, 0.5), "p95_ms": _percentile(values, 0.95),
                                 "max_ms": round(max(values), 2) if values else None}
                       for channel, values in self.latency.items()}
            prism_values = list(self.prism_inference)
            totals = defaultdict(int)
            for outcomes in requests.values():
                for outcome, count in outcomes.items():
                    totals[outcome] += count
            data = {
                "requests": {"total": sum(totals.values()), "by_outcome": dict(totals), "by_channel": requests},
                "latency": latency,
                "prism": {"model_load_seconds": self.model_load_seconds, "model_load_error": self.model_load_error,
                          "inference_calls": self.prism_calls, "result_cache_hits": self.prism_cache_hits,
                          "failures": self.prism_failures,
                          "inference_ms_mean": round(sum(prism_values) / len(prism_values), 2) if prism_values else None,
                          "inference_ms_p50": _percentile(prism_values, 0.5),
                          "inference_ms_p95": _percentile(prism_values, 0.95)},
                "pipeline": {"in_flight": self.in_flight, "queued": self.queued,
                             "rejected_busy": self.rejected_busy, "timeouts": self.timeouts},
            }
        data["process"] = self.process_snapshot()
        if cache is not None:
            data["cache"] = cache
        return data

    def prometheus(self, cache: Optional[Dict[str, Any]] = None) -> str:
        snap = self.snapshot(cache)
        lines = []

        def metric(name: str, value: Any, labels: str = "") -> None:
            if isinstance(value, bool):
                value = int(value)
            if isinstance(value, (int, float)):
                lines.append(f"nexus_{name}{{{labels}}} {value}" if labels else f"nexus_{name} {value}")

        for channel, outcomes in snap["requests"]["by_channel"].items():
            for outcome, count in outcomes.items():
                metric("requests_total", count, f'channel="{channel}",outcome="{outcome}"')
        for channel, stats in snap["latency"].items():
            for key in ("p50_ms", "p95_ms", "mean_ms"):
                metric(f"latency_{key}", stats[key], f'channel="{channel}"')
        for key, value in snap["prism"].items():
            metric(f"prism_{key}", value)
        for key, value in snap["pipeline"].items():
            metric(f"pipeline_{key}", value)
        for key, value in snap["process"].items():
            metric(f"process_{key}", value)
        for key, value in (snap.get("cache") or {}).items():
            metric(f"cache_{key}", value)
        return "\n".join(lines) + "\n"


metrics = Metrics()
