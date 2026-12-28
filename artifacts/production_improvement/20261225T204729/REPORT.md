# NEXUS production improvement — report

Date: 2026-12-25. Scope: `~/Desktop/Nexus-main` (code) with `~/Desktop/PRISM`
read-only. PRISM `best.pt` step 9000 (sha256 `d53df1b0…`), tokenizer
`2a01311a…`. Development data only (`eval/data/translit_dev.jsonl`, 395
examples; `translit_train.jsonl` for rule development). The test set and the
team gold set were **never read**. Nothing was committed or pushed.

## Executive summary

| | Before | After |
|---|---:|---:|
| **Complete production pipeline, dev top-1** (public API) | **1.77%** (7/395) | **76.46%** (302/395) |
| Dev sentences routed correctly (English word reached the engines) | 15/395 | 395/395 |
| Per-word top-1 (PRISM on) | 75.19% | 76.46% |
| Per-word macro top-1 | 63.02% | 65.35% |
| Out-of-lexicon top-1 | 36.45% | 41.12% |
| Top-3 / Top-5 | 79.49% / 79.49% | 82.03% / 82.03% |
| MRR | 0.7726 | 0.7903 |
| Candidate recall (gold among candidates) | 79.49% | 82.03% |
| Phonetic-engine recall | 57.22% | 62.78% |
| PRISM corrections / regressions | 6 / 0 | 8 / 0 |
| First request after start | ~4.1–5.4 s | 56 ms (warm-up at startup) |
| Warm latency per Latin word (PRISM on, 4 threads) | 114 ms | 110 ms |
| Peak RSS (pipeline process) | ~690 MB | ~683–688 MB |
| Test suite | 162 passed | 207 passed (0 failures) |
| Protected files changed | | none (51/51 hashes identical) |

The decisive fix is mixed-language routing. Before, NEXUS returned almost
every realistic Kannada sentence with an English word unchanged. Candidate
generation raised recall by +2.5 pp (pool) and +5.6 pp (phonetic). Re-tuned
fusion weights did **not** generalize under nested cross-validation, so the
original weights remain in production, unchanged. Profiling-driven hardening
removed the cold-start delay and a per-request hotspot.

## 1. Problems discovered

1. **Whole-text language gate (critical).** `PipelineOrchestrator.process()` (and
   the WebSocket path `stream._pipeline_events`) asked `LanguageDetector.detect()`
   for one label for the whole text. A Kannada sentence with an English name has
   ≥ 80% Kannada letters, so it was labelled `kn` and returned unchanged. On dev,
   380/395 sentences were bypassed, giving end-to-end top-1 of 1.77%.
2. **Cache key folded case and had no version.** `HotCache.make_key` lower-cased
   the text, but the pipeline is case-sensitive (`DNA` → ಡಿಎನ್ಎ vs `dna`). Without
   a version, stale pre-fix responses would have kept being served from Redis or
   the LRU after the fix.
3. **Missing candidates (20.5% of dev).** The engine never used English spelling,
   yet Kannada loanword orthography follows Indian-English spelling pronunciation
   (Bipolar → ಬೈಪೋಲಾರ್, medicine → ಮೆಡಿಸಿನ್). Romanized Indian words never received
   a Kannada vowel ending (Sagar → ಸಾಗರ). About 21% of the misses are
   unfixable: label noise, translations, inflected golds (see
   `candidate_analysis/TAXONOMY.md`).
4. **Fusion weights from step 1000.** They were tuned with the step-1000
   checkpoint and the current dev SHA did not match their provenance.
5. **Per-request hotspot.** `STAIRRetriever.stats()` walked every lexicon entry on
   every request (about 7 ms; 2.4 M dict lookups per 200 requests).
6. **Cold start.** The first request took ~4–5 s: lazy PRISM forward warm-up, a
   737k-type frequency lexicon and the g2p-en model.

## 2. Changes implemented

