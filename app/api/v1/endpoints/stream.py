import json
import time
import hashlib
from typing import Optional, List, Dict, Any
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from starlette.concurrency import run_in_threadpool
from app.core.constants import LanguageCode
from app.pipeline.orchestrator import orchestrator
from app.db.cache import cache
from app.core.telemetry import telemetry
from app.pipeline.preprocessor.normalizer import KannadaNormalizer
from app.pipeline.preprocessor.language_detector import LanguageDetector
from app.pipeline.extraction.tokenizer import AksharaTokenizer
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

    normalized = KannadaNormalizer.normalize(text)
    if not normalized:
        return [{"type": "error", "message": "Input is empty after normalization."}]
    stage("validation", "Input Validation & Guardrails", "Input accepted")
    stage("normalization", "Preprocessing & Normalization", normalized)
    detected, _ = LanguageDetector.detect(normalized)
    tokens = AksharaTokenizer.tokenize_text(normalized)
    stage("tokenization", "Tokenizer & Protected Spans", [t["value"] for t in tokens if t["type"] != "whitespace"])

    if detected == LanguageCode.KANNADA:
        outputs, words, warnings = [t["value"] for t in tokens], [], ["input-already-kannada: preserved unchanged"]
    else:
        outputs, words, warnings = orchestrator.transliterate_tokens(tokens)
    by_index = {w.index: w for w in words}
    prism_status = orchestrator.coordinator.prism.status()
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


async def stream_pipeline_events(websocket: WebSocket, text: str, source_lang: Optional[str] = None):
    """Compute the pipeline (in a worker thread) and stream its events."""
    try:
        events = await run_in_threadpool(_pipeline_events, text, source_lang)
    except Exception as exc:  # report, never leave the client hanging
        events = [{"type": "error", "message": f"Transliteration pipeline error: {exc}"}]
    for event in events:
        await websocket.send_text(json.dumps(event, ensure_ascii=False))


@router.websocket("/transliterate/ws")
async def websocket_transliterate_stream(websocket: WebSocket):
    """
    WebSocket endpoint for transliteration.
    Returns full response object as first message (for API/test compatibility),
    and supports continuous streaming queries.
    """
    await websocket.accept()
    try:
        while True:
            raw_msg = await websocket.receive_text()
            if not raw_msg:
                continue

            try:
                data = json.loads(raw_msg)
            except json.JSONDecodeError:
                await websocket.send_text(json.dumps({"error": "Invalid JSON format"}))
                continue

            text = data.get("text", "")
            source_lang = data.get("source_language", None)
            session_id = data.get("session_id", "ws-client")

            if not text:
                await websocket.send_text(json.dumps({"primary_output": "", "alternatives": []}))
                continue

            start_t = time.perf_counter()
            cache_key = cache.make_key(text, source_lang)
            cached_result = await cache.get(cache_key)

            if cached_result:
                response_data = cached_result
                cache_hit = True
            else:
                resp = await run_in_threadpool(orchestrator.process, text, source_lang)
                response_data = resp.model_dump()
                await cache.set(cache_key, response_data)
                cache_hit = False

            latency_ms = round((time.perf_counter() - start_t) * 1000, 2)
            response_data["latency_ms"] = latency_ms
            response_data["cache_hit"] = cache_hit

            telemetry.emit_transliteration_metric(
                input_text=text,
                detected_lang=response_data.get("detected_language", "unknown"),
                confidence=response_data.get("confidence", 0.0),
                confidence_tier=response_data.get("confidence_tier", "low"),
                latency_ms=latency_ms,
                cache_hit=cache_hit,
                session_id=session_id
            )

            await websocket.send_text(json.dumps(response_data))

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

            try:
                data = json.loads(raw_msg)
            except json.JSONDecodeError:
                await websocket.send_text(json.dumps({"error": "Invalid JSON"}))
                continue

            text = data.get("text", "").strip()
            if not text:
                await websocket.send_text(json.dumps({"type": "done", "totalMs": 0}))
                continue

            await stream_pipeline_events(websocket, text, data.get("source_language"))

    except WebSocketDisconnect:
        pass
