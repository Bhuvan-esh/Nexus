"""Verify a *running* NEXUS backend over real HTTP and WebSocket connections.

Unlike the unit tests (which use FastAPI's in-process TestClient), this script
talks to a server started with uvicorn, exactly as the frontend does.

    uvicorn app.main:app --port 8000 &
    python eval/verify_live_app.py --url http://127.0.0.1:8000

Checks: health and engine status, single words, sentences, names, technical
terms, acronyms, ambiguous spellings, unknown words, Kannada input,
punctuation and URLs, validation errors, batch API, WebSocket stream contract
(the rebuilt text equals the final text) and agreement between the REST and
WebSocket paths. ``--expect-prism`` / ``--expect-no-prism`` assert the PRISM
state (used for the fallback test). Results are written as JSON.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import re
import sys
import time
from pathlib import Path

import httpx
import websockets

KANNADA = re.compile(r"[ಀ-೿]")

CASES = [
    ("single word", "computer"),
    ("single word", "hello"),
    ("sentence", "The school is open."),
    ("sentence", "Priya opened her laptop in Bengaluru."),
    ("personal name", "Bhuvanesh"),
    ("personal name", "Naqeeb"),
    ("personal name", "Siddaramaiah"),
    ("technical term", "machine learning"),
    ("technical term", "Kubernetes cluster"),
    ("acronym", "DNA and BJP"),
    ("ambiguous", "read"),
    ("ambiguous", "I read the book yesterday"),
    ("unknown word", "Zyxqwort"),
    ("kannada input", "ನಮಸ್ಕಾರ ಕರ್ನಾಟಕ"),
    ("punctuation/url", "Visit https://example.com, then email me at a@b.co!"),
]


def check(condition: bool, message: str, failures: list[str]) -> None:
    if not condition:
        failures.append(message)


async def stream(ws_url: str, text: str) -> list[dict]:
    async with websockets.connect(ws_url, max_size=2**22) as socket:
        await socket.send(json.dumps({"text": text}))
        events = []
        while True:
            event = json.loads(await asyncio.wait_for(socket.recv(), timeout=120))
            events.append(event)
            if event.get("type") in ("done", "error"):
                return events


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    parser.add_argument("--output", type=Path, default=Path(__file__).parent / "results" / "app_verification.json")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--expect-prism", action="store_true")
    group.add_argument("--expect-no-prism", action="store_true")
    args = parser.parse_args()
    ws_url = re.sub(r"^http", "ws", args.url) + "/ws/transliterate"
    failures: list[str] = []
    report: dict = {"url": args.url, "started": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "cases": []}
    client = httpx.Client(base_url=args.url, timeout=120)

    health = client.get("/api/health").json()
    engines = client.get("/api/engines").json()
    report["health"] = health
    report["engines"] = {
        "prism": {k: engines["prism"].get(k) for k in ("available", "reason", "checkpoint", "module", "model", "scoring_method")},
        "stair": engines["stair"],
        "fusion_weights_status": engines["fusion"]["weights"]["provenance"].get("status"),
    }
    check(health.get("status") == "ok", "health status is not ok", failures)
    if args.expect_prism:
        check(engines["prism"]["available"] is True, "PRISM expected to be available", failures)
    if args.expect_no_prism:
        check(engines["prism"]["available"] is False, "PRISM expected to be unavailable", failures)

    for category, text in CASES:
        started = time.perf_counter()
        response = client.post("/api/transliterate", json={"text": text})
        elapsed = round((time.perf_counter() - started) * 1000, 1)
        check(response.status_code == 200, f"{text!r}: HTTP {response.status_code}", failures)
        data = response.json()
        events = asyncio.run(stream(ws_url, text))
        done = events[-1]
        check(done.get("type") == "done", f"{text!r}: stream ended with {done}", failures)
        pieces = [e for e in events if e.get("type") in ("token", "span")]
        rebuilt = "".join(e.get("pre", "") + (e.get("kannada") or e.get("text") or "") for e in pieces)
        check(rebuilt == done.get("final"), f"{text!r}: stream pieces do not rebuild the final text", failures)
        check(done.get("final") == data["primary_output"], f"{text!r}: REST and WebSocket outputs differ", failures)
        check(data["input_text"] == text, f"{text!r}: original input not preserved", failures)
        if category != "kannada input":
            check(bool(KANNADA.search(data["primary_output"])), f"{text!r}: no Kannada in output", failures)
        if category == "kannada input":
            check(data["primary_output"] == text, "Kannada input was altered", failures)
        if category == "punctuation/url":
            check("https://example.com" in data["primary_output"] and "a@b.co" in data["primary_output"],
                  "URL/e-mail not preserved", failures)
            check(data["primary_output"].endswith("!"), "punctuation not preserved", failures)
        if args.expect_no_prism:
            check(all(w["features"].get("X", 0) == 0 for w in data["words"]), f"{text!r}: X>0 without PRISM", failures)
        report["cases"].append({
            "category": category,
            "input": text,
            "output": data["primary_output"],
            "confidence": data["confidence"],
            "tier": data["confidence_tier"],
            "latency_ms_client": elapsed,
            "words": [
                {"source": w["source"], "kannada": w["kannada"], "sources": w["sources"], "features": w["features"],
                 "alternatives": [a["text"] for a in w["alternatives"]], "ambiguous": w["ambiguous"]}
                for w in data["words"]
            ],
            "warnings": data["warnings"],
        })
        print(f"{category:16s} {text!r} -> {data['primary_output']!r} ({data['confidence_tier']}, {elapsed} ms)")

    batch = client.post("/api/transliterate/batch", json={"texts": ["python", "google", "Mysore"]})
    check(batch.status_code == 200 and len(batch.json()) == 3, "batch endpoint failed", failures)
    report["batch"] = [r["primary_output"] for r in batch.json()] if batch.status_code == 200 else batch.text
    for bad in ({"text": ""}, {}, {"text": "x" * 5001}):
        check(client.post("/api/transliterate", json=bad).status_code == 422, f"validation not enforced for {str(bad)[:30]}", failures)
    events = asyncio.run(stream(ws_url, "   "))
    check(events[-1].get("type") in ("done", "error"), "empty WebSocket input not handled", failures)

    report["failures"] = failures
    report["passed"] = not failures
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"\n{'PASSED' if not failures else 'FAILED'}: {len(failures)} failure(s); report {args.output}")
    for failure in failures:
        print("  -", failure)
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())
