"""Health, readiness, engine status and metrics endpoints.

* ``/health``        liveness: cheap, never loads a model, always 200 while the process serves.
* ``/health/ready``  readiness: 200 when the engines can serve; 503 while warming up / draining,
                     or when ``PRISM_REQUIRED=1`` and PRISM could not be loaded (no silent fallback).
* ``/engines``       engine status without filesystem paths or exception text.
* ``/metrics``       JSON counters (requests, latency, cache, PRISM, CPU/RAM); ``/metrics/prometheus``
                     the same in Prometheus text format. Disabled by ``NEXUS_METRICS_ENABLED=0``.
"""

from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse, PlainTextResponse

from app.core.config import settings
from app.core.metrics import metrics
from app.db.cache import cache
from app.pipeline.orchestrator import orchestrator
from app.schemas.response import HealthResponse
from app.services import transliteration_service as service

router = APIRouter()
VERSION = "1.0.0"


def _prism_state() -> str:
    prism = orchestrator.coordinator.prism
    if prism.loaded:
        return "ready"
    if not prism.config.enabled:
        return "disabled (fallback active)"
    if prism.load_attempted:
        return "unavailable (fallback active)"
    return "not loaded yet"


_load_started = False


def _start_background_load() -> None:
    """Begin loading PRISM in a worker thread (idempotent; the adapter loads at most once)."""
    global _load_started
    if not _load_started:
        _load_started = True
        import threading

        threading.Thread(target=lambda: orchestrator.coordinator.prism.available, name="prism-load", daemon=True).start()


@router.get("/health", response_model=HealthResponse, summary="Liveness check (cheap; never loads models)")
async def health_check() -> HealthResponse:
    return HealthResponse(
        status="ok",
        version=VERSION,
        environment=settings.ENVIRONMENT,
        services={
            "api": "healthy",
            "phonetic_engine": "ready",
            "stair": "ready",
            "prism": _prism_state(),
            "cache": "redis" if cache.snapshot()["redis_connected"] else "in-memory",
        },
    )


@router.get("/health/ready", summary="Readiness check (503 when the service should not receive traffic)")
async def readiness_check():
    prism = orchestrator.coordinator.prism
    reasons = []
    if service.gate.draining:
        reasons.append("shutting down")
    if prism.config.enabled and not prism.load_attempted:
        reasons.append("PRISM not loaded yet (warming up)")
        _start_background_load()
    if prism.config.required and not prism.loaded:
        reasons.append("PRISM_REQUIRED=1 but PRISM is unavailable")
    body = {"ready": not reasons, "version": VERSION, "prism": prism.public_status(), "reasons": reasons}
    return JSONResponse(status_code=200 if not reasons else 503, content=body)


@router.get("/engines", summary="Status of the phonetic, PRISM and STAIR engines and the fusion weights")
async def engines_status() -> dict:
    return orchestrator.engine_status()


@router.get("/metrics", summary="Service metrics (no user text)")
async def metrics_json() -> dict:
    if not settings.METRICS_ENABLED:
        raise HTTPException(status_code=404, detail="Metrics are disabled")
    return metrics.snapshot(cache.snapshot())


@router.get("/metrics/prometheus", summary="Service metrics in Prometheus text format", response_class=PlainTextResponse)
async def metrics_prometheus() -> str:
    if not settings.METRICS_ENABLED:
        raise HTTPException(status_code=404, detail="Metrics are disabled")
    return metrics.prometheus(cache.snapshot())
