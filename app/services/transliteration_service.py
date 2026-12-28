"""Shared request handling for every public transliteration interface.

REST (``POST /transliterate``, ``/transliterate/batch``) and both WebSocket
endpoints use this module, so validation, limits, caching, concurrency control,
error codes and metrics are identical on every path:

* **Validation**: text must be a string, non-empty after trimming for WebSocket
  messages, at most ``NEXUS_MAX_INPUT_CHARS`` characters, and valid Unicode
  (unpaired UTF-16 surrogates, which JSON allows but UTF-8 cannot encode, are
  rejected with ``invalid_unicode`` instead of crashing later).
* **Controlled concurrency**: at most ``NEXUS_MAX_CONCURRENCY`` pipeline
  computations run at once; at most ``NEXUS_MAX_QUEUE`` more may wait, each for
  at most ``NEXUS_QUEUE_TIMEOUT_S``. Beyond that the request is rejected with
  ``busy`` (HTTP 503 + Retry-After) instead of queueing without bound. Cache hits
  never wait for a slot.
* **Timeouts**: a computation slower than ``NEXUS_REQUEST_TIMEOUT_S`` returns
  ``timeout`` (HTTP 504). The worker thread finishes in the background and its
  slot is released only then, so a timed-out request can never oversubscribe the CPU.
* **Errors** carry a stable ``code``, a short message and a request id. Internal
  exception text, stack traces and filesystem paths are logged server-side
  (without user text) and never returned.
* **Graceful shutdown**: ``drain()`` makes new requests fail fast with
  ``shutting_down`` while in-flight requests complete.
"""

from __future__ import annotations

import asyncio
import logging
import threading
import time
import uuid
from contextlib import asynccontextmanager
from typing import Any, Callable, Dict, Optional

from starlette.concurrency import run_in_threadpool

from app.core.config import settings
from app.core.metrics import metrics
from app.db.cache import cache

logger = logging.getLogger("nexus.service")


class ServiceError(Exception):
    """An error with a public code, HTTP status and safe message."""

    def __init__(self, code: str, message: str, status: int, retry_after: Optional[int] = None):
        super().__init__(message)
        self.code, self.message, self.status, self.retry_after = code, message, status, retry_after

    def payload(self, request_id: str) -> Dict[str, Any]:
        return {"error": {"code": self.code, "message": self.message, "request_id": request_id}}


def new_request_id() -> str:
    return uuid.uuid4().hex[:16]


def validate_text(text: Any, allow_empty: bool = True) -> str:
    if not isinstance(text, str):
        raise ServiceError("invalid_input", "Field 'text' must be a string.", 422)
    if len(text) > settings.MAX_INPUT_CHARS:
        raise ServiceError("input_too_large", f"Text exceeds the limit of {settings.MAX_INPUT_CHARS} characters.", 413)
    try:
        text.encode("utf-8")
    except UnicodeEncodeError:
        raise ServiceError("invalid_unicode", "Text contains invalid Unicode (unpaired surrogate code points).", 422)
    if not allow_empty and not text.strip():
        raise ServiceError("empty_input", "Text is empty.", 422)
    return text


def describe(text: str) -> str:
    """What may be logged about a request text (length only, unless explicitly enabled)."""
    if settings.LOG_INPUT_TEXT:
        return repr(text[:200])
    return f"<{len(text)} chars>"


class PipelineGate:
    """Bounded concurrency for pipeline computations.

    ``pending`` counts requests that are waiting or running; a request is
    rejected when ``pending`` would exceed ``max_concurrency + max_queue``. The
    slot of a running computation is released by its worker thread, so a
    timed-out request keeps its slot until the work really stops.
    """

    def __init__(self, max_concurrency: int, max_queue: int, queue_timeout: float):
        self.max_concurrency = max(1, max_concurrency)
        self.max_queue = max(0, max_queue)
        self.queue_timeout = queue_timeout
        self._slots = threading.Semaphore(self.max_concurrency)
        self._lock = threading.Lock()
        self.pending = 0
        self.draining = False

    def _admit(self) -> None:
        with self._lock:
            if self.draining:
                raise ServiceError("shutting_down", "The service is shutting down.", 503, retry_after=5)
            if self.pending >= self.max_concurrency + self.max_queue:
                metrics.gauge("rejected_busy", 1)
                raise ServiceError("busy", "The service is at capacity; retry shortly.", 503, retry_after=1)
            self.pending += 1

    def _leave(self) -> None:
        with self._lock:
            self.pending -= 1

    async def run(self, func: Callable[..., Any], *args: Any, timeout: float) -> Any:
        """Run ``func`` in a worker thread once a slot is free; enforce queue and request timeouts."""
        self._admit()
        metrics.gauge("queued", 1)
        try:
            deadline = time.monotonic() + self.queue_timeout
            while not self._slots.acquire(blocking=False):
                if time.monotonic() >= deadline:
                    self._leave()
                    metrics.gauge("rejected_busy", 1)
                    raise ServiceError("busy", "Timed out waiting for a free worker; retry shortly.", 503, retry_after=1)
                await asyncio.sleep(0.005)
        finally:
            metrics.gauge("queued", -1)
        metrics.gauge("in_flight", 1)

        def work() -> Any:
            try:
                return func(*args)
            finally:
                metrics.gauge("in_flight", -1)
                self._slots.release()
                self._leave()

        future = asyncio.ensure_future(run_in_threadpool(work))
        try:
            return await asyncio.wait_for(asyncio.shield(future), timeout=timeout)
        except asyncio.TimeoutError:
            metrics.gauge("timeouts", 1)
            raise ServiceError("timeout", "The request took too long to process.", 504)

    def drain(self) -> None:
        with self._lock:
            self.draining = True

    def reset(self) -> None:
        with self._lock:
            self.draining = False


