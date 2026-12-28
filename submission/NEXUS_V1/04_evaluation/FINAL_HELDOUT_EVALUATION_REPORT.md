# NEXUS V1: Final Held-Out Test Evaluation Report

Date: 2026-12-26. Run: `artifacts/final_heldout/20261226T100717/` (run once; a `COMPLETED` marker blocks reruns).

## 1. Summary

| Metric (held-out **test**, 455 examples) | Value |
|---|---:|
| **Top-1 accuracy** (complete production pipeline, public API) | **76.92%** (350/455) |
| Top-1 95% bootstrap CI (10,000 resamples, seed 13) | 72.97% – 80.88% |
| **Top-3 accuracy** | **83.30%** |
| **Top-5 accuracy** | **83.96%** |
| **Mean reciprocal rank** | **0.8013** |
| In-lexicon top-1 (346 examples) | 88.73% |
| Out-of-lexicon top-1 (109 examples) | 39.45% |
| Macro top-1 (mean of in/out) | 64.09% |
| Character error rate on the target word | 7.56% |
| HTTP 200 responses | 455/455 |
| Sentence invariants (Kannada text, spans and order preserved) | 455/455 |

**Development vs held-out test (never mix these up):**

| | Dev (395, used for tuning) | **Held-out test (455, never used for tuning)** |
|---|---:|---:|
| Top-1 | 76.46% | **76.92%** |
| Top-3 | 82.03% | **83.30%** |
| Top-5 | 82.03% | **83.96%** |
| MRR | 0.7903 | **0.8013** |
| In-lexicon top-1 | 89.58% | **88.73%** |
| Out-of-lexicon top-1 | 41.12% | **39.45%** |
| PRISM top-1 gain (PRISM on − off) | +2.03 pts (6 corrections, 0 regressions) | **+0.00 pts (0 corrections, 0 regressions)** |
| CER, PRISM on / off | n/a | **7.56% / 8.17%** |

The overall accuracy carried over from dev to test: there is no sign of overfitting from tuning the fusion weights on dev.
**The PRISM top-1 gain measured on dev did not carry over.** On the test set, PRISM changed 22 top-1 outputs, and all
22 were wrong both with and without PRISM. In 14 of the 22 its choice was closer to the reference spelling (5 were further away),
so the CER fell from 8.17% to 7.56%. The exact-match top-1 did not change, and top-3 was 0.22 points lower with PRISM (83.30% vs 83.52%).
Project documents must report PRISM's held-out effect as *a lower character error rate with no top-1 change*, not as a +2% accuracy gain.

## 2. What was evaluated

- **Pipeline:** `eval/pipeline_eval.py`, the same script that produced the dev results. Every example is sent as the full Kannada
  sentence containing the English word to `POST /api/v1/transliterate` through the FastAPI app (FastAPI `TestClient`,
  in-process). The run covers normalization, routing, tokenization, Phonetic + STAIR candidates, two-pass PRISM context
  scoring, fusion and reconstruction. A prediction is correct when the output for the target word equals the reference
  spelling after NFC normalization with ZWJ/ZWNJ removed.
- **Levels:** A = per-word fusion of the exact evaluation the production pipeline computed, B = sentence level below routing,
  C = public API. A = B = C on 455/455.
- **PRISM:** real checkpoint, step 9000, `prism_available: true`.
- **Wrapper:** `eval/final_heldout_eval.py` (new and evaluation-only). `pipeline_eval.py` refuses test files by design. The wrapper
  lifts that guard once, after checking the frozen hashes below, and then writes a `COMPLETED` marker. No source code,
  weights, configuration or data were changed.

## 3. Pre-flight checks (all passed before the run)

| Check | Result |
|---|---|
| Test file exists, 455 examples, 455 unique ids | ✅ |
| Test file unchanged | ✅ sha256 `9a4a432b…`. Size, mtime and inode are identical to the integrity records of 25 Dec. No diff against Git HEAD. |
| PRISM checkpoint | ✅ `d53df1b0…` (step 9000) |
| Tokenizer | ✅ `2a01311a…` |
| Fusion weights | ✅ `app/core/fusion_weights.json` `2973ad44…`. Its provenance shows they were tuned on dev only. The file contains no test metrics. |
| STAIR inputs | ✅ `attested_lexicon.json` `40c00bd2…` and `kannada_word_frequencies.tsv.gz` `755d2ea5…`, both built from the corpus **train** split only (`eval/build_transliteration_sets.py`) |
| Test labels used in training, candidate generation or tuning | ✅ None found. `pipeline_eval.py` and `candidate_analysis.py` refuse test paths. The fusion weights and STAIR lexicon come from dev and train data. |
| Previous test evaluation | ✅ None. The only references to `translit_test` in `artifacts/` and `../PRISM/artifacts/` are integrity stat files (size and mtime). `eval/results/fusion_report.json` (written by `fusion_eval.py report`) does not exist. `eval/.cache/` holds dev caches only. |
| Exact duplicate rows in test | ✅ 0 |
| Same sentence in dev / train | 0 / **1** (“Islam”). That is 0.2% of the test set, it is flagged here, and it is not material. |
| English word types shared with train | 269 of 362 test types. This is expected and by design: the test set is document-split from the corpus, and the `in_attested_lexicon` flag (346 in / 109 out) reports this overlap separately. |

