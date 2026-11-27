import unittest
from fastapi.testclient import TestClient
from app.core.config import settings
settings.TESTING = True

from app.main import app
from app.core.constants import LanguageCode

class TestAPIEndpoints(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def test_health_endpoint(self):
        response = self.client.get("/api/v1/health")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["status"], "ok")
        self.assertIn("version", data)

    def test_transliterate_endpoint_kannada(self):
        payload = {"text": "ಕನ್ನಡ ನಾಡು"}
        response = self.client.post("/api/v1/transliterate", json=payload)
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["primary_output"], "ಕನ್ನಡ ನಾಡು")
        self.assertEqual(data["detected_language"], LanguageCode.KANNADA)
        self.assertEqual(data["confidence_tier"], "high")

    def test_transliterate_endpoint_romanized(self):
        payload = {"text": "namaskara"}
        response = self.client.post("/api/v1/transliterate", json=payload)
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertIn("primary_output", data)
        self.assertGreater(data["confidence"], 0)
        self.assertIn("latency_ms", data)

    def test_transliterate_batch_endpoint(self):
        payload = {
            "texts": ["namaskara", "karnataka"]
        }
        response = self.client.post("/api/v1/transliterate/batch", json=payload)
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(len(data), 2)

if __name__ == "__main__":
    unittest.main()
