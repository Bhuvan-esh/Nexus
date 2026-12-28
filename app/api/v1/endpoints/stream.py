import json
import time
import hashlib
from typing import Optional, List, Dict, Any
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from app.pipeline.orchestrator import orchestrator
from app.core.config import settings
from app.core.telemetry import telemetry
from app.services import transliteration_service as service
from app.pipeline.postprocessor.fusion import CandidateFusion
from app.pipeline.postprocessor.verification import VerificationRouter

router = APIRouter()

def _pipeline_events(text: str, source_lang: Optional[str] = None) -> List[Dict[str, Any]]:
    """Run the real pipeline and describe it as frontend stream events.

    Token events carry the selected spelling, calibrated confidence, the
    engines that supported it (``origin``), up to five ranked candidates with
    their fusion features (P = phonetic, L = STAIR lexical, X = PRISM context)
    and ``pre``, the exact source text between the previous token and this
    one, so the client can rebuild the sentence without inventing spacing.
    """
    start_time = time.perf_counter()
    events: List[Dict[str, Any]] = []

    def stage(name: str, label: str, output: Any) -> None:
        events.append({"type": "stage", "name": name, "label": label, "output": output,
                       "ms": max(1, int((time.perf_counter() - start_time) * 1000))})

    normalized, tokens = orchestrator.prepare(text)
    if not normalized:
        return [{"type": "error", "message": "Input is empty after normalization."}]
    stage("validation", "Input Validation & Guardrails", "Input accepted")
    stage("normalization", "Preprocessing & Normalization", normalized)
    stage("tokenization", "Tokenizer & Protected Spans", [t["value"] for t in tokens if t["type"] != "whitespace"])
    # Token-level routing (same as the REST path): Kannada words are preserved,
    # Latin-script words are transliterated even inside Kannada sentences.
    _, _, profile, route_warnings = orchestrator.route(normalized, tokens, source_lang)

    if not profile.needs_transliteration and profile.kannada_words:
        outputs, words, warnings = [t["value"] for t in tokens], [], route_warnings + ["input-already-kannada: preserved unchanged"]
    else:
        outputs, words, warnings = orchestrator.transliterate_tokens(tokens)
        warnings = route_warnings + warnings
    by_index = {w.index: w for w in words}
    orchestrator.coordinator.prism.available  # resolve lazily (worker thread)
    prism_status = orchestrator.coordinator.prism.public_status()  # no paths / exception text
    stage("pronunciation", "Pronunciation Analysis (G2P)", {
        w.source: (w.pronunciation.get("source"), " ".join(w.pronunciation.get("phonemes", [])))
        for w in words
    })
    stage("candidate_generation", "Phonetic Engine + STAIR Retrieval",
          {w.source: 1 + len(w.alternatives) for w in words})
    stage("contextual_scoring", "PRISM Contextual Scoring",
          "PRISM available" if prism_status["available"] else f"PRISM unavailable: {prism_status.get('reason')}")

    pre = ""
    token_events = 0
    for index, token in enumerate(tokens):
        if token["type"] == "whitespace":
            pre += token["value"]
            continue
        word = by_index.get(index)
        if word is not None:
            candidates = [{
                "kannada": word.kannada,
                "score": round(word.confidence, 3),
                "rawScore": None,
                "P": word.features.get("P"), "L": word.features.get("L"), "X": word.features.get("X"),
                "sources": word.sources,
            }] + [{
                "kannada": alt.text,
                "score": round(alt.confidence, 3),
                "rawScore": alt.fused_score,
                "P": (alt.features or {}).get("P"), "L": (alt.features or {}).get("L"), "X": (alt.features or {}).get("X"),
                "sources": alt.source.split("+"),
            } for alt in word.alternatives]
            events.append({
                "type": "token",
                "index": index,
                "pre": pre,
                "source": word.source,
                "kannada": word.kannada,
                "score": round(word.confidence, 3),
                "raw_score": round(word.confidence * 150),
                "confident": word.confidence_tier.value == "high",
                "ambiguous": word.ambiguous,
                "origin": [ORIGIN_LABELS.get(s, s) for s in word.sources] or ["Unchanged"],
                "candidates": candidates,
                "pronunciation": word.pronunciation,
                "pronunciation_source": word.pronunciation.get("source"),
                "warnings": word.warnings,
            })
            token_events += 1
        else:
            value = token["value"]
            events.append({
                "type": "span",
                "index": index,
                "pre": pre,
                "kind": token.get("type", "text") if token["type"] != "word" else "kannada",
                "text": value,
                "protected": True,
                "sha256": hashlib.sha256(value.encode("utf-8")).hexdigest(),
            })
        pre = ""

    final = "".join(outputs)
    stage("candidate_selection", "Candidate Fusion (Phonetic + PRISM + STAIR)", final)
    stage("postprocessing", "Post-Processing & Unicode NFC", final)
    events.append({
        "type": "done",
        "final": final,
        "total_ms": max(1, int((time.perf_counter() - start_time) * 1000)),
        "summary": {
            "tokens": token_events,
            "protected": sum(1 for t in tokens if t["type"] != "whitespace" and t.get("script") != "latn"),
            "altered": 0,
            "low_confidence": sum(1 for w in words if w.confidence_tier.value == "low"),
            "ambiguous": sum(1 for w in words if w.ambiguous),
        },
        "engines": {"prism": prism_status["available"]},
        "warnings": warnings,
    })
    return events


