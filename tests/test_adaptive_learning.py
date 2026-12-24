import unittest
import asyncio
from app.pipeline.orchestrator import orchestrator
from app.adaptive_learning.validation_worker import QuarantineValidator
from app.adaptive_learning.knowledge_updater import KnowledgeUpdater

class TestAdaptiveLearningLoop(unittest.TestCase):
    def test_end_to_end_adaptive_update_and_inference(self):
        async def run_loop():
            validator = QuarantineValidator(consensus_threshold=2)
            updater = KnowledgeUpdater()

            # Novel entity
            input_token = "kalburgi"
            correct_kannada = "ಕಲಬುರಗಿ"
            category = "geography/districts/kalaburagi"

            # 1. User 1 submits correction
            ev1 = {"input_text": input_token, "corrected_text": correct_kannada, "session_id": "usr_1", "category_hint": category}
            r1 = validator.process_quarantine_event(ev1)
            self.assertEqual(r1["status"], "pending_consensus")

            # 2. User 2 confirms correction
            ev2 = {"input_text": input_token, "corrected_text": correct_kannada, "session_id": "usr_2", "category_hint": category}
            r2 = validator.process_quarantine_event(ev2)
            self.assertEqual(r2["status"], "approved")

            # 3. Knowledge Updater hot-commits verified node to STAIR ToC
            await updater.commit_verified_update(
                input_text=r2["input_text"],
                canonical_kannada=r2["canonical_kannada"],
                toc_path=r2["toc_slot"]
            )

            # 4. Future inference: STAIR immediately recognizes the updated entity
            resp = orchestrator.process(input_token)
            self.assertEqual(resp.primary_output, correct_kannada)
            self.assertGreaterEqual(resp.confidence, 0.85)

        asyncio.run(run_loop())

if __name__ == "__main__":
    unittest.main()
