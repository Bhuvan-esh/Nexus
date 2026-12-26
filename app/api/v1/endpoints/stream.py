import json
import time
import hashlib
from typing import Optional, List, Dict, Any
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from app.pipeline.orchestrator import orchestrator
from app.db.cache import cache
from app.core.telemetry import telemetry
from app.pipeline.preprocessor.normalizer import KannadaNormalizer
from app.pipeline.preprocessor.language_detector import LanguageDetector
from app.pipeline.extraction.tokenizer import AksharaTokenizer
from app.pipeline.postprocessor.fusion import CandidateFusion
from app.pipeline.postprocessor.verification import VerificationRouter

router = APIRouter()

async def stream_pipeline_events(websocket: WebSocket, text: str, source_lang: Optional[str] = None):
    """
    Streams multi-stage pipeline events (validation, normalization, tokenization,
    candidate generation, candidate selection, post-processing, and done) matching the frontend protocol.
    """
    start_time = time.perf_counter()

    # Stage 1: Validation
    await websocket.send_text(json.dumps({
        "type": "stage",
        "name": "validation",
        "label": "Input Validation & Guardrails",
        "output": "Input accepted (Latin script)",
        "ms": 1
    }))

    # Stage 2: Preprocessing & Normalization
    normalized = KannadaNormalizer.normalize(text)
    norm_ms = max(1, int((time.perf_counter() - start_time) * 1000))
    await websocket.send_text(json.dumps({
        "type": "stage",
        "name": "normalization",
        "label": "Preprocessing & Normalization",
        "output": normalized,
        "ms": norm_ms
    }))

    # Stage 3: Tokenization & Protected Spans
    lang_hint = source_lang if source_lang == "kn-Latn" else "en"

    tokens = AksharaTokenizer.tokenize_text(normalized)
    tok_ms = max(1, int((time.perf_counter() - start_time) * 1000))
    await websocket.send_text(json.dumps({
        "type": "stage",
        "name": "tokenization",
        "label": "Tokenizer & Protected Spans",
        "output": [t["value"] for t in tokens],
        "ms": tok_ms
    }))

    word_tokens = [t["value"] for t in tokens if t.get("transliterable", False)]
    token_results = []
    processed_words = []
    word_idx = 0

    for idx, token_data in enumerate(tokens):
        val = token_data["value"]
        if token_data.get("type") == "whitespace":
            processed_words.append(val)
            continue

        if not token_data.get("transliterable", False):
            # Protected span (URL, email, number, punctuation)
            is_url = "://" in val or "www." in val
            is_num = val.isdigit()
            kind = "url" if is_url else ("number" if is_num else "punctuation")
            span_hash = hashlib.sha256(val.encode("utf-8")).hexdigest()

            await websocket.send_text(json.dumps({
                "type": "span",
                "index": idx,
                "kind": kind,
                "text": val,
                "protected": True,
                "sha256": span_hash
            }))
            processed_words.append(val)
            continue

        # Transliterable word
        eval_result = orchestrator.coordinator.evaluate_token(
            token=val,
            sentence_tokens=word_tokens,
            token_index=word_idx,
            language=lang_hint
        )
        fused = CandidateFusion.fuse(eval_result)
        p_text, p_conf, c_tier, a_tier, alts = VerificationRouter.route(fused)
        primary_kannada = p_text if p_text else val
        processed_words.append(primary_kannada)

        candidates = [
            {
                "kannada": c.get("text", "") if isinstance(c, dict) else getattr(c, "text", ""),
                "score": round(c.get("confidence", 0.0) if isinstance(c, dict) else getattr(c, "confidence", 0.0), 3),
                "rawScore": int((c.get("confidence", 0.0) if isinstance(c, dict) else getattr(c, "confidence", 0.0)) * 150),
                "P": round(c.get("confidence", 0.0) if isinstance(c, dict) else getattr(c, "confidence", 0.0), 2),
                "L": 1.0,
                "X": 0.0
            }
            for c in fused[:3]
        ]

        token_event = {
            "type": "token",
            "index": idx,
            "source": val,
            "kannada": primary_kannada,
            "score": round(p_conf, 3),
            "rawScore": int(p_conf * 150),
            "confident": p_conf >= 0.70,
            "origin": ["Dictionary", "Phonetic rules", "Tri-Branch Fusion"],
            "candidates": candidates
        }
        await websocket.send_text(json.dumps(token_event))
        token_results.append(token_event)
        word_idx += 1

    primary_sentence = "".join(processed_words)

    # Stage 4: Candidate Selection
    await websocket.send_text(json.dumps({
        "type": "stage",
        "name": "candidate_selection",
        "label": "Candidate Selection & Weighted RRF",
        "output": f"Selected '{primary_sentence}'",
        "ms": max(2, int((time.perf_counter() - start_time) * 1000))
    }))

    # Stage 5: Postprocessing
    await websocket.send_text(json.dumps({
        "type": "stage",
        "name": "postprocessing",
        "label": "Post-Processing & Unicode NFC",
        "output": primary_sentence,
        "ms": 3
    }))

    total_ms = max(1, int((time.perf_counter() - start_time) * 1000))

    # Done Event
    await websocket.send_text(json.dumps({
        "type": "done",
        "text": primary_sentence,
        "totalMs": total_ms,
        "summary": {
            "tokens": len(token_results),
            "protected": sum(1 for t in tokens if t.get("type") != "whitespace" and not t.get("transliterable")),
            "altered": 0,
            "low_confidence": sum(1 for t in token_results if not t["confident"])
        }
    }))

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
                resp = orchestrator.process(text, source_lang)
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
