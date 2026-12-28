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

    @staticmethod
    def _minimal_pdf(text: str) -> bytes:
        """A one-page PDF with one line of Helvetica text (no PDF library needed)."""
        stream = f"BT /F1 24 Tf 72 720 Td ({text}) Tj ET".encode()
        objects = [
            b"<< /Type /Catalog /Pages 2 0 R >>",
            b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
            b"/Resources << /Font << /F1 5 0 R >> >> >>",
            b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        ]
        out, offsets = bytearray(b"%PDF-1.4\n"), []
        for number, body in enumerate(objects, start=1):
            offsets.append(len(out))
            out += f"{number} 0 obj\n".encode() + body + b"\nendobj\n"
        xref = len(out)
        out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
        out += b"".join(f"{o:010d} 00000 n \n".encode() for o in offsets)
        out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
        return bytes(out)

    def test_transliterate_pdf_endpoint(self):
        response = self.client.post(
            "/api/v1/transliterate/pdf",
            files={"file": ("sample.pdf", self._minimal_pdf("Good morning"), "application/pdf")},
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["filename"], "sample.pdf")
        self.assertEqual(data["total_pages"], 1)
        self.assertEqual(data["pages_with_text"], 1)
        self.assertEqual(data["full_input_text"], "Good morning")
        expected = self.client.post("/api/v1/transliterate", json={"text": "Good morning"}).json()["primary_output"]
        self.assertEqual(data["full_transliterated_text"], expected)
        self.assertTrue(any("\u0c80" <= ch <= "\u0cff" for ch in expected))

    def test_transliterate_pdf_rejects_non_pdf(self):
        response = self.client.post(
            "/api/v1/transliterate/pdf",
            files={"file": ("notes.txt", b"hello", "text/plain")},
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["error"]["code"], "invalid_pdf")

    def test_transliterate_pdf_rejects_corrupt_pdf(self):
        response = self.client.post(
            "/api/v1/transliterate/pdf",
            files={"file": ("broken.pdf", b"not really a pdf", "application/pdf")},
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["error"]["code"], "invalid_pdf")


if __name__ == "__main__":
    unittest.main()