ORIGIN_LABELS = {"phonetic": "Phonetic engine", "prism": "PRISM context", "stair": "STAIR retrieval"}


def _parse_message(raw_msg: str) -> dict:
    """Decode one WebSocket message: size limit, JSON object required."""
    if len(raw_msg.encode("utf-8", "surrogatepass")) > settings.MAX_WS_MESSAGE_BYTES:
        raise service.ServiceError("input_too_large", f"Message exceeds {settings.MAX_WS_MESSAGE_BYTES} bytes.", 413)
    try:
        data = json.loads(raw_msg)
    except (json.JSONDecodeError, ValueError):
        raise service.ServiceError("invalid_json", "Message is not valid JSON.", 400)
    if not isinstance(data, dict):
        raise service.ServiceError("invalid_input", "Message must be a JSON object with a 'text' field.", 422)
    return data


async def _send_error(websocket: WebSocket, error: service.ServiceError, request_id: str, frontend: bool) -> None:
    payload = error.payload(request_id)
    if frontend:
        payload = {"type": "error", "message": error.message, "code": error.code, "request_id": request_id}
    else:  # legacy key kept for clients that read "error" as a string
        payload["error"]["detail"] = error.message
    await websocket.send_text(json.dumps(payload, ensure_ascii=False))


async def stream_pipeline_events(websocket: WebSocket, text: str, source_lang: Optional[str] = None):
    """Compute the pipeline (shared service: validation, bounded concurrency, timeout) and stream its events."""
    request_id = service.new_request_id()
    try:
        events = await service.stream_events(text, source_lang, _pipeline_events, request_id=request_id)
    except service.ServiceError as error:
        await _send_error(websocket, error, request_id, frontend=True)
        return
    for event in events:
        await websocket.send_text(json.dumps(event, ensure_ascii=False))


@router.websocket("/transliterate/ws")
async def websocket_transliterate_stream(websocket: WebSocket):
    """
    WebSocket endpoint returning the same response object as POST /transliterate
    for every message (same validation, cache and pipeline).
    """
    await websocket.accept()
    try:
        while True:
            raw_msg = await websocket.receive_text()
            if not raw_msg:
                continue
            request_id = service.new_request_id()
            try:
                data = _parse_message(raw_msg)
                text = data.get("text", "")
                if isinstance(text, str) and not text:
                    await websocket.send_text(json.dumps({"primary_output": "", "alternatives": []}))
                    continue
                response_data = await service.transliterate(text, data.get("source_language"), "ws", request_id)
            except service.ServiceError as error:
                await _send_error(websocket, error, request_id, frontend=False)
                continue
            telemetry.emit_transliteration_metric(
                input_text=text,
                detected_lang=response_data.get("detected_language", "unknown"),
                confidence=response_data.get("confidence", 0.0),
                confidence_tier=response_data.get("confidence_tier", "low"),
                latency_ms=response_data.get("latency_ms", 0.0),
                cache_hit=bool(response_data.get("cache_hit")),
                session_id=data.get("session_id", "ws-client") if isinstance(data.get("session_id"), str) else "ws-client",
            )
            await websocket.send_text(json.dumps(response_data, ensure_ascii=False))
    except WebSocketDisconnect:
        pass


@router.websocket("/ws/transliterate")
async def websocket_frontend_streaming(websocket: WebSocket):
    """
    Dedicated endpoint for the frontend WebSocket client (stream.js).
    Streams fine-grained pipeline stages, token scores, and candidates.
    """
    await websocket.accept()
    try:
        while True:
            raw_msg = await websocket.receive_text()
            if not raw_msg:
                continue
            request_id = service.new_request_id()
            try:
                data = _parse_message(raw_msg)
            except service.ServiceError as error:
                await _send_error(websocket, error, request_id, frontend=True)
                continue
            text = data.get("text", "")
            if isinstance(text, str) and not text.strip():
                await websocket.send_text(json.dumps({"type": "done", "final": "", "total_ms": 0, "summary": {}}))
                continue
            await stream_pipeline_events(websocket, text, data.get("source_language"))
    except WebSocketDisconnect:
        pass
