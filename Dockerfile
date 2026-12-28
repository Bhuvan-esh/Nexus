# NEXUS + PRISM, CPU-only production image (production readiness v1.0).
#
# The PRISM model is NOT baked into the image: the PRISM project (code +
# checkpoint + tokenizer) is mounted read-only at runtime (see DOCKER.md), so
# model updates need no rebuild and the 30 MB checkpoint is not duplicated in
# image layers. Paths are configured with PRISM_HOME / PRISM_CHECKPOINT /
# PRISM_TOKENIZER; nothing refers to a personal directory.

# ---------- Stage 1: dependencies ----------
FROM python:3.12-slim AS builder
ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /build
COPY requirements.txt requirements.lock.txt ./
RUN python -m venv /opt/venv \
 && /opt/venv/bin/pip install --upgrade pip \
 # CPU build of torch first (the default index would pull CUDA wheels)
 && /opt/venv/bin/pip install --index-url https://download.pytorch.org/whl/cpu \
        "$(grep -E '^torch==' requirements.lock.txt || echo 'torch>=2.4,<3')" \
 && /opt/venv/bin/pip install -r requirements.txt -c requirements.lock.txt \
 # g2p-en needs NLTK data; fetch it at build time so the container never downloads at runtime.
 # nltk>=3.10 only writes inside NLTK_DATA (path security), so set it for the download.
 && NLTK_DATA=/opt/nltk_data /opt/venv/bin/python -m nltk.downloader -d /opt/nltk_data \
        averaged_perceptron_tagger averaged_perceptron_tagger_eng cmudict

# ---------- Stage 2: runtime ----------
FROM python:3.12-slim AS runtime
RUN groupadd -g 1001 appuser && useradd -u 1001 -g appuser -m -s /usr/sbin/nologin appuser
COPY --from=builder /opt/venv /opt/venv
COPY --from=builder /opt/nltk_data /opt/nltk_data
# The NLTK downloader writes its .zip files as root with mode 600. Without this,
# the non-root appuser cannot read them, g2p-en treats them as missing and
# tries to download them at runtime (found in Docker verification, 2026-12-26).
RUN chmod -R a+rX /opt/nltk_data
ENV PATH="/opt/venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    NLTK_DATA=/opt/nltk_data \
    ENVIRONMENT=production \
    DEBUG=False \
    PRISM_HOME=/opt/prism \
    PRISM_THREADS=4 \
    DATABASE_PATH=/app/var/nexus.db \
    HOST=0.0.0.0 \
    PORT=8000
WORKDIR /app
# Only what the API needs at runtime (see .dockerignore)
COPY --chown=appuser:appuser app ./app
COPY --chown=appuser:appuser src ./src
COPY --chown=appuser:appuser nexus ./nexus
COPY --chown=appuser:appuser data/stair ./data/stair
COPY --chown=appuser:appuser eval/__init__.py* eval/benchmark.py ./eval/
COPY --chown=appuser:appuser scripts ./scripts
RUN mkdir -p /app/var && chown appuser:appuser /app/var
USER appuser
EXPOSE 8000
# Liveness by default; compose uses the stricter readiness probe.
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=3 \
    CMD python scripts/healthcheck.py --live || exit 1
# One worker: PRISM inference is CPU-bound and serialized; every extra worker
# would load another copy of the model (~300 MB RSS each). Scale with care.
CMD ["sh", "-c", "python scripts/check_env.py --startup && exec uvicorn app.main:app --host ${HOST} --port ${PORT} --workers 1 --timeout-graceful-shutdown 30"]
