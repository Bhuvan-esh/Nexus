# API test report (HTTP)

Run: `TESTING=1 REDIS_PORT=1 pytest -q tests/` with PRISM replaced by a deterministic fake
(real-model checks are listed separately). Results: `test_results/final_suite.txt` and JUnit
`final_suite_junit.xml`.

**Totals:** 273 passed, 111 subtests passed, 0 failed (dev venv and clean venv).

## Routes

| Route | Behaviour |
|---|---|
| `POST /api/v1/transliterate` (also `/api/...`) | Shared service: validation, cache, gate, timeout, metrics |
| `POST /api/v1/transliterate/batch` | Up to `NEXUS_MAX_BATCH_ITEMS` items, each validated and cached; the first failing item returns an error naming its index |
| `GET /api/v1/health` | Liveness; never loads models |
| `GET /api/v1/health/ready` | Readiness: 503 while warming up, draining, or with `PRISM_REQUIRED=1` and PRISM unavailable |
| `GET /api/v1/engines` | Engine status, file names only |
| `GET /api/v1/metrics`, `/metrics/prometheus` | Metrics (no user text); 404 when disabled |

## Error contract

`{"error": {"code": "...", "message": "...", "request_id": "..."}}` plus an `X-Request-ID` header.
No input echo, no stack traces, no filesystem paths.

| Condition | Status | Code | Test |
|---|---|---|---|
| Text longer than 5,000 characters | 413 | `input_too_large` | `test_oversized_text_413_without_echo`, `test_end_to_end::test_validation_errors` |
| Batch item too long / too many items | 413 / 413–422 | `input_too_large` | `test_oversized_batch_item_and_too_many_items` |
| Empty text / wrong type / missing field | 422 | `invalid_request` | `test_empty_and_wrong_type` |
| Whitespace-only text | 200 | `empty-input` warning | `test_whitespace_only_is_accepted_and_reported_empty` |
| Malformed JSON | 422 | `invalid_request` | `test_malformed_json` |
| Unpaired surrogate (`\ud800`) | 422 | `invalid_unicode` | `test_unpaired_surrogate_is_rejected_cleanly` |
| Body over 4 MB (Content-Length **or chunked**) | 413 | `payload_too_large` | `test_body_size_limit_content_length_and_chunked` |
| Internal exception | 500 | `internal_error`, generic message | `test_internal_errors_are_generic` |
| At capacity / queue timeout | 503 + Retry-After | `busy` | `GateTests`, live load test C |
| Processing timeout | 504 | `timeout` | `test_request_timeout_releases_slot_only_when_work_ends` |
| Shutting down | 503 | `shutting_down` | `test_drain_rejects_new_work`, live SIGTERM test |

## Model initialisation and status

| Check | Result |
|---|---|
| 16 threads use PRISM for the first time at once | model loaded **once** (`test_concurrent_first_use_loads_the_model_once`) |
| Load failure | no exception, not retried in a loop, fallback scoring, reason = exception class only (`test_load_failure_falls_back...`) |
| Missing checkpoint + `PRISM_REQUIRED=1` | readiness 503, `reason: FileNotFoundError`, no directory path; requests still served with a `prism-unavailable` warning |
| Liveness does not load the model | ✅ |
| `/engines`, `/health`, `/health/ready` contain no `/home/` or `Desktop` | ✅ |
| Request-id header echoed or generated | ✅ |

## Live server (real PRISM)

`test_results/container_equivalent_smoke.txt`:
- readiness 200 with PRISM step 9000;
- a mixed request preserved whitespace exactly and carried PRISM provenance;
- `/engines` had no path leak;
- metrics counted the request.

`final_dev_eval/metrics.json`: 395/395 dev sentences returned HTTP 200 through `POST /api/v1/transliterate`, with top-1 76.46% (identical to v0).
