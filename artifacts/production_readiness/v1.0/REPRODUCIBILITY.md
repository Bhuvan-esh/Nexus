# Reproducibility — NEXUS v1.0

All commands run from `~/Desktop/Nexus-main`. Environment setup: `INSTALLATION.md`.
`$OUT` is any new directory. The tools read dev/train data only and refuse test/gold paths.

## Launch

```bash
. .venv/bin/activate
export PRISM_HOME=~/Desktop/PRISM NLTK_DATA=~/nltk_data     # or the directory used in INSTALLATION.md
python scripts/check_env.py                                 # "environment OK"
uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 1 --timeout-graceful-shutdown 30
curl -s localhost:8000/api/v1/health/ready
curl -s -X POST localhost:8000/api/v1/transliterate -H 'Content-Type: application/json' \
     -d '{"text": "ನಿನ್ನೆ Rahul ಬೆಂಗಳೂರಿಗೆ ಬಂದ"}'
curl -s localhost:8000/api/v1/metrics
```

Docker: `DOCKER.md`.

## Tests

```bash
TESTING=1 REDIS_PORT=1 python -m pytest -q tests/                      # 273 passed, 111 subtests
PRISM_ENABLED=1 TESTING=1 REDIS_PORT=1 python -m pytest -q \
    tests/test_mixed_language.py tests/test_text_preservation.py tests/test_candidate_generation.py   # real PRISM
TESTING=1 python artifacts/production_readiness/v1.0/mixed_language/run_cases_v1.py $OUT/cases.json  # 12/12
```

## Dev evaluation (A per word / B sentence / C public API)

```bash
python eval/pipeline_eval.py --data eval/data/translit_dev.jsonl --out $OUT    # top-1 76.46%, recall 82.03%
```

## STAIR support experiment

```bash
TESTING=1 python eval/stair_support_eval.py --out $OUT --dev-evaluations $OUT/evaluations.pkl
# the first run computes 3,000 train evaluations with real PRISM (~6 min), cached as train_evaluations.pkl
```

## Performance

```bash
python eval/benchmark_performance.py --out $OUT --label run --limit 200 --warmup
# live load test against a running server (PID for CPU/RSS sampling):
python eval/load_test.py --url http://127.0.0.1:8000 --pid <uvicorn pid> --out $OUT/load.json --levels 1,2,4,8,16 --requests 48 --isolation
# overload behaviour: start the server with NEXUS_MAX_CONCURRENCY=2 NEXUS_MAX_QUEUE=4, then --levels 32 --requests 64
```

## Clean install verification (what was run)

```bash
export UV_CACHE_DIR=/tmp/clean/uvcache            # fresh cache: real downloads
uv venv --python 3.12 /tmp/clean/venv
uv pip install --python /tmp/clean/venv/bin/python --index-url https://download.pytorch.org/whl/cpu "torch>=2.4,<3"
uv pip install --python /tmp/clean/venv/bin/python -r requirements-dev.txt
HOME=/tmp/clean/home NLTK_DATA=/tmp/clean/nltk_data /tmp/clean/venv/bin/python -m nltk.downloader \
     -d /tmp/clean/nltk_data averaged_perceptron_tagger averaged_perceptron_tagger_eng cmudict
HOME=/tmp/clean/home NLTK_DATA=/tmp/clean/nltk_data /tmp/clean/venv/bin/python scripts/check_env.py
HOME=/tmp/clean/home NLTK_DATA=/tmp/clean/nltk_data TESTING=1 REDIS_PORT=1 /tmp/clean/venv/bin/python -m pytest -q tests/
```

## Methodology notes

* Dev = 395 examples (English word inside real Kannada context, silver labels from corpus
  glosses). Results across different datasets or sessions are never compared as if
  equivalent: latency was compared with a same-session A/B of the v0 code.
* Accuracy is identical to v0 by construction, which was checked: 0 prediction differences
  on 395 examples.
* All protected-artifact hashes: `integrity/`.
