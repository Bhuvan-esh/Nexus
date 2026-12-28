# NEXUS Production Readiness v1.0 — Report

Date: 2026-12-25. Project: `~/Desktop/Nexus-main` (PRISM at `~/Desktop/PRISM`, read-only).
Baseline: `artifacts/production_improvement/20261225T204729/` (v0). Dev data only. The
test and gold sets were never read. Nothing was committed or pushed.

## Executive summary

All ten objectives were implemented and verified, with one exception: **Docker could not
be built or run on this machine**, because the user account has no permission on the Docker
daemon socket. Instead, the Docker setup was validated statically and with a
container-equivalent run (see "Docker deployment status").

| Check | v0 baseline | v1.0 | Status |
|---|---|---|---|
| Test suite | 207 passed | **273 passed, 111 subtests, 0 failed** (dev venv **and** clean venv) | ✅ |
| API dev top-1 | 76.46% | **76.46%** (0 prediction differences, 0 regressions) | ✅ preserved |
| Per-word top-1 / top-3 | 76.46% / 82.03% | 76.46% / 82.03% | ✅ |
| Candidate recall | 82.03% | 82.03% | ✅ |
| Mixed-language, real model | 12/12 | 12/12 (v1 contract); 11/12 under v0 expectations, the 1 being the intended whitespace change | ✅ |
| Typical sentence latency | ~140 ms P50 (as measured then) | P50 96–98 ms; **same-session A/B: v0 code = v1 code** | ✅ no regression |
| Peak RAM (single pipeline) | ~690 MB | 693 MB | ✅ |
| Memory under sustained load | not measured | stable: 736 → 743 MB over 1,580 requests | ✅ |
| Docker build/run | n/a | **NOT EXECUTED** (permission) | ⚠️ blocker |
| Clean install | n/a | ✅ fresh Python 3.12 venv, empty HOME, fresh package cache | ✅ |
| Protected artifacts | | 51/51 hashes identical; v0 deliverable 60/60 identical | ✅ |

## What was implemented

1. **Docker + PRISM deployment.**
   - New CPU Dockerfile: Python 3.12, CPU torch, NLTK data fetched at build time, non-root user, one worker.
   - PRISM is **mounted read-only at runtime** (`PRISM_HOME`), not copied into image layers. No personal paths are hardcoded.
   - The health check uses Python, not `curl` (the old check would always have failed: there is no curl in the slim image).
   - `scripts/check_env.py --startup` runs before uvicorn starts.
   - `PRISM_REQUIRED=1` turns silent fallback into a readiness failure.
   - Files: `deploy/docker-compose.cpu.yml` and an updated `docker-compose.yml`. See `DOCKER.md`.
2. **Clean environment installation.**
   - Requirements split into runtime, dev and optional; unused `asyncpg`/`sqlalchemy` removed; `requirements.lock.txt` comes from a verified clean install.
   - `scripts/check_env.py` validates packages, NLTK data, PRISM imports, checkpoint and tokenizer fingerprint.
   - The clean install found **three hidden dependencies**, all fixed:
     - (a) `pyarrow` is required by PRISM's `prism.data`; without it PRISM silently fell back.
     - (b) NLTK data lived in `~/nltk_data`, outside the project.
     - (c) nltk ≥ 3.10 refuses downloads unless `NLTK_DATA` is set.
   - See `INSTALLATION.md`.
3. **API and WebSocket reliability.** A shared service layer (`app/services/transliteration_service.py`) is now used by REST, batch and both WebSockets. It provides:
   - validation: type, empty input, unpaired surrogates, length limit;
   - a request body limit (Content-Length and chunked);
   - sanitized errors with stable codes and request ids (no input echo, paths or stack traces);
   - liveness and readiness probes;
   - draining on shutdown.

   WebSocket errors become events and the connection survives them. REST and both WebSockets give the same output (tested).
4. **Concurrency and resources.**
   - Bounded pipeline gate: at most 4 computing at once, a queue of 32, a 10 s queue wait and a 30 s request timeout. Overload gets a fast 503 + Retry-After instead of an unbounded queue.
   - The model loads only once (tested with 16 racing threads).
   - Measured at concurrency 1–16; one worker kept (two workers: +0.9 GB, no throughput gain).
5. **Cache correctness.**
   - Keys = version + **pipeline fingerprint** (checkpoint content hash, tokenizer hash, PRISM availability and method, fusion weights, phonetic configuration, STAIR state) + hash of the **exact** text.
   - TTL on the LRU too, and an LRU **byte budget** (a response is ~34 KB, so a count limit alone allowed ~330 MB).
   - Copies stored and returned; thread-safe.
   - Redis reconnects with backoff; `clear()` no longer FLUSHDBs a shared Redis.
   - See `CACHE_VALIDATION.md`.