gate = PipelineGate(settings.PIPELINE_MAX_CONCURRENCY, settings.PIPELINE_MAX_QUEUE, settings.PIPELINE_QUEUE_TIMEOUT_S)
_engines_ready = False


def _orchestrator():
    from app.pipeline.orchestrator import orchestrator

    return orchestrator


async def _ensure_engines_loaded() -> None:
    """Resolve PRISM availability once (in a thread) before the first cache key is built."""
    global _engines_ready
    if not _engines_ready:
        await run_in_threadpool(lambda: _orchestrator().coordinator.prism.available)
        _engines_ready = True


async def transliterate(text: Any, source_language: Optional[str], channel: str,
                        request_id: Optional[str] = None) -> Dict[str, Any]:
    """Validated, cached, concurrency-controlled ``PipelineOrchestrator.process``. Returns the response dict."""
    request_id = request_id or new_request_id()
    started = time.perf_counter()
    try:
        text = validate_text(text)
        if source_language is not None and not isinstance(source_language, str):
            raise ServiceError("invalid_input", "Field 'source_language' must be a string.", 422)
        await _ensure_engines_loaded()
        key = cache.make_key(text, source_language)
        cached = await cache.get(key)
        if cached is not None:
            cached["latency_ms"] = round((time.perf_counter() - started) * 1000, 2)
            cached["cache_hit"] = True
            metrics.record_request(channel, "ok", cached["latency_ms"])
            return cached
        response = await gate.run(_orchestrator().process, text, source_language, timeout=settings.PIPELINE_REQUEST_TIMEOUT_S)
        data = response.model_dump(mode="json")
        await cache.set(key, data)
        data["latency_ms"] = round((time.perf_counter() - started) * 1000, 2)
        data["cache_hit"] = False
        metrics.record_request(channel, "ok", data["latency_ms"])
        logger.info("request=%s channel=%s input=%s latency_ms=%.1f outcome=ok", request_id, channel,
                    describe(text), data["latency_ms"])
        return data
    except ServiceError as error:
        metrics.record_request(channel, "client_error" if error.status < 500 else error.code)
        logger.info("request=%s channel=%s outcome=%s", request_id, channel, error.code)
        raise
    except Exception as error:
        metrics.record_request(channel, "server_error")
        logger.exception("request=%s channel=%s outcome=server_error (%s)", request_id, channel, type(error).__name__)
        raise ServiceError("internal_error", "Internal error while transliterating.", 500) from None


async def stream_events(text: Any, source_language: Optional[str], build_events: Callable[[str, Optional[str]], list],
                        channel: str = "ws_stream", request_id: Optional[str] = None) -> list:
    """Validated, concurrency-controlled computation of the frontend stream events."""
    request_id = request_id or new_request_id()
    started = time.perf_counter()
    try:
        text = validate_text(text, allow_empty=False)
        if source_language is not None and not isinstance(source_language, str):
            raise ServiceError("invalid_input", "Field 'source_language' must be a string.", 422)
        events = await gate.run(build_events, text, source_language, timeout=settings.PIPELINE_REQUEST_TIMEOUT_S)
        metrics.record_request(channel, "ok", round((time.perf_counter() - started) * 1000, 2))
        return events
    except ServiceError as error:
        metrics.record_request(channel, "client_error" if error.status < 500 else error.code)
        raise
    except Exception as error:
        metrics.record_request(channel, "server_error")
        logger.exception("request=%s channel=%s outcome=server_error (%s)", request_id, channel, type(error).__name__)
        raise ServiceError("internal_error", "Internal error while transliterating.", 500) from None


@asynccontextmanager
async def lifespan_drain():
    """Accept requests while running; on shutdown refuse new work and wait for in-flight requests."""
    gate.reset()
    try:
        yield
    finally:
        gate.drain()
        deadline = time.monotonic() + settings.PIPELINE_REQUEST_TIMEOUT_S
        while metrics.in_flight > 0 and time.monotonic() < deadline:
            await asyncio.sleep(0.05)
