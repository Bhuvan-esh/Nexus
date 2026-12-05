"""API-level regression tests for the REST and WebSocket contracts."""

import unittest

from fastapi.testclient import TestClient

from src.api import app


class TestRestApi(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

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
        self.client = TestClient(app)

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


if __name__ == "__main__":
    unittest.main()
