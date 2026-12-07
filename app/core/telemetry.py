import time
import logging
from typing import Dict, Any, Optional

logger = logging.getLogger("nexus.telemetry")

class TelemetryEmitter:
    """
    Non-blocking Telemetry and Metrics Emitter.
    Logs latency, confidence distributions, and cache hits;
    prepares payloads for the Kafka telemetry stream.
    """

    def __init__(self):
        self._events_count = 0
        self._total_latency = 0.0

    def emit_transliteration_metric(
        self,
        input_text: str,
        detected_lang: str,
        confidence: float,
        confidence_tier: str,
        latency_ms: float,
        cache_hit: bool,
        session_id: Optional[str] = None
    ) -> Dict[str, Any]:
        self._events_count += 1
        self._total_latency += latency_ms

        event = {
            "timestamp": time.time(),
            "event_type": "transliteration_query",
            "session_id": session_id or "anonymous",
            "input_length": len(input_text),
            "detected_lang": detected_lang,
            "confidence": confidence,
            "confidence_tier": confidence_tier,
            "latency_ms": latency_ms,
            "cache_hit": cache_hit,
        }

        logger.debug(f"[Telemetry] {event}")
        return event

    def get_stats(self) -> Dict[str, Any]:
        avg_latency = round(self._total_latency / max(1, self._events_count), 2)
        return {
            "total_queries": self._events_count,
            "avg_latency_ms": avg_latency,
        }

telemetry = TelemetryEmitter()
