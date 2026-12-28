# Installation (clean Ubuntu, CPU only)

Verified on 2026-12-25 with a brand-new environment:
- Python 3.12.16, created by `uv`;
- an **empty HOME** (no `~/nltk_data`, no user site-packages);
- a **fresh package cache**.

Result: `scripts/check_env.py` OK and **273 tests passed**
(`test_results/clean_install_log.txt`, `clean_env_suite.txt`, `clean_env_check_env.txt`).

## Requirements

* Ubuntu (or any Linux), x86-64, about 2 GB RAM free for one NEXUS process (peak ~0.7–1.0 GB under load).
* Python **3.10–3.12** (tested: 3.12). No GPU/CUDA needed.
* About 1 GB of disk for the virtual environment (CPU torch is about 700 MB).
* The PRISM project (code in `src/prism`, `artifacts/prism-s-v1/best.pt`, `artifacts/tokenizer_v2/prism_kn16k.model`).

## Steps

```bash
cd ~/Desktop/Nexus-main
python3.12 -m venv .venv            # or: uv venv --python 3.12 .venv
. .venv/bin/activate
# 1. CPU torch FIRST (the default index would download CUDA wheels)
pip install --index-url https://download.pytorch.org/whl/cpu "torch>=2.4,<3"
# 2. NEXUS runtime (+ tests); add -c requirements.lock.txt for the exact verified versions
pip install -r requirements-dev.txt
# 3. NLTK data for g2p-en. NLTK_DATA must be set for the download:
#    nltk>=3.10 refuses to write outside its data path.
export NLTK_DATA="$PWD/.venv/nltk_data"
python -m nltk.downloader -d "$NLTK_DATA" averaged_perceptron_tagger averaged_perceptron_tagger_eng cmudict
# 4. Point NEXUS at PRISM (default: the sibling directory ../PRISM)
export PRISM_HOME=~/Desktop/PRISM
# 5. Validate
python scripts/check_env.py                  # all [OK] -> "environment OK"
TESTING=1 REDIS_PORT=1 python -m pytest -q tests/
# 6. Run
uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 1
```

Keep `NLTK_DATA` exported in the service environment, for example in a systemd unit or
`.env`. Otherwise g2p-en tries to download NLTK data on first use.

## Environment variables

| Variable | Default | Meaning |
|---|---|---|
| `PRISM_HOME` | `../PRISM` (sibling of the repo) | PRISM project (code is imported from `$PRISM_HOME/src`) |
| `PRISM_CHECKPOINT` | `$PRISM_HOME/artifacts/prism-s-v1/best.pt` | model checkpoint |
| `PRISM_TOKENIZER` | `$PRISM_HOME/artifacts/tokenizer_v2/prism_kn16k.model` | tokenizer (its fingerprint is checked against the checkpoint) |
| `PRISM_ENABLED` | `1` | `0` disables PRISM (phonetic + STAIR fallback) |
| `PRISM_REQUIRED` | `0` | `1`: readiness fails (503) if PRISM cannot load, instead of silent fallback |
| `PRISM_THREADS` | `4` | torch CPU threads (2–4 measured best on an i7-1270P) |
| `NLTK_DATA` | NLTK default paths | NLTK data directory (set it; see step 3) |
| `NEXUS_FUSION_WEIGHTS` | `app/core/fusion_weights.json` | fusion weights file (experimental configs: point here) |
| `NEXUS_MAX_INPUT_CHARS` | `5000` | maximum characters per text |
| `NEXUS_MAX_BATCH_ITEMS` | `100` | maximum texts per batch request |
| `NEXUS_MAX_BODY_BYTES` | `4194304` | maximum HTTP request body |
| `NEXUS_MAX_WS_MESSAGE_BYTES` | `65536` | maximum WebSocket message |
| `NEXUS_MAX_CONCURRENCY` | `4` | pipeline computations at once |
| `NEXUS_MAX_QUEUE` | `32` | additional requests allowed to wait (beyond: 503 `busy`) |
| `NEXUS_QUEUE_TIMEOUT_S` | `10` | maximum wait for a slot |
| `NEXUS_REQUEST_TIMEOUT_S` | `30` | maximum processing time (504 `timeout`) |
| `NEXUS_WARMUP` | `1` | load models at startup (first request ~50 ms instead of ~4 s) |
| `NEXUS_METRICS_ENABLED` | `1` | `/api/v1/metrics` endpoints |
| `NEXUS_LOG_INPUT_TEXT` | `0` | log request text (debug only; length only by default) |
| `CACHE_TTL_SECONDS` | `86400` | response cache TTL (LRU and Redis) |
| `NEXUS_CACHE_MAX_MB` | `64` | in-process cache memory budget |
| `REDIS_ENABLED` / `REDIS_HOST` / `REDIS_PORT` | `1` / `localhost` / `6379` | optional shared cache (falls back to LRU) |
| `REDIS_RETRY_SECONDS` | `30` | reconnect backoff when Redis is down |
| `DATABASE_PATH` | `nexus.db` | SQLite file (history/auth features) |
| `SECRET_KEY` | dev placeholder | **set in production** |
| `ENVIRONMENT`, `DEBUG` | `development`, `True` | set `production` / `False` in production |

## Troubleshooting

* `[FAIL] prism:import: ModuleNotFoundError: pyarrow` → `pip install -r requirements.txt` (PRISM's `prism.data` imports pyarrow).
* `Security Violation [downloader.lock]` from NLTK → set `NLTK_DATA` to the download directory (step 3).
* `/health/ready` returns 503 "PRISM_REQUIRED=1 but PRISM is unavailable" → run `python scripts/check_env.py`; the FAIL lines name the missing file or package.
* A `Unable connect to "localhost:9092"` log line is the optional Kafka quarantine producer; it is harmless without Kafka.
