# Docker deployment (CPU)

Configuration files (copies in `docker/`): `Dockerfile`, `.dockerignore`,
`deploy/docker-compose.cpu.yml`, `docker-compose.yml`, `scripts/healthcheck.py`,
`scripts/check_env.py`, `requirements*.txt`.

## Status

| Step | Result |
|---|---|
| `docker build` / `docker compose up` | **NOT EXECUTED.** `/var/run/docker.sock` is `root:docker`; the user is not in the `docker` group, and sudo needs a password the agent does not have. |
| Compose files | ✅ `docker compose config` validates `deploy/docker-compose.cpu.yml` and `docker-compose.yml`; a missing `PRISM_HOST_DIR` is refused with a clear error |
| Image file set and CMD | ✅ container-equivalent run: exactly the files the Dockerfile copies (7.1 MB), a clean Python 3.12 venv built with the Dockerfile's install steps, an empty HOME, the Dockerfile's environment and CMD (`check_env.py --startup && uvicorn ... --workers 1`), and `PRISM_REQUIRED=1` |
| PRISM really used | ✅ readiness reports `available: true`, step 9000, checkpoint sha256 `d53df1b0…`, tokenizer `2a01311a…`; responses carry PRISM PLL provenance (`test_results/container_equivalent_smoke.txt`) |
| Graceful shutdown | ✅ SIGTERM during a 3.5 s request: the request completed (200), new connections were refused, and the process exited in 2.9 s (`test_results/graceful_shutdown.txt`) |

## Design

* **Python 3.12 slim, CPU torch** from the PyTorch CPU index, other packages constrained by `requirements.lock.txt`.
* **The PRISM model is not in the image.** The PRISM project is mounted **read-only** at `/opt/prism` (`PRISM_HOME`). Updating the model needs no rebuild, and the 30 MB checkpoint is not copied into every image layer. Paths come from environment variables (`PRISM_HOME`, `PRISM_CHECKPOINT`, `PRISM_TOKENIZER`); nothing refers to a personal directory.
* **NLTK data is downloaded at build time** (with `NLTK_DATA` set, which nltk ≥ 3.10 requires), so the container never downloads at runtime.
* **The startup check** (`scripts/check_env.py --startup`) prints FAIL/WARN lines. It stops the container only on hard failures; with `PRISM_REQUIRED=1`, PRISM problems count as hard failures.
* **Health:**
  - The image HEALTHCHECK uses **liveness** (`scripts/healthcheck.py --live`, standard library; the old `curl` check could never pass because the slim image has no curl).
  - Compose uses **readiness** (`--ready`), which returns 503 while warming up, while draining, or when `PRISM_REQUIRED=1` and PRISM failed to load.
* **Missing checkpoint:**
  - With `PRISM_REQUIRED=1` (the compose default): the startup check fails, so the container exits and restarts, and readiness reports 503 with the reason (exception class only).
  - With `PRISM_REQUIRED=0`: NEXUS serves the phonetic + STAIR fallback and every response carries a `prism-unavailable` warning.
* **One uvicorn worker.** Measured: two workers use 1.85 GB instead of ~0.97 GB with no throughput gain (`PERFORMANCE_REPORT.md`).
* **Non-root user, `--timeout-graceful-shutdown 30`, compose `stop_grace_period: 35s`.**

## Commands

```bash
cd ~/Desktop/Nexus-main
# One-time: allow your user to use Docker (then log out/in), OR prefix the commands with sudo
sudo usermod -aG docker $USER

export PRISM_HOST_DIR=~/Desktop/PRISM          # must contain src/prism and artifacts/
export SECRET_KEY=$(python3 -c 'import secrets; print(secrets.token_hex(32))')
docker compose -f deploy/docker-compose.cpu.yml up --build -d
docker compose -f deploy/docker-compose.cpu.yml ps            # wait for "healthy"
curl -s localhost:8000/api/v1/health/ready                    # "ready": true, prism.checkpoint_step 9000
curl -s -X POST localhost:8000/api/v1/transliterate -H 'Content-Type: application/json' \
     -d '{"text": "ನಿನ್ನೆ Rahul ಬೆಂಗಳೂರಿಗೆ ಬಂದ"}'
docker compose -f deploy/docker-compose.cpu.yml logs nexus-api | grep -E "warmed up|FAIL"
docker compose -f deploy/docker-compose.cpu.yml down
```

Verification to run once Docker access exists: in the readiness response, `prism.available` must be
`true` and `prism.checkpoint_sha256` must equal
`d53df1b079a91de657649fb76a3f4afd6bde4252596f1a474c691f7172bb8f62`.

## Resource configuration (CPU, 16 GB laptop)

`deploy/docker-compose.cpu.yml` sets `cpus: 4`, `memory: 2g`, `PRISM_THREADS=4`,
`NEXUS_MAX_CONCURRENCY=4`, `NEXUS_MAX_QUEUE=32`, `NEXUS_REQUEST_TIMEOUT_S=30`, and Redis
with a 256 MB LRU limit. The measured peak RSS for a single process under 16 concurrent
clients was 969 MB.
