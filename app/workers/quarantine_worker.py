import asyncio
import sys
import logging
from app.core.config import settings
from app.adaptive_learning.quarantine_producer import quarantine_producer
from app.adaptive_learning.validation_worker import quarantine_validator
from app.adaptive_learning.knowledge_updater import knowledge_updater

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("nexus.worker")

async def run_quarantine_worker():
    """
    Background worker that listens to quarantined user corrections,
    runs phonetic sanity, checks multi-session consensus, resolves ToC slot,
    and commits verified updates to the STAIR Table of Contents.
    """
    logger.info(f"[Nexus Worker] Connecting to Kafka at {settings.KAFKA_BOOTSTRAP_SERVERS}...")
    logger.info(f"[Nexus Worker] Active and monitoring quarantine topic '{settings.KAFKA_TOPIC_QUARANTINE}'...")

    try:
        while True:
            # Drain pending local / kafka quarantine events
            events = quarantine_producer.pop_local_events()
            for event in events:
                result = quarantine_validator.process_quarantine_event(event)
                logger.info(f"[Nexus Worker] Validation Result: {result['status']}")

                if result["status"] == "approved":
                    await knowledge_updater.commit_verified_update(
                        input_text=result["input_text"],
                        canonical_kannada=result["canonical_kannada"],
                        toc_path=result["toc_slot"],
                        metadata={"source_event": event.get("tracking_id")}
                    )

            await asyncio.sleep(1)

    except asyncio.CancelledError:
        logger.info("[Nexus Worker] Worker shutting down cleanly.")

if __name__ == "__main__":
    try:
        asyncio.run(run_quarantine_worker())
    except KeyboardInterrupt:
        sys.exit(0)
