import io
import time
from typing import List, Optional, Dict, Any
from fastapi import APIRouter, HTTPException, UploadFile, File, Form, status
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

    # Compute through orchestrator
    result = orchestrator.process(text, source_lang)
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


def _extract_pdf_pages(pdf_bytes: bytes) -> List[str]:
    """Extracts text per page from PDF bytes using pypdf, falling back to PyMuPDF."""
    try:
        from pypdf import PdfReader
        reader = PdfReader(io.BytesIO(pdf_bytes))
        return [(page.extract_text() or "").strip() for page in reader.pages]
    except Exception:
        try:
            import pymupdf
            doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
            return [page.get_text("text").strip() for page in doc]
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Could not parse PDF file: {str(exc)}"
            )


@router.post(
    "/transliterate/pdf",
    summary="Extract and transliterate text from a PDF document",
    status_code=status.HTTP_200_OK,
)
async def pdf_transliterate_endpoint(
    file: UploadFile = File(...),
    source_language: Optional[str] = Form(None),
) -> Dict[str, Any]:
    """Extracts text page-by-page from an uploaded PDF and transliterates it to Kannada."""
    filename = file.filename or "document.pdf"
    if not filename.lower().endswith(".pdf") and file.content_type != "application/pdf":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only PDF files (.pdf) are supported."
        )

    pdf_bytes = await file.read()
    if not pdf_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded PDF file is empty."
        )

    if len(pdf_bytes) > 20 * 1024 * 1024:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="PDF file exceeds the 20 MB size limit."
        )

    start_t = time.perf_counter()
    raw_pages = _extract_pdf_pages(pdf_bytes)

    page_results: List[Dict[str, Any]] = []
    confidences: List[float] = []

    for idx, page_text in enumerate(raw_pages, start=1):
        if not page_text:
            page_results.append({
                "page": idx,
                "input_text": "",
                "transliterated_text": "",
                "confidence": 0.0,
                "latency_ms": 0.0,
            })
            continue

        lines = [line.strip() for line in page_text.splitlines() if line.strip()]
        line_outputs: List[str] = []
        line_confs: List[float] = []
        page_latency = 0.0

        for line in lines:
            res = await get_or_compute_transliteration(line, source_language)
            line_outputs.append(res.primary_output)
            line_confs.append(res.confidence)
            page_latency += res.latency_ms

        page_conf = round(sum(line_confs) / len(line_confs), 2) if line_confs else 0.0
        confidences.append(page_conf)
        page_results.append({
            "page": idx,
            "input_text": page_text,
            "transliterated_text": "\n".join(line_outputs),
            "confidence": page_conf,
            "latency_ms": round(page_latency, 2),
        })

    total_latency_ms = round((time.perf_counter() - start_t) * 1000, 2)
    avg_conf = round(sum(confidences) / len(confidences), 2) if confidences else 0.0

    return {
        "filename": filename,
        "total_pages": len(raw_pages),
        "pages_with_text": sum(1 for p in page_results if p["input_text"]),
        "full_input_text": "\n\n".join(p["input_text"] for p in page_results if p["input_text"]),
        "full_transliterated_text": "\n\n".join(p["transliterated_text"] for p in page_results if p["transliterated_text"]),
        "average_confidence": avg_conf,
        "total_latency_ms": total_latency_ms,
        "pages": page_results,
    }
