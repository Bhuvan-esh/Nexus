import unittest
from fastapi.testclient import TestClient
from app.core.config import settings
settings.TESTING = True

from app.main import app

class TestFeedbackAPI(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def test_submit_feedback_quarantined(self):
        payload = {
            "input_text": "bengaluru",
            "predicted_text": "ಬೆಂಗಳುರು",
            "corrected_text": "ಬೆಂಗಳೂರು",
            "feedback_type": "manual_correction",
            "category_hint": "geography/districts",
            "session_id": "client-test-1"
        }
        response = self.client.post("/api/v1/feedback", json=payload)
        self.assertEqual(response.status_code, 202)
        data = response.json()
        self.assertEqual(data["status"], "quarantined")
        self.assertIn("tracking_id", data)
        self.assertTrue(len(data["tracking_id"]) > 0)

if __name__ == "__main__":
    unittest.main()
