# Reproducibility

## Environment

* Ubuntu, CPU only (measured on Lenovo ThinkPad T14 Gen 3, i7-1270P, 16 threads).
* NEXUS virtualenv `~/Desktop/Nexus-main/.venv` (Python 3.12, torch 2.16.0+cpu,
  sentencepiece 0.2.3; see `requirements.txt`).
* PRISM project at `~/Desktop/PRISM` (sibling directory, the default `PRISM_HOME`):
  `artifacts/prism-s-v1/best.pt` (step 9000, sha256 `d53df1b0…`) and
  `artifacts/tokenizer_v2/prism_kn16k.model` (`2a01311a…`).
* Defaults: `PRISM_THREADS=4`, `PRISM_PLL_VARIANT=word_l2r`, `PRISM_NORMALIZATION=sum`,
  production weights `app/core/fusion_weights.json` (sha256 `2973ad44…`).

All commands run from `~/Desktop/Nexus-main`. `$OUT` is any new directory.
The evaluation tools read only dev/train data and refuse test/gold paths.

## Tests

```bash
TESTING=1 REDIS_PORT=1 .venv/bin/python -m pytest -q tests/          # 207 passed, 92 subtests
```

`tests/conftest.py` disables real PRISM for unit tests (fake scorer). The
real-checkpoint tests (`tests/test_prism_integration.py`) run automatically when
the checkpoint exists. `REDIS_PORT=1` keeps tests off any shared Redis.

## Mixed-language cases with the real model

```bash
TESTING=1 .venv/bin/python artifacts/production_improvement/20261225T204729/mixed_language_tests/run_cases.py $OUT/results.json
```

## Complete-pipeline dev evaluation (A per word, B sentence, C public API)

```bash
.venv/bin/python eval/pipeline_eval.py --data eval/data/translit_dev.jsonl --out $OUT
# optional: --weights <json> to evaluate other fusion weights without touching production
```

Method: each dev example is the sentence `left_context + English word +
right_context`, posted to `POST /api/v1/transliterate`. Correct means the word
result at the target token equals the gold spelling after NFC and joiner
removal. A recording coordinator captures the exact evaluation production
computed, so A/B/C are computed from one pass.

## Candidate analysis and train-only selection

```bash
TESTING=1 PRISM_ENABLED=0 .venv/bin/python eval/candidate_analysis.py --data eval/data/translit_dev.jsonl --out $OUT --label dev
TESTING=1 PRISM_ENABLED=0 .venv/bin/python eval/candidate_analysis.py --data eval/data/translit_train.jsonl --out $OUT --label train_sample3000 --sample 3000 --unique-pairs
TESTING=1 PRISM_ENABLED=0 .venv/bin/python eval/tune_candidates.py --out $OUT          # train split only
```

To reproduce the "before" candidate numbers, disable the two additions:
`PhoneticConfig(spelling_enabled=False)` and set
`indic_romanization.FINAL_INHERENT_A_PENALTY = FINAL_U_PENALTY = 99`
(the `baseline` config in `tune_candidates.py`).

## Fusion optimization (nested CV)

```bash
TESTING=1 PRISM_ENABLED=0 .venv/bin/python eval/fusion_cv.py \
  --evaluations $OUT/evaluations.pkl --out $OUT/fusion       # evaluations.pkl from pipeline_eval.py
```

Grid: simplex step 0.05 over (P, L, F, X) × T ∈ {0.5, 1, 2, 4} × STAIR-only
factor ∈ {0, 0.5, 1}. Objective: macro top-1, then MRR, then L1 distance to the
current weights. Outer CV: 5 folds grouped by English word, seeds 0–2.
Bootstrap: 5,000 resamples of English words, seed 13. The production weights
file is never written.

## Performance

```bash
.venv/bin/python eval/benchmark_performance.py --out $OUT --label run --limit 200 [--warmup] [--profile]
for t in 1 2 4 6 8 12; do PRISM_THREADS=$t .venv/bin/python eval/benchmark_performance.py --out $OUT --label threads_$t --limit 120; done
```

## Launching NEXUS

```bash
cd ~/Desktop/Nexus-main
.venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000      # warm-up runs at startup (NEXUS_WARMUP=0 to skip)
curl -s -X POST localhost:8000/api/v1/transliterate -H 'Content-Type: application/json' \
     -d '{"text": "ನಿನ್ನೆ Rahul ಬೆಂಗಳೂರಿಗೆ ಬಂದ"}'
```

Frontend (optional): `cd frontend && npm install && npm run dev`.