**Objective 1: mixed-language routing.**
- `LanguageDetector.profile_tokens()` labels every word token (`kn`, `en`, `kn-Latn`) and returns a `TokenLanguageProfile`.
- Routing is per token: Kannada-script words are never changed, every Latin-script word is transliterated, and protected spans (numbers, URLs, e-mails, punctuation) pass through.
- A text is returned unchanged only if it has no Latin word at all.
- Kannada plus Latin words gives the label `mixed`.
- `PipelineOrchestrator.route()` is shared by REST and WebSocket.
- An explicit `source_language` hint is reported but no longer suppresses transliteration (with a warning for `kn`).
- A transliterated word that ends in virama and is directly followed by a Kannada suffix gets ZWNJ (`Rahulನ` → `ರಾಹುಲ್‌ನ`), so it does not fuse into a conjunct.
- Response `engines.routing` reports the profile.
- The cache key is now NFC, case-preserving and versioned (`v2`).

**Objective 2: candidate generation.** A new source,
`phonetic/spelling_reading.py`, gives the spelling-informed English reading
(three variants with provenance `english_spelling:*`). `indic_romanization`
gains an optional Kannada final vowel. Both settings were chosen on the train
split only. No dictionary entries were added.

**Objective 3: fusion.** A reproducible nested-CV optimizer
(`eval/fusion_cv.py`) runs on step-9000 production evaluations. Production
weights are unchanged; the experimental weights are saved separately.

**Objective 4: validation.** `eval/pipeline_eval.py` evaluates per word (A),
sentence level (B) and the complete public API (C) in one pass, with sentence
invariants. New regression suites:
- `tests/test_mixed_language.py`
- `tests/test_production_regression.py` (REST and WebSocket, 13 categories)
- `tests/test_candidate_generation.py`
- stats-cache and warm-up tests

**Objective 5: performance.**
- `stats()` is cached and invalidated on every index change.
- `PipelineOrchestrator.warm_up()` runs from the FastAPI lifespan. It's skipped under `TESTING` and can be disabled with `NEXUS_WARMUP=0`.
- `eval/benchmark_performance.py` added.

## 3. Architecture changes

```
text → KannadaNormalizer → AksharaTokenizer
     → LanguageDetector.profile_tokens (per-token labels)        [NEW: replaces whole-text gate]
     → route(): no Latin words? → return unchanged; else per Latin word:
         Engine 1 phonetic: G2P reading + Indian romanization (+ final vowel option) [EXTENDED]
                            + spelling-informed English reading                     [NEW]
         Engine 3 STAIR (verified / attested / exonym + frequencies; stats cached)   [CACHED]
         Engine 2 PRISM (top-7 phonetic + STAIR, two-pass context)                   [unchanged]
         Fusion (original weights)                                                   [unchanged]
     → reconstruction (+ ZWNJ before attached Kannada suffix)                        [NEW]
App startup: warm_up() loads PRISM, frequency lexicon, g2p-en                         [NEW]
```

## 4. Final evaluation (dev, 395 examples, real PRISM step 9000, original weights)

| Level | Top-1 | In-lexicon (288) | Out-of-lexicon (107) | Macro |
|---|---:|---:|---:|---:|
| A per word, PRISM on | 76.46% | 89.58% | 41.12% | 65.35% |
| A per word, PRISM off | 74.43% | 88.89% | 35.51% | 62.20% |
| B sentence level | 76.46% | 89.58% | 41.12% | n/a |
| C complete production (POST /api/v1/transliterate) | 76.46% | 89.58% | 41.12% | n/a |

- **Consistency:** A = B = C on 395/395.
- **Sentence invariants:** Kannada and protected text unchanged, every Latin word transliterated, order kept, no deletion or duplication: 395/395.
- **HTTP 200:** 395/395.
- **Detected language:** 394 `mixed`, 1 `kn-Latn` (before: 380 `kn`).

**Fusion optimization (Objective 3).**

