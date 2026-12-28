# CHANGELOG — NEXUS production improvement (2026-12-25)

All paths relative to `~/Desktop/Nexus-main`. Uncommitted (no commit, no push).
Full diff of modified tracked files: `integrity/source_changes.patch`.

## Modified files

| File | Change | Reason |
|---|---|---|
| `app/pipeline/preprocessor/language_detector.py` | + `TokenLanguageProfile`, `latin_word_language()`, `profile_tokens()`; `detect()` unchanged | Objective 1: token-level language identification |
| `app/pipeline/orchestrator.py` | + `route()` (token-level routing, hint handling); `process()` returns unchanged only when there is no Latin word; ZWNJ after a virama-final transliteration directly followed by a Kannada suffix; `engines.routing` in responses; + `warm_up()` | Objective 1 (critical bypass fix) and Objective 5 (cold start) |
| `app/api/v1/endpoints/stream.py` | WebSocket path uses `orchestrator.route()` instead of the whole-text Kannada gate; unused imports removed | Objective 1: second copy of the bypass |
| `app/db/cache.py` | `make_key`: NFC, case-preserving, versioned (`KEY_VERSION = "v2"`) | Stale pre-fix responses; `DNA`/`dna` collision |
| `app/main.py` | Lifespan calls `orchestrator.warm_up()` in a thread (skipped when `TESTING`, disabled by `NEXUS_WARMUP=0`, never blocks startup on error) | Objective 5: ~4–5 s first request → 56 ms |
| `app/pipeline/structural_intelligence/phonetic/phonetic_engine.py` | Adds spelling-informed readings as source `english_spelling:<g2p source>`; config `spelling_factor`, `spelling_o_factor`, `spelling_final_factor`, `spelling_enabled` | Objective 2 |
| `app/pipeline/structural_intelligence/phonetic/indic_romanization.py` | Optional final inherent *-a* (penalty 1.3) and *-u* after r/l (1.5) | Objective 2: Kannada vowel-final names |
| `app/pipeline/structural_intelligence/retrieval/stair_retriever.py` | `stats()` cached, invalidated in `_add_entry` (covers hot updates); returns copies | Objective 5: ~7 ms/request hotspot |
| `tests/test_cache.py` | Updated `test_make_key` to the new key format; + acronym and NFC tests | The old test asserted the case-folding bug |
| `tests/test_stair_retriever.py` | + `StairStatsCacheTests` | Cache invalidation and copy safety |

## New files

| File | Purpose |
|---|---|
| `app/pipeline/structural_intelligence/phonetic/spelling_reading.py` | Spelling-informed English reading (vowel-group alignment, reduced-vowel restoration, s → ಸ, final -a) |
| `tests/test_mixed_language.py` | Routing regression tests (pure kn/en, mixed, punctuation, numbers, URLs, empty input, whitespace, proper nouns, ZWNJ, hints, warm-up) |
| `tests/test_production_regression.py` | End-to-end REST + WebSocket suite, 13 categories, invariants, long input, cache case, routing metadata |
| `tests/test_candidate_generation.py` | Spelling reading, engine integration, bounded candidates, final-vowel option |
| `eval/pipeline_eval.py` | Production-faithful dev evaluation: per word (A), sentence (B), public API (C); caches evaluations |
| `eval/candidate_analysis.py` | Candidate recall and automatic miss taxonomy (refuses test/gold paths) |
| `eval/tune_candidates.py` | Train-only configuration sweep for candidate generation |
| `eval/fusion_cv.py` | Nested word-grouped CV fusion optimizer; writes experimental weights only to `--out` |
| `eval/benchmark_performance.py` | Latency / RSS / CPU / cProfile benchmark |
| `artifacts/production_improvement/20261225T204729/**` | This deliverable |

## Not changed (verified by hash)

`app/core/fusion_weights.json` (production weights), PRISM `best.pt` and all
checkpoints, tokenizer, dev/train/test/gold datasets, STAIR lexicon and
frequency files, `nexus/transliteration_dictionary.json`,
`src/candidate_generator.py`, all existing evaluation artifacts.
