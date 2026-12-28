# Cache validation

Implementation: `app/db/cache.py` (key version `v3`). Tests: `tests/test_cache.py` (24 tests),
plus cache checks in `tests/test_api_reliability.py` and `tests/test_production_regression.py`.

## Key design

`trans:v3:<pipeline fingerprint>:<language hint>:<sha256 of the exact text>`

- **Exact text.** No strip, no case folding, no Unicode normalization, because the output
  preserves the input's whitespace and code points and the pipeline is case-sensitive.
- **The text is hashed**, never stored in the key.
- **The pipeline fingerprint** (`PipelineOrchestrator.pipeline_fingerprint`) hashes:
  - the PRISM checkpoint **content** sha256, tokenizer sha256, PRISM availability and scoring method;
  - the fusion weights, including the STAIR-support parameters;
  - the phonetic engine configuration and romanization penalties;
  - the STAIR index state (entry counts, tiers, attested-confidence version, frequency lexicon size).

  Any change gives new keys, so stale entries are never served and they expire by TTL.

## Results

| Requirement | Result | Evidence |
|---|---|---|
| `DNA` vs `dna` | different keys and different outputs (ಡಿಎನ್ಎ vs the word reading) | `test_case_punctuation_whitespace_and_unicode_form_are_distinct`, `test_production_regression::test_cache_key_respects_case` |
| Different capitalization / punctuation / whitespace / Unicode form | 10 variants → 10 distinct keys | same test |
| Mixed Kannada-English inputs | exact-text keys; `Rahul` ≠ `rahul` | `test_mixed_language_text_keys` |
| Changed model version / tokenizer | fingerprint changes | `test_model_or_tokenizer_change_changes_fingerprint` |
| Changed fusion configuration | fingerprint changes | `test_fusion_weight_change_changes_fingerprint` |
| STAIR hot update (adaptive learning) | fingerprint changes | `test_stair_update_changes_fingerprint` |
| The fingerprint never loads the model | ✅ | `test_prism_fingerprint_does_not_load_model` |
| Cache expiration | LRU TTL enforced (previously the LRU never expired); Redis `SET ... EX` | `test_ttl_expiry` |
| Memory bound | count **and** byte budget (`NEXUS_CACHE_MAX_MB=64`) | `test_byte_budget_bounds_memory`; soak: 1,580 entries = 35.7 MB |
| Concurrent access | 8 threads × 300 operations + 200 concurrent async operations, no errors, size bound kept | `test_concurrent_access_threads_and_tasks` |
| Returned values are copies (callers mutate them) | ✅ (previously the WebSocket path wrote `cache_hit` into the stored dict) | `test_set_get_copies` |
| Redis unavailable | requests succeed from the LRU; error counted; marked disconnected | `test_redis_unavailable_falls_back_to_lru` |
| Redis recovery | reconnects after `REDIS_RETRY_SECONDS` and writes to Redis again (previously never retried) | `test_redis_recovery_reconnects_after_backoff` |
| Redis hit backfills the LRU | ✅ | `test_redis_hit_backfills_lru` |
| `clear()` | deletes only `trans:*` keys; **never FLUSHDB** (the old code wiped the whole shared database) | `test_clear_never_flushes_the_shared_database` |
| Cache hit returns an identical response with `cache_hit: true` | ✅ | `test_cache_hit_flag_and_identical_output` |
| Metrics | hit rate, hits (LRU/Redis), misses, expired, errors, reconnects, bytes; no keys or text | `test_snapshot_has_hit_rate_and_no_keys`, `/api/v1/metrics` |

Redis was tested with a fake client implementing the async API: down, recovered, scan and
flush tracking. A real Redis server was not available on this machine (no Docker access).
