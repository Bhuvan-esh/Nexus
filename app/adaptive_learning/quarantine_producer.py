import json
import uuid
import time
import logging
from typing import Dict, Any, List
from app.core.config import settings

logger = logging.getLogger("nexus.quarantine")

class QuarantineProducer:
    """
    Kafka Event Producer for the Quarantine Buffer.
    Pushes raw user corrections non-blockingly (<1ms) to the Kafka 'raw-corrections-quarantine' topic.
    Includes in-memory queue fallback for offline dev/test environments.
    """

    def __init__(self):
        self._producer = None
        self._connected = False
        self._local_buffer: List[Dict[str, Any]] = []

    async def initialize(self):
        if settings.TESTING:
            self._connected = False
            logger.info("[QuarantineProducer] Running in test mode: using in-memory quarantine buffer.")
            return

        try:
            import asyncio
            from aiokafka import AIOKafkaProducer
            self._producer = AIOKafkaProducer(
                bootstrap_servers=settings.KAFKA_BOOTSTRAP_SERVERS,
                value_serializer=lambda v: json.dumps(v).encode("utf-8"),
                request_timeout_ms=800
            )
            await asyncio.wait_for(self._producer.start(), timeout=0.8)
            self._connected = True
            logger.info(f"[QuarantineProducer] Connected to Kafka at {settings.KAFKA_BOOTSTRAP_SERVERS}")
        except Exception as e:
            self._connected = False
            logger.info(f"[QuarantineProducer] Kafka unavailable ({e}). Using in-memory quarantine buffer.")

    async def close(self):
        if self._connected and self._producer:
            await self._producer.stop()
            self._connected = False

    async def push_to_quarantine(self, payload: Dict[str, Any]) -> str:
        """
        Publishes a correction event to the quarantine topic.
        Returns tracking ID.
        """
        tracking_id = str(uuid.uuid4())
        event = {
            "tracking_id": tracking_id,
            "timestamp": time.time(),
            **payload
        }

        if self._connected and self._producer:
            try:
                await self._producer.send_and_wait(settings.KAFKA_TOPIC_QUARANTINE, event)
                logger.debug(f"[QuarantineProducer] Event {tracking_id} pushed to Kafka.")
                return tracking_id
            except Exception as e:
                logger.warning(f"[QuarantineProducer] Failed to send to Kafka: {e}. Falling back to local buffer.")

        # Local buffer fallback
        self._local_buffer.append(event)
        return tracking_id

    def pop_local_events(self) -> List[Dict[str, Any]]:
        """Extracts all pending events from the local buffer (for worker consumption)."""
        events = list(self._local_buffer)
        self._local_buffer.clear()
        return events

quarantine_producer = QuarantineProducer()
