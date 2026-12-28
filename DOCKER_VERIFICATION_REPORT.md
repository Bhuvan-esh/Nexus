# NEXUS V1: Docker Verification Report

Date: 2026-12-26. Logs: `artifacts/final_submission/20261226T100601/docker/`.
Docker is optional. The local Ubuntu Python/Node workflow stays the primary way to run NEXUS and was not changed.

## 1. Result

| Check | Result |
|---|---|
| Docker installed / daemon running / user permission | ✅ Docker 29.10.2, Compose v5.8.1, daemon active, user in the `docker` group (no sudo used, no permissions changed) |
| Compose files valid | ✅ `deploy/docker-compose.cpu.yml` and `docker-compose.yml` (`docker compose config`) |
| Image build | ✅ `nexus-api:1.0.0`, 2.02 GB, built in 5 min 8 s |
| Container start + health | ✅ **after 2 findings, below**: `nexus-api` healthy 12 s after start, `nexus-redis` healthy |
| `GET /api/v1/health` | ✅ `status: ok`, `environment: production`, cache `redis` |
| `GET /api/v1/health/ready` | ✅ `ready: true`, PRISM `available: true`, step 9000, checkpoint sha256 `d53df1b0…` (matches), tokenizer `2a01311a…` (matches), load 1.31 s |
| `POST /api/v1/transliterate` | ✅ “Computer science” → ಕಂಪ್ಯೂಟರ್ ಸೈನ್ಸ್; “ನಿನ್ನೆ Rahul ಬೆಂಗಳೂರಿಗೆ ಬಂದ.” → ನಿನ್ನೆ ರಾಹುಲ್ ಬೆಂಗಳೂರಿಗೆ ಬಂದ.; “ISRO, NASA ಮತ್ತು DNA” → ಇಸ್ರೋ, ನಾಸಾ ಮತ್ತು ಡಿಎನ್ಎ. All high confidence, `prism_available: true`. These are the same outputs as the local pipeline. |
| Error contract | ✅ empty text → 422 |
| Redis cache | ✅ repeated request → `cache_hit: true` |
| No host paths in responses | ✅ `/engines` contains no `/home/` |
| Metrics | ✅ `/api/v1/metrics` counted the requests (P50 43 ms) |
| Frontend container | ➖ Not applicable. No frontend service is defined in either compose file. The frontend runs with `npm run dev` / `npm run build` (unchanged). |
| Full stack `docker-compose.yml` (Postgres, Kafka/Redpanda, worker) | ➖ Config validated, not started. It is the optional extended stack. Its ports 5432, 6379, 8000 and 19092 could clash with local services, and the CPU deployment file is the documented one. |
| Cleanup | ✅ Only the verification stack (project `nexus-verify`, port 18000) was stopped and its network and volume removed. All 5 pre-existing containers were left untouched. The `nexus-api:1.0.0` image was kept (remove it with `docker rmi nexus-api:1.0.0` if you do not need it). |

**Status: VERIFIED**, with the Dockerfile fix below and a documented host-permission requirement.

## 2. Findings

### Finding 1: Dockerfile bug, fixed (one line, deployment config only)
The NLTK downloader writes its `.zip` files as root with mode `600`. The runtime user `appuser` (uid 1001) could not read them, so
`nltk.data.find('corpora/cmudict.zip')` failed, g2p-en tried to **download NLTK data at container start**, and startup hung. The health check
reported `unhealthy` after about 2 minutes. Fix in `Dockerfile` (runtime stage):
```dockerfile
RUN chmod -R a+rX /opt/nltk_data
```
After rebuilding, `nltk.data.find` resolves both resources in `/opt/nltk_data` as `appuser`. The previous version is saved as `Dockerfile.before_fix`.
No application, model or scoring code was changed.

### Finding 2: the host checkpoint permissions block the container user (not changed)
`~/Desktop/PRISM/artifacts/prism-s-v1/best.pt` has mode `600`, owned by uid 1000. The container's `appuser` (uid 1001) gets
`PermissionError`, `scripts/check_env.py --startup` fails (as designed with `PRISM_REQUIRED=1`), and the container restarts.
The PRISM artifact was **not** modified. For this verification, a verification-only override was used
(`artifacts/final_submission/20261226T100601/docker/verify.override.yml`):
```yaml
services:
  nexus-api:
    user: "1000:1000"
    environment:
      - DATABASE_PATH=/tmp/nexus.db   # the nexus-var volume is owned by uid 1001
```
**To deploy, choose one:** (a) make the checkpoint readable: `chmod a+r ~/Desktop/PRISM/artifacts/prism-s-v1/best.pt`
(read-only mount, no content change); or (b) use an override like the one above.
`artifacts/production_readiness/v1.0/DOCKER.md` does not mention this requirement.

## 3. Configuration review

| Item | Observation |
|---|---|
| Base image | `python:3.12-slim`, multi-stage, CPU torch from the PyTorch CPU index, versions constrained by `requirements.lock.txt` |
| User | non-root `appuser` (1001) |
| Model | not in the image. PRISM is mounted read-only at `/opt/prism` (`PRISM_HOST_DIR`, required) |
| Secrets | `SECRET_KEY` is required (`${SECRET_KEY:?}`), so the compose file refuses to start without it |
| Ports | `${NEXUS_PORT:-8000}:8000`; Redis is not published |
| Persistence | named volume `nexus-var` at `/app/var` (SQLite) |
| Health | image: liveness (`scripts/healthcheck.py --live`); compose: readiness (`--ready`, start period 90 s) |
| Dependencies | API waits for Redis `service_healthy` |
| Resources | 4 CPUs, 2 GB memory limit, `stop_grace_period: 35s` |
| `docker-compose.yml` | ⚠️ weak literal `POSTGRES_PASSWORD` defaults (see FINAL_GIT_SECURITY_AUDIT.md) |
| Build network | the first build attempt failed with DNS resolution errors inside BuildKit (`pip`). A plain `docker run` resolved DNS fine afterwards, so the cause was intermittent. The successful build used `docker build --network=host` (build-time only, no Dockerfile change). |

## 4. Commands used
```bash
docker build --network=host -t nexus-api:1.0.0 -f Dockerfile .
export PRISM_HOST_DIR=~/Desktop/PRISM SECRET_KEY=<random> NEXUS_PORT=18000
docker compose -p nexus-verify -f deploy/docker-compose.cpu.yml \
               -f artifacts/final_submission/20261226T100601/docker/verify.override.yml up -d --no-build
curl -s localhost:18000/api/v1/health/ready
docker compose -p nexus-verify -f deploy/docker-compose.cpu.yml down -v
```