6. **Mixed-language edge cases.** 19 edge-case categories plus routing tests (`tests/test_text_preservation.py`, `tests/test_mixed_language.py`), also run with real PRISM.
7. **STAIR ranking reliability.**
   - Root cause of Einstein → ಐನ್ಸೆನ್ found: the attested spelling is used 3 times in the corpus versus 243 for ಐನ್ಸ್ಟೈನ್, but attested confidence ignores corpus usage.
   - A support-aware discount was implemented and evaluated on 3,000 leave-one-out train examples and on dev.
   - **No setting improved the silver metric, so it was not adopted** (production unchanged, feature off by default, experimental config saved separately).
   - Manual review suggests that many of the measured "regressions" are label noise. See `STAIR_SCORING_REPORT.md`.
8. **Normalization and text preservation.**
   - The original text is tokenized and **preserved byte for byte**; only Latin-word spans are replaced.
   - Whitespace runs, newlines, CRLF, tabs, NBSP, punctuation, numbers, URLs, e-mails, decomposed Kannada and joiners are all kept.
   - The ZWNJ suffix rule is kept, and a reverse rule was added (`ಸ್Rahul`).
   - `normalized_text` is still reported.
9. **Monitoring.**
   - `GET /api/v1/metrics` (JSON) and `/metrics/prometheus` report: requests by channel and outcome, latency P50/P95, cache hit rate, PRISM load and inference time, in-flight and queued requests, rejections and timeouts, CPU and RSS.
   - No user text is stored or logged by default (`NEXUS_LOG_INPUT_TEXT=0`), and `/engines` shows file names only.
10. **Integration.**
    - One request path for every interface, and one tokenization/routing helper (`prepare` and `route`) shared by REST and WebSocket.
    - Graceful shutdown verified: an in-flight request completed with 200 after SIGTERM, and the process exited in 2.9 s.

## Accuracy (dev, 395 examples, real PRISM step 9000, original weights)

| Level | Top-1 | Top-3 | In-lexicon | Out-of-lexicon | Macro |
|---|---:|---:|---:|---:|---:|
| A per word (PRISM on) | 76.46% | 82.03% | 89.58% | 41.12% | 65.35% |
| A per word (PRISM off) | 74.43% | 80.76% | 88.89% | 35.51% | 62.20% |
| B sentence level | 76.46% | | 89.58% | 41.12% | |
| C public API | **76.46%** | | 89.58% | 41.12% | |

- A = B = C on 395/395.
- Sentence invariants hold on 395/395; 395/395 responses were HTTP 200.
- Against v0: **0 prediction differences, 0 regressions, 0 corrections.**
- v1.0 was a reliability release. The one experimental accuracy change (STAIR support) did not pass its acceptance rule.

## Docker deployment status

- `docker build` / `docker compose up` were **NOT EXECUTED**. `docker` 29.10.2 is installed, but `/var/run/docker.sock` is `root:docker`, this user is not in the `docker` group, and sudo needs a password.
- **What was verified instead:**
  - (1) `docker compose config` validates both compose files, including the required-variable guard.
  - (2) Container-equivalent run: exactly the files the Dockerfile copies (7.1 MB), started with the clean venv and the Dockerfile's CMD and environment.
  - That run gave: readiness 200 with **real PRISM** (step 9000, checkpoint sha256 `d53df1b0…` reported by the server), a mixed request with exact whitespace and PRISM provenance in the result, and no paths in any response.
- **Remaining action for the user** (one command each; see `DOCKER.md`):
  - `sudo usermod -aG docker $USER` (then log out and back in), or
  - prefix the commands with `sudo`, then run `PRISM_HOST_DIR=~/Desktop/PRISM SECRET_KEY=… docker compose -f deploy/docker-compose.cpu.yml up --build -d` and `curl -s localhost:8000/api/v1/health/ready`.

## Remaining limitations

1. Docker image build and run not verified here (above).
2. **Einstein-type errors remain.** Support-aware STAIR scoring cannot be validated on silver labels mined from the same glosses as the lexicon; a human-reviewed label slice is needed.
3. **Throughput is capped at ~6 requests/s** of dev sentences on this laptop. Inference is CPU-bound and serialized; more workers cost RAM without adding throughput. Latency rises linearly with queue depth; the queue is bounded (fast 503).
4. **About 18% of dev words still have no correct candidate** (unchanged from v0).
5. The held-out test and gold sets remain **NOT EVALUATED**, by instruction.
6. **A timed-out request keeps its worker until its thread finishes** (Python threads cannot be cancelled). The slot is not released early, so the CPU is never oversubscribed.
7. `/evaluation/*` (legacy benchmark endpoints) were not changed, and the legacy v1 pipeline (`src/transliteration.py`) is untouched.

See `CHANGELOG.md`, `INSTALLATION.md`, `DOCKER.md`, `API_TEST_REPORT.md`,
`WEBSOCKET_TEST_REPORT.md`, `PERFORMANCE_REPORT.md`, `CACHE_VALIDATION.md`,
`MIXED_LANGUAGE_VALIDATION.md`, `STAIR_SCORING_REPORT.md`, `INTEGRITY_REPORT.md`,
`REPRODUCIBILITY.md`, `metrics.json`.
