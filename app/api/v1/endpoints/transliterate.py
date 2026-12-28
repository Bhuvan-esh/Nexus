"""REST transliteration endpoints.

Both endpoints delegate to ``app.services.transliteration_service`` (shared with
the WebSocket endpoints): validation, size limits, cache, bounded concurrency,
timeouts, metrics and sanitized errors are identical on every interface.
"""

from typing import List

from fastapi import APIRouter, Request, status
from fastapi.responses import JSONResponse

from app.core.telemetry import telemetry
from app.schemas.request import BatchTransliterationRequest, TransliterationRequest
from app.schemas.response import TransliterationResponse
from app.services import transliteration_service as service

router = APIRouter()

ERROR_RESPONSES = {
    413: {"description": "Text longer than NEXUS_MAX_INPUT_CHARS"},
    422: {"description": "Invalid input (type, empty, malformed Unicode)"},
    503: {"description": "At capacity or shutting down (see Retry-After)"},
    504: {"description": "Processing timed out"},
}


def error_response(error: service.ServiceError, request_id: str) -> JSONResponse:
    headers = {"X-Request-ID": request_id}
    if error.retry_after:
        headers["Retry-After"] = str(error.retry_after)
    return JSONResponse(status_code=error.status, content=error.payload(request_id), headers=headers)


def _emit(data: dict, session_id=None) -> None:
    telemetry.emit_transliteration_metric(
        input_text=data.get("input_text", ""), detected_lang=data.get("detected_language"),
        confidence=data.get("confidence", 0.0), confidence_tier=data.get("confidence_tier"),
        latency_ms=data.get("latency_ms", 0.0), cache_hit=bool(data.get("cache_hit")), session_id=session_id,
    )


@router.post(
    "/transliterate",
    response_model=TransliterationResponse,
    summary="Transliterate text to Kannada",
    status_code=status.HTTP_200_OK,
    responses=ERROR_RESPONSES,
)
async def transliterate_endpoint(payload: TransliterationRequest, request: Request):
    """Main transliteration endpoint (cached; Kannada text is preserved, Latin words transliterated)."""
    request_id = getattr(request.state, "request_id", service.new_request_id())
    try:
        data = await service.transliterate(payload.text, payload.source_language, "rest", request_id)
    except service.ServiceError as error:
        return error_response(error, request_id)
    _emit(data, payload.session_id)
    return data


@router.post(
    "/transliterate/batch",
    response_model=List[TransliterationResponse],
    summary="Batch transliteration",
    status_code=status.HTTP_200_OK,
    responses=ERROR_RESPONSES,
)
async def batch_transliterate_endpoint(payload: BatchTransliterationRequest, request: Request):
    """Processes up to NEXUS_MAX_BATCH_ITEMS texts in order (each validated and cached like a single request)."""
    request_id = getattr(request.state, "request_id", service.new_request_id())
    results = []
    for index, text in enumerate(payload.texts):
        try:
            data = await service.transliterate(text, payload.source_language, "rest_batch", f"{request_id}.{index}")
        except service.ServiceError as error:
            error.message = f"Item {index}: {error.message}"
            return error_response(error, request_id)
        _emit(data)
        results.append(data)
    return results