| Method | Macro top-1 | Top-1 |
|---|---:|---:|
| Current weights, full dev | 65.35% | 76.46% |
| PRISM disabled | 62.20% | 74.43% |
| Nested-CV tuned (5 word-grouped folds × 3 seeds) | 64.09% | 75.19% |
| Gain vs current (bootstrap 95% CI by word) | −1.26 pp [−2.48, −0.28] | −1.27 pp |
| Full-dev experimental weights, in-sample | 65.94% | 76.46% (4 corrections, 4 regressions) |

Decision rule (fixed beforehand): adopt only if the nested-CV macro gain is
≥ 1 pp with CI lower bound > 0 and no micro drop. **Not adopted.** The
in-sample changes are spelling-convention ties (ಕೊರೊನಾ/ಕೊರೋನಾ,
ಪ್ರಿಯಾಂಕ್/ಪ್ರಿಯಾಂಕ). Note: the current weights were themselves tuned on
this dev set at step 1000, so their dev score is also optimistic.

**Mixed-language cases (real PRISM):** 12/12 pass
(`mixed_language_tests/results.json`).

## 5. Performance (Lenovo T14 Gen 3, i7-1270P, 16 threads, CPU only)

| Measure | Value |
|---|---|
| Import / PRISM load | 0.4 s / 1.5–2.2 s |
| Startup warm-up (new) | 4.3 s (frequency lexicon 0.8 s, first inference 3.5 s) |
| First request: without / with warm-up | 4,118–5,439 ms / **56 ms** |
| Warm latency (200 dev sentences, process()) | mean 207–213 ms, P50 140–144 ms, P95 521–535 ms |
| Warm latency per Latin word | 110–113 ms (114 ms before the stats fix) |
| API latency in full dev eval | P50 164 ms, P95 527 ms |
| CPU utilization | 4.0 cores (PRISM_THREADS=4) |
| RSS: after import / after PRISM / peak | 50 MB / 358 MB / ~690 MB (API eval process with TestClient: 1.05 GB) |

- **Where the time goes:** PRISM's forward pass is 93% of warm time. Latency is linear in the number of Latin words (the 3.5 s maximum is an 18-word sentence).
- **Thread sweep:** 2–4 threads are best, and 4 (the default) has the best P95. Six or more threads are slower.
- **Dynamic int8 quantization was rejected:** it's 1.26× faster but changes 2/395 PRISM top-1 choices and 55/395 rankings.
- **No accuracy-affecting optimization was made.**

## 6. Remaining limitations

1. **Weak STAIR attestations override strong phonetic and frequency evidence.**
   With α_phonetic = 0 and β = 0.8, a once-attested spelling (Einstein → ಐನ್ಸೆನ್,
   L = 0.54) beats the correct corpus-frequent ಐನ್ಸ್ಟೈನ್. Dev-tuned weights don't
   generalize, so fixing this needs more labelled data (or a reviewed slice) to
   validate a support-aware STAIR confidence.
2. **About 17.97% of dev words still have no correct candidate.** Around 21% of
   those are unfixable label noise, translations or inflected golds. Long vowels and
   retroflexes in names are not predictable from spelling.
3. **The per-word top-1 gain from candidate generation is narrow on dev** (+5
   examples, one word family). Recall gains and the 3,000-pair train proxy
   (+2.0 pp) are the broader evidence.
4. **Normalization collapses repeated spaces and blank lines and straightens
   curly quotes** (pre-existing, intended). The raw text is kept in `input_text`.
5. **The legacy v1 pipeline (`src/transliteration.py`, root `main.py`,
   `src/api.py`) was not changed.** It is not the production entry point
   (`app.main:app`).
6. **The held-out test set and gold set: NOT EVALUATED** (forbidden in this phase).
   All numbers are dev numbers, partly used for design; the unbiased estimate needs
   one authorized test run.
7. **The Docker image still does not include PRISM**, so it runs with PRISM
   unavailable unless `PRISM_HOME` is mounted.
8. **Silver labels** (corpus glosses, about 93% pair precision) limit how far
   dev accuracy can be interpreted.

See `CHANGELOG.md` (files), `REPRODUCIBILITY.md` (commands),
`integrity/INTEGRITY_REPORT.md` (hashes), `metrics.json` (all numbers).
