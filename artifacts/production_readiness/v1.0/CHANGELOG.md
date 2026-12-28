# CHANGELOG — NEXUS Production Readiness v1.0

Uncommitted (no commit, no push). Paths are relative to `~/Desktop/Nexus-main`.
Pre-change backups: `backups/pre_v1_worktree.tar.gz` (code and config) and
`backups/pre_v1_uncommitted.patch`. Full diff: `integrity/source_changes.patch`.

## Modified files

| File | Change | Objective |
|---|---|---|
| `app/main.py` | `RequestGuardMiddleware` (request id, body limit incl. chunked); sanitized handlers for validation errors (no input echo; 413 `input_too_large`, 422 `invalid_unicode` / `invalid_request`) and unhandled errors; lifespan drain on shutdown; version 1.0.0 | 3, 9, 10 |
| `app/api/v1/endpoints/transliterate.py` | REST + batch delegate to the shared service; structured error responses with Retry-After | 3, 4 |
| `app/api/v1/endpoints/stream.py` | Both WebSockets use the shared service (size limit, JSON-object check, validation, gate, errors as events, connection kept); sanitized PRISM status; original-text tokenization via `orchestrator.prepare` | 3, 8 |
| `app/api/v1/endpoints/health.py` | `/health` liveness (never loads models); `/health/ready` readiness (warming up, draining, `PRISM_REQUIRED`); `/metrics`, `/metrics/prometheus` | 1, 9 |
| `app/core/config.py` | Settings: input/batch/WebSocket limits, concurrency gate, timeouts, cache TTL and byte budget, Redis enable/retry, metrics switch, `NEXUS_LOG_INPUT_TEXT` | 3, 4, 5, 9 |
| `app/db/cache.py` | Rewritten: fingerprinted exact-text keys (`v3`), TTL on LRU, byte budget, JSON copies, thread lock, Redis reconnect with backoff, prefix-scoped clear, counters | 5 |
| `app/pipeline/orchestrator.py` | `prepare()` (original-text tokens); output = original text with Latin spans replaced (no NFC/collapse of other text); reverse ZWNJ rule; engine form of a word (curly apostrophe); `pipeline_fingerprint()`; path-free `engine_status()`; cache fingerprint registration | 5, 8, 9 |
| `app/pipeline/postprocessor/fusion.py` | Optional support-aware STAIR discount (`stair_support_beta`, `stair_support_mode`, `stair_support_min_p`); default 0 = original behaviour | 7 |
| `app/pipeline/structural_intelligence/attention/prism_adapter.py` | `_load_scorer()` refactor; checkpoint sha256; load/inference metrics; `loaded`/`load_attempted`/`fingerprint()` without loading; `public_status()` without paths or exception text; runtime-failure reason recorded; `PRISM_REQUIRED` | 1, 3, 4, 5, 9 |
| `app/schemas/request.py` | Limits from settings; every batch item length-checked | 3 |
| `app/schemas/response.py` | `cache_hit` field | 5 |
| `Dockerfile` | Rewritten for Python 3.12 CPU; NLTK data at build; PRISM mounted; Python health check; startup environment check; one worker; graceful-shutdown timeout | 1 |
| `docker-compose.yml` | `nexus-api`: PRISM read-only mount, `PRISM_REQUIRED`, readiness health check, stop grace period; dropped the obsolete `version:` key | 1 |
| `requirements.txt` | Runtime-only, bounded versions; **added `pyarrow`** (PRISM needs it); removed unused / optional packages | 2 |
| `tests/test_cache.py` | Rewritten for v1.0 cache semantics (24 tests) | 5 |
| `tests/test_end_to_end.py` | Oversized text now expects 413 `input_too_large` and no echo (previously 422) | 3 |
| `tests/test_mixed_language.py`, `tests/test_production_regression.py` | Helpers follow the v1.0 contract (original text tokenized; whitespace preserved exactly) | 8 |

## New files

| File | Purpose |
|---|---|
| `app/services/transliteration_service.py`, `app/services/__init__.py` | Shared validation, cache, bounded concurrency gate, timeouts, errors, drain |
| `app/core/metrics.py` | Thread-safe metrics registry (no user text) |
| `scripts/check_env.py` | Dependency, NLTK and PRISM model validation (`--startup`, `--json`) |
| `scripts/healthcheck.py` | Standard-library health probe for containers |
| `deploy/docker-compose.cpu.yml` | Minimal CPU deployment (API + Redis, PRISM mounted) |
| `.dockerignore` | Small build context |
| `requirements-dev.txt`, `requirements-optional.txt`, `requirements.lock.txt` | Dependency split and lock from a clean install |
| `eval/load_test.py` | Concurrent load test with server CPU/RSS sampling |
| `eval/stair_support_eval.py` | Leave-one-out train + dev evaluation of the STAIR support discount |
| `tests/test_api_reliability.py` | 27 API/WebSocket/gate/loading/metrics tests |
| `tests/test_text_preservation.py` | 10 tests / 19 edge-case subtests |
| `tests/test_stair_support.py` | 11 tests |

## Behaviour changes (intended)

* Output keeps the input's whitespace and Kannada code points exactly; previously they were collapsed and NFC-normalized.
* Oversized text returns 413 instead of 422. Error bodies are `{"error": {"code", "message", "request_id"}}`.
* `/engines` and readiness show file names only (no directories). `/health` no longer triggers model loading.
* The frontend WebSocket's empty-input reply is `{"type":"done","final":"","total_ms":0,"summary":{}}` (canonical keys).
* Cache keys changed (`v3`), so old cached entries are ignored and expire.

## Unchanged (verified by hash)

`app/core/fusion_weights.json`, PRISM `best.pt` and all checkpoints, tokenizer, all datasets,
STAIR data files, every previous evaluation artifact, and the whole v0 deliverable.
