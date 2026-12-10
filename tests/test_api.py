"""API-level regression tests for both legacy src.api and modular app.main APIs."""

import unittest

from fastapi.testclient import TestClient

from app.core.config import settings

settings.TESTING = True

from app.core.constants import LanguageCode
from app.main import app as v1_app
from src.api import app as src_app


class TestRestApi(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(src_app)

    def test_health(self):
        response = self.client.get("/api/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "healthy")

    def test_transliterate_rest(self):
        response = self.client.post("/api/transliterate", json={"text": "world"})
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["output"], "ವರ್ಲ್ಡ್")
        self.assertTrue(payload["events"])
        self.assertIn("summary", payload)
        self.assertIn("total_ms", payload)


class TestWebSocketApi(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(src_app)

    def _collect(self, websocket):
        events = []
        while True:
            event = websocket.receive_json()
            events.append(event)
            if event.get("type") in {"done", "error"}:
                return events

    def test_websocket_done_contract(self):
        with self.client.websocket_connect("/ws/transliterate") as websocket:
            websocket.send_json({"text": "machine learning"})
            events = self._collect(websocket)

        done = events[-1]
        self.assertEqual(done["type"], "done")
        self.assertEqual(done["final"], "ಮಷೀನ್ ಲರ್ನಿಂಗ್")
        self.assertIsInstance(done["total_ms"], int)
        self.assertIsInstance(done["summary"], dict)
        self.assertNotIn("text", done)
        self.assertNotIn("totalMs", done)

        tokens = [event for event in events if event["type"] == "token"]
        self.assertEqual(len(tokens), 2)
        self.assertEqual(tokens[0]["kannada"], "ಮಷೀನ್")
        self.assertEqual(tokens[1]["kannada"], "ಲರ್ನಿಂಗ್")
        self.assertEqual(tokens[0]["pronunciation_source"], "cmudict")

    def test_websocket_malformed_json_returns_error(self):
        with self.client.websocket_connect("/ws/transliterate") as websocket:
            websocket.send_text("{not valid json")
            event = websocket.receive_json()
        self.assertEqual(event["type"], "error")

    def test_websocket_empty_input_returns_error(self):
        with self.client.websocket_connect("/ws/transliterate") as websocket:
            websocket.send_json({"text": ""})
            event = websocket.receive_json()
        self.assertEqual(event["type"], "error")


class TestAPIEndpoints(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(v1_app)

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

    def test_transliterate_pdf_endpoint(self):
        import pymupdf
        doc = pymupdf.open()
        page = doc.new_page()
        page.insert_text((72, 72), "Good morning")
        pdf_bytes = doc.tobytes()

        response = self.client.post(
            "/api/v1/transliterate/pdf",
            files={"file": ("sample.pdf", pdf_bytes, "application/pdf")},
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["filename"], "sample.pdf")
        self.assertEqual(data["total_pages"], 1)
        self.assertEqual(data["full_transliterated_text"], "ಗುಡ್ ಮಾರ್ನಿಂಗ್")


if __name__ == "__main__":
    unittest.main()
