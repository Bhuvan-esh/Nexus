"""REST transliteration endpoints.

All endpoints delegate to ``app.services.transliteration_service`` (shared with
the WebSocket endpoints): validation, size limits, cache, bounded concurrency,
timeouts, metrics and sanitized errors are identical on every interface.
"""

import io
import time
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, File, Form, Request, UploadFile, status
from fastapi.concurrency import run_in_threadpool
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


MAX_PDF_BYTES = 20 * 1024 * 1024


def _extract_pdf_pages(pdf_bytes: bytes) -> List[str]:
    """Text of each PDF page (pypdf, falling back to PyMuPDF when it is installed)."""
    try:
        from pypdf import PdfReader
    except ImportError:
        PdfReader = None
    if PdfReader is not None:
        try:
            reader = PdfReader(io.BytesIO(pdf_bytes))
            return [(page.extract_text() or "").strip() for page in reader.pages]
        except Exception:
            pass
    try:
        import pymupdf
    except ImportError:
        if PdfReader is None:
            raise service.ServiceError("pdf_unavailable", "PDF support is not installed on this server.", 503)
        raise service.ServiceError("invalid_pdf", "Could not read the PDF file.", 400)
    try:
        with pymupdf.open(stream=pdf_bytes, filetype="pdf") as doc:
            return [page.get_text("text").strip() for page in doc]
    except Exception:
        raise service.ServiceError("invalid_pdf", "Could not read the PDF file.", 400)


@router.post(
    "/transliterate/pdf",
    summary="Extract and transliterate the text of a PDF document",
    status_code=status.HTTP_200_OK,
    responses={400: {"description": "Not a readable PDF"}, 413: {"description": "PDF larger than 20 MB"}, **ERROR_RESPONSES},
)
async def pdf_transliterate_endpoint(
    request: Request,
    file: UploadFile = File(...),
    source_language: Optional[str] = Form(None),
) -> Dict[str, Any]:
    """Extracts text page by page from an uploaded PDF and transliterates it line by line."""
    request_id = getattr(request.state, "request_id", service.new_request_id())
    filename = file.filename or "document.pdf"
    try:
        if not filename.lower().endswith(".pdf") and file.content_type != "application/pdf":
            raise service.ServiceError("invalid_pdf", "Only PDF files (.pdf) are supported.", 400)
        pdf_bytes = await file.read(MAX_PDF_BYTES + 1)
        if not pdf_bytes:
            raise service.ServiceError("invalid_pdf", "Uploaded PDF file is empty.", 400)
        if len(pdf_bytes) > MAX_PDF_BYTES:
            raise service.ServiceError("input_too_large", "PDF file exceeds the 20 MB size limit.", 413)

        started = time.perf_counter()
        raw_pages = await run_in_threadpool(_extract_pdf_pages, pdf_bytes)
        pages: List[Dict[str, Any]] = []
        confidences: List[float] = []
        for number, page_text in enumerate(raw_pages, start=1):
            lines = [line.strip() for line in page_text.splitlines() if line.strip()]
            outputs: List[str] = []
            line_confidences: List[float] = []
            page_latency = 0.0
            for line_number, line in enumerate(lines):
                data = await service.transliterate(line, source_language, "rest_pdf", f"{request_id}.{number}.{line_number}")
                outputs.append(data["primary_output"])
                line_confidences.append(data["confidence"])
                page_latency += data["latency_ms"]
            page_confidence = round(sum(line_confidences) / len(line_confidences), 2) if line_confidences else 0.0
            if lines:
                confidences.append(page_confidence)
            pages.append({
                "page": number,
                "input_text": page_text if lines else "",
                "transliterated_text": "\n".join(outputs),
                "confidence": page_confidence,
                "latency_ms": round(page_latency, 2),
            })
    except service.ServiceError as error:
        return error_response(error, request_id)

    return {
        "filename": filename,
        "total_pages": len(raw_pages),
        "pages_with_text": sum(1 for p in pages if p["input_text"]),
        "full_input_text": "\n\n".join(p["input_text"] for p in pages if p["input_text"]),
        "full_transliterated_text": "\n\n".join(p["transliterated_text"] for p in pages if p["transliterated_text"]),
        "average_confidence": round(sum(confidences) / len(confidences), 2) if confidences else 0.0,
        "total_latency_ms": round((time.perf_counter() - started) * 1000, 2),
        "pages": pages,
    }
