import json
import logging
from typing import Dict, Any, List
from app.pipeline.orchestrator import orchestrator
from app.db.cache import cache

logger = logging.getLogger("nexus.adaptive_learning")

class KnowledgeUpdater:
    """
    Safe Knowledge Base Updater and Active Learning Staging Engine.
    Atomically updates the STAIR Table of Contents and Hot-Cache,
    and stages verified samples for offline transformer fine-tuning.
    """

    def __init__(self):
        self._staged_training_samples: List[Dict[str, Any]] = []

    async def commit_verified_update(self, input_text: str, canonical_kannada: str, toc_path: str, metadata: Dict[str, Any] = None) -> bool:
        """
        Executes atomic live knowledge update:
        1. Registers the new node in the STAIR ToC tree without restarting the server.
        2. Updates the hot cache.
        3. Stages training pair for active learning batch fine-tuning.
        """
        metadata = metadata or {}
        metadata["verified_by"] = "adaptive_learning_pipeline"

        # 1. Update STAIR ToC in memory
        retriever = orchestrator.coordinator.retriever
        retriever.register_verified_node(
            category_path=toc_path,
            canonical_kannada=canonical_kannada,
            aliases=[input_text.lower()],
            metadata=metadata
        )
        logger.info(f"[KnowledgeUpdater] Hot-updated ToC node: {toc_path} -> {canonical_kannada} ({input_text})")

        # 2. Invalidate / Update Hot Cache
        cache_key = cache.make_key(input_text)
        await cache.delete(cache_key)

        # 3. Stage for active learning model fine-tuning
        sample = {
            "input_token": input_text,
            "target_kannada": canonical_kannada,
            "category": toc_path,
        }
        self._staged_training_samples.append(sample)
        logger.info(f"[KnowledgeUpdater] Staged sample for active learning: {sample}")

        return True

    def get_staged_samples(self) -> List[Dict[str, Any]]:
        return list(self._staged_training_samples)

knowledge_updater = KnowledgeUpdater()