## 4. Runtime and latency

| | Value |
|---|---:|
| PRISM load | 1.0 s |
| Total (455 sentences, levels A+B+C) | 88.8 s |
| API latency mean / P50 / P95 | 192.5 / 123.5 / 464.0 ms |
| API latency min / max | 28.7 / 3,564.6 ms |
| Peak RSS | 1,020 MB |

Measured on the CPU only (Intel i7-1270P, 4 PRISM threads), in a single process.

## 5. Error analysis (105 wrong of 455)

| Error type | Count | Share of errors |
|---|---:|---:|
| **No correct candidate** (the reference spelling was not generated or retrieved) | 71 | 68% |
| **Ranking error** (the reference was in the pool but not ranked first) | 34 | 32% |
| → reference ranked 2nd | 24 | |
| → reference ranked 3rd–5th | 8 | |
| → reference ranked 9th–10th | 2 | |
| Wrong and out-of-lexicon / in-lexicon | 66 / 39 | |
| Wrong, but within **1 character edit** of the reference | 47 | 45% |

Coverage: the reference spelling is in the fused candidate pool for 84.4% of the examples (Phonetic 60.7%, Phonetic top 7: 55.4%, STAIR 70.8%).
The mean pool size is 10.3. So the top-1 ceiling with the current candidate generators is 84.4%.

**Patterns seen (examples from `per_example.jsonl`):**

1. **Short vs long vowel and aspiration variants.** Both forms are found in real Kannada text:
   Auto ಅಟೋ / ಆಟೋ, Area ಏರಿಯ / ಏರಿಯಾ, Mikko ಮಿಕ್ಕೊ / ಮಿಕ್ಕೋ, Broadway ಬ್ರಾಡ್ವೆ / ಬ್ರಾಡ್ವೇ, Khaby ಖಾಬಿ / ಕಾಬಿ.
2. **ಶ / ಷ and ಮ್ / ಂ variants:** National ನ್ಯಾಶನಲ್ / ನ್ಯಾಷನಲ್, Instagram ಇನ್ಸ್ಟಾಗ್ರಾಂ / ಇನ್ಸ್ಟಾಗ್ರಾಮ್.
3. **Reference labels that are not plain transliterations** (silver-label noise). Examples: Hospital → ಆಸ್ಪತ್ರೆಯಲ್ಲಿ
   (a Kannada word with a case ending), DSTN → ಎಸ್ಟಿಎನ್ (missing letter), Ishikawa → ಇಶಿಕವಾವ.
4. **Foreign names that are not English** (Spanish, Russian, French, Japanese): Puebla, Toluca, Tikhonova, amoureuse, camaraderie.
   The English phonetic engine reads them with English rules.
5. **Dental vs retroflex T** in foreign names: Tikhonova ತಿ / ಟಿ, Toluca ತೋ / ಟೊ.
6. **Real errors:** Management ಮ್ಯಾನೇಜೆಂಟ್ (a dropped ಮ್), Breakthrough ಬ್ರೇಕ್ಥ್ (a truncated reading).

The labels are *silver*: they were mined from `<Kannada> (<English>)` glosses in the corpus and not individually verified. Some
errors above are acceptable variants, so the true accuracy is likely somewhat higher. That cannot be claimed without a human review.
The 100-example `translit_test_reviewed.jsonl` was **not** evaluated in this run.

## 6. Files

| File | Content |
|---|---|
| `artifacts/final_heldout/20261226T100717/metrics.json` | All metrics (levels A, B, C, coverage, PRISM contribution, runtime) |
| `artifacts/final_heldout/20261226T100717/per_example.jsonl` | 455 rows: prediction, reference, ranks, top-10 candidates with features and sources |
| `artifacts/final_heldout/20261226T100717/evaluations.pkl` | Captured engine evaluations (for offline analysis only; must not be used for tuning) |
| `artifacts/final_heldout/20261226T100717/frozen_inputs.sha256` | Hashes of the frozen inputs, re-checked after the run (identical) |
| `artifacts/final_heldout/COMPLETED` | One-run marker |
| `eval/final_heldout_eval.py` | The wrapper used |

**These results must not be used to change weights, candidates or STAIR in V1.** Any change made after looking at them
would turn the test set into a second dev set.
