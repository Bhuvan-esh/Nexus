import asyncio
import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.adaptive_learning.quarantine_producer import quarantine_producer
from app.api.v1.api_router import api_router
from app.core.config import settings
from app.db.cache import cache
from app.db.database import db
from app.services import transliteration_service as service

logger = logging.getLogger("nexus.app")
MAX_BODY_BYTES = int(os.getenv("NEXUS_MAX_BODY_BYTES", str(4 * 1024 * 1024)))


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: Initialize db, caches and quarantine streaming
    print(f"Starting {settings.PROJECT_NAME} in [{settings.ENVIRONMENT}] mode...")
    await db.initialize()
    await cache.initialize()
    await quarantine_producer.initialize()
    # Warm the transliteration engines so the first request is not a cold start
    # (measured ~5.4 s -> warm latency). Disable with NEXUS_WARMUP=0.
    if not settings.TESTING and os.getenv("NEXUS_WARMUP", "1").lower() not in ("0", "false", "no"):
        from app.pipeline.orchestrator import orchestrator
        try:
            timings = await asyncio.to_thread(orchestrator.warm_up)
            print(f"Engines warmed up: {timings}")
        except Exception as error:  # warm-up must never prevent startup
            print(f"Engine warm-up skipped: {type(error).__name__}")
    async with service.lifespan_drain():
        yield
        # Shutdown begins: new requests get 503 shutting_down; in-flight ones finish.
        print(f"Shutting down {settings.PROJECT_NAME}: draining in-flight requests...")
    await quarantine_producer.close()
    await cache.close()
    await db.close()
    print(f"{settings.PROJECT_NAME} stopped.")


app = FastAPI(
    title="Nexus Transliteration Engine",
    description="Kannada transliteration (phonetic engine + STAIR retrieval + PRISM context) with mixed-language routing",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url=f"{settings.API_V1_PREFIX}/openapi.json",
    lifespan=lifespan,
)


class RequestGuardMiddleware:
    """Pure-ASGI middleware: request id header and request body size limit.

    The limit applies to the Content-Length header and to the bytes actually
    received (chunked uploads without Content-Length are counted too).
    """

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        headers = dict(scope.get("headers") or [])
        request_id = (headers.get(b"x-request-id") or b"").decode("latin-1")[:64] or service.new_request_id()
        scope.setdefault("state", {})["request_id"] = request_id
        too_large = service.ServiceError("payload_too_large", f"Request body exceeds {MAX_BODY_BYTES} bytes.", 413)
        length = headers.get(b"content-length")
        if length is not None and length.isdigit() and int(length) > MAX_BODY_BYTES:
            response = JSONResponse(status_code=413, content=too_large.payload(request_id), headers={"X-Request-ID": request_id})
            return await response(scope, receive, send)
        received = 0
        exceeded = False
        replaced = False

        async def limited_receive():
            nonlocal received, exceeded
            if exceeded:
                return {"type": "http.request", "body": b"", "more_body": False}
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > MAX_BODY_BYTES:
                    # Stop reading: hand the app an empty final chunk and replace
                    # whatever it answers with a 413 (see send_with_id).
                    exceeded = True
                    return {"type": "http.request", "body": b"", "more_body": False}
            return message

        async def send_with_id(message):
            nonlocal replaced
            if exceeded:
                if not replaced and message["type"] == "http.response.start":
                    replaced = True
                    response = JSONResponse(status_code=413, content=too_large.payload(request_id),
                                            headers={"X-Request-ID": request_id})
                    await response(scope, receive, send)
                return  # swallow the app's own response to the truncated body
            if message["type"] == "http.response.start":
                message.setdefault("headers", [])
                message["headers"] = list(message["headers"]) + [(b"x-request-id", request_id.encode("latin-1"))]
            await send(message)

        await self.app(scope, limited_receive, send_with_id)


def _request_id(request: Request) -> str:
    return getattr(request.state, "request_id", None) or service.new_request_id()


@app.exception_handler(RequestValidationError)
async def validation_error_handler(request: Request, exc: RequestValidationError):
    """422/413 without echoing the submitted input (FastAPI's default includes it)."""
    fields = [{"loc": [str(part) for part in error.get("loc", ())], "type": error.get("type"), "msg": error.get("msg")}
              for error in exc.errors()]
    too_long = any(f["type"] in ("string_too_long", "too_long") for f in fields)
    bad_unicode = any(f["type"] == "string_unicode" for f in fields)
    if too_long:
        error = service.ServiceError("input_too_large", f"Text exceeds the limit of {settings.MAX_INPUT_CHARS} characters "
                                     f"or the batch exceeds {settings.MAX_BATCH_ITEMS} items.", 413)
    elif bad_unicode:
        error = service.ServiceError("invalid_unicode", "Text contains invalid Unicode (unpaired surrogate code points).", 422)
    else:
        error = service.ServiceError("invalid_request", "The request body is invalid.", 422)
    payload = error.payload(_request_id(request))
    payload["error"]["fields"] = fields
    return JSONResponse(status_code=error.status, content=payload)


@app.exception_handler(Exception)
async def unhandled_error_handler(request: Request, exc: Exception):
    """Last resort: log server-side, return a generic error (no stack trace, no paths)."""
    request_id = _request_id(request)
    logger.exception("request=%s unhandled %s", request_id, type(exc).__name__)
    error = service.ServiceError("internal_error", "Internal server error.", 500)
    return JSONResponse(status_code=500, content=error.payload(request_id))


# CORS Middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_HOSTS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(RequestGuardMiddleware)

# Mount API Routers (supporting both /api/v1 and legacy/frontend /api paths)
app.include_router(api_router, prefix=settings.API_V1_PREFIX)
app.include_router(api_router, prefix="/api")

# Top-level WebSocket route for frontend stream.js
from app.api.v1.endpoints.stream import websocket_frontend_streaming  # noqa: E402

app.add_api_websocket_route("/ws/transliterate", websocket_frontend_streaming)


@app.get("/", include_in_schema=False)
async def root():
    return {
        "service": settings.PROJECT_NAME,
        "version": "1.0.0",
        "docs": "/docs",
        "health": f"{settings.API_V1_PREFIX}/health",
        "ready": f"{settings.API_V1_PREFIX}/health/ready",
    }
