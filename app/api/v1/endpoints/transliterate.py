import time
from typing import List
from fastapi import APIRouter, HTTPException, status
from starlette.concurrency import run_in_threadpool
from app.schemas.request import TransliterationRequest, BatchTransliterationRequest
from app.schemas.response import TransliterationResponse
from app.pipeline.orchestrator import orchestrator
from app.db.cache import cache
from app.core.telemetry import telemetry

router = APIRouter()

async def get_or_compute_transliteration(text: str, source_lang: str = None, session_id: str = None) -> TransliterationResponse:
    start_t = time.perf_counter()
    cache_key = cache.make_key(text, source_lang)
    cached = await cache.get(cache_key)

    if cached:
        cached["latency_ms"] = round((time.perf_counter() - start_t) * 1000, 2)
        telemetry.emit_transliteration_metric(
            input_text=text,
            detected_lang=cached["detected_language"],
            confidence=cached["confidence"],
            confidence_tier=cached["confidence_tier"],
            latency_ms=cached["latency_ms"],
            cache_hit=True,
            session_id=session_id
        )
        return TransliterationResponse(**cached)

    # Compute through the orchestrator in a worker thread so PRISM inference
    # does not block the event loop for other requests.
    result = await run_in_threadpool(orchestrator.process, text, source_lang)
    latency_ms = round((time.perf_counter() - start_t) * 1000, 2)
    result.latency_ms = latency_ms

    # Cache response
    await cache.set(cache_key, result.model_dump())

    telemetry.emit_transliteration_metric(
        input_text=text,
        detected_lang=result.detected_language,
        confidence=result.confidence,
        confidence_tier=result.confidence_tier,
        latency_ms=latency_ms,
        cache_hit=False,
        session_id=session_id
    )

    return result

@router.post(
    "/transliterate",
    response_model=TransliterationResponse,
    summary="Transliterate text to Kannada",
    status_code=status.HTTP_200_OK,
)
async def transliterate_endpoint(payload: TransliterationRequest) -> TransliterationResponse:
    """
    Main transliteration pipeline endpoint with hot-cache acceleration (<2ms on cache hit).
    """
    try:
        return await get_or_compute_transliteration(
            payload.text,
            payload.source_language,
            payload.session_id
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Transliteration pipeline error: {str(exc)}"
        )

@router.post(
    "/transliterate/batch",
    response_model=List[TransliterationResponse],
    summary="Batch transliteration",
    status_code=status.HTTP_200_OK,
)
async def batch_transliterate_endpoint(payload: BatchTransliterationRequest) -> List[TransliterationResponse]:
    """Processes multiple sentences or tokens with cache lookups."""
    try:
        return [
            await get_or_compute_transliteration(t, payload.source_language)
            for t in payload.texts
        ]
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Batch transliteration pipeline error: {str(exc)}"
        )
