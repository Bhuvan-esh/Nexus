import unittest
import json
from fastapi.testclient import TestClient
from app.main import app

class TestStreamWebSocket(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def test_websocket_stream_transliteration(self):
        with self.client.websocket_connect("/api/v1/transliterate/ws") as websocket:
            # Send keystroke payload
            payload = {"text": "karnataka", "source_language": "kn-Latn"}
            websocket.send_text(json.dumps(payload))
            data_str = websocket.receive_text()
            data = json.loads(data_str)

            self.assertIn("primary_output", data)
            self.assertIn("latency_ms", data)
            self.assertEqual(data["detected_language"], "kn-Latn")

if __name__ == "__main__":
    unittest.main()
