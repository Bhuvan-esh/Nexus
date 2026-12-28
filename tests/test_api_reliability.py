"""API and WebSocket reliability (production readiness v1.0).

Validation, size limits, malformed Unicode, sanitized errors (no input echo,
no paths, no stack traces), bounded concurrency, timeouts, draining, PRISM
load races and failures, readiness, metrics without user text, and REST /
WebSocket consistency. PRISM is the deterministic fake scorer.
"""

import asyncio
import json
import threading
import time
import unittest

from fastapi.testclient import TestClient

from app.core.config import settings

settings.TESTING = True

from app.core.metrics import metrics  # noqa: E402
from app.db.cache import cache  # noqa: E402
from app.main import MAX_BODY_BYTES, app  # noqa: E402
from app.pipeline.orchestrator import orchestrator  # noqa: E402
from app.pipeline.structural_intelligence.attention.prism_adapter import PrismAdapter, PrismConfig  # noqa: E402
from app.services import transliteration_service as service  # noqa: E402
from tests.fakes import fake_adapter  # noqa: E402

MIXED = "ನಿನ್ನೆ Rahul ಬೆಂಗಳೂರಿಗೆ ಬಂದ"


class ApiTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)
        cls.original_prism = orchestrator.coordinator.prism
        orchestrator.coordinator.prism = fake_adapter()

    @classmethod
    def tearDownClass(cls):
        orchestrator.coordinator.prism = cls.original_prism

    def setUp(self):
        cache._lru.clear()
        service.gate.reset()

    def assert_safe_error(self, response, status, code):
        self.assertEqual(response.status_code, status, response.text)
        body = response.json()
        self.assertEqual(body["error"]["code"], code)
        self.assertTrue(body["error"]["request_id"])
        for leak in ("Traceback", "/home/", "site-packages", ".py\""):
            self.assertNotIn(leak, response.text)
        return body


class RestValidationTests(ApiTestCase):
    def test_oversized_text_413_without_echo(self):
        response = self.client.post("/api/v1/transliterate", json={"text": "q" * (settings.MAX_INPUT_CHARS + 1)})
        self.assert_safe_error(response, 413, "input_too_large")
        self.assertNotIn("q" * 50, response.text)

    def test_oversized_batch_item_and_too_many_items(self):
        big = self.client.post("/api/v1/transliterate/batch", json={"texts": ["ok", "q" * (settings.MAX_INPUT_CHARS + 1)]})
        self.assert_safe_error(big, 413, "input_too_large")
        many = self.client.post("/api/v1/transliterate/batch", json={"texts": ["a"] * (settings.MAX_BATCH_ITEMS + 1)})
        self.assertIn(many.status_code, (413, 422))

    def test_empty_and_wrong_type(self):
        self.assert_safe_error(self.client.post("/api/v1/transliterate", json={"text": ""}), 422, "invalid_request")
        self.assert_safe_error(self.client.post("/api/v1/transliterate", json={"text": 12}), 422, "invalid_request")
        self.assert_safe_error(self.client.post("/api/v1/transliterate", json={}), 422, "invalid_request")

    def test_whitespace_only_is_accepted_and_reported_empty(self):
        body = self.client.post("/api/v1/transliterate", json={"text": "   \n "}).json()
        self.assertEqual(body["primary_output"], "")
        self.assertIn("empty-input", body["warnings"])

    def test_malformed_json(self):
        response = self.client.post("/api/v1/transliterate", content=b"{not json", headers={"content-type": "application/json"})
        self.assert_safe_error(response, 422, "invalid_request")

    def test_unpaired_surrogate_is_rejected_cleanly(self):
        raw = b'{"text": "abc \\ud800 def"}'
        response = self.client.post("/api/v1/transliterate", content=raw, headers={"content-type": "application/json"})
        self.assert_safe_error(response, 422, "invalid_unicode")

    def test_body_size_limit_content_length_and_chunked(self):
        big = b'{"text": "' + b"a" * (MAX_BODY_BYTES + 10) + b'"}'
        response = self.client.post("/api/v1/transliterate", content=big, headers={"content-type": "application/json"})
        self.assert_safe_error(response, 413, "payload_too_large")

        def chunks():
            yield b'{"text": "'
            for _ in range(MAX_BODY_BYTES // 65536 + 2):
                yield b"a" * 65536
            yield b'"}'
        chunked = self.client.post("/api/v1/transliterate", content=chunks(), headers={"content-type": "application/json"})
        self.assert_safe_error(chunked, 413, "payload_too_large")

    def test_request_id_header_is_echoed_or_generated(self):
        response = self.client.post("/api/v1/transliterate", json={"text": "hello"}, headers={"X-Request-ID": "abc123"})
        self.assertEqual(response.headers["x-request-id"], "abc123")
        self.assertTrue(self.client.get("/api/v1/health").headers["x-request-id"])

    def test_internal_errors_are_generic(self):
        original = orchestrator.process

        def boom(*args, **kwargs):
            raise RuntimeError("secret detail /home/user/private/path.py")
        orchestrator.process = boom
        try:
            response = self.client.post("/api/v1/transliterate", json={"text": "uniqueinputxyz"})
            body = self.assert_safe_error(response, 500, "internal_error")
            self.assertNotIn("secret", response.text)
            self.assertNotIn("uniqueinputxyz", json.dumps(body))
        finally:
            orchestrator.process = original

    def test_cache_hit_flag_and_identical_output(self):
        first = self.client.post("/api/v1/transliterate", json={"text": MIXED}).json()
        second = self.client.post("/api/v1/transliterate", json={"text": MIXED}).json()
        self.assertFalse(first["cache_hit"])
        self.assertTrue(second["cache_hit"])
        self.assertEqual(first["primary_output"], second["primary_output"])


class EngineStatusTests(ApiTestCase):
    def test_engines_and_ready_expose_no_paths(self):
        for url in ("/api/v1/engines", "/api/v1/health/ready", "/api/v1/health"):
            text = self.client.get(url).text
            self.assertNotIn("/home/", text, url)
            self.assertNotIn("Desktop", text, url)

    def test_liveness_never_loads_the_model(self):
        adapter = PrismAdapter(PrismConfig(enabled=True))
        orchestrator.coordinator.prism, previous = adapter, orchestrator.coordinator.prism
        try:
            self.assertEqual(self.client.get("/api/v1/health").status_code, 200)
            self.assertFalse(adapter.load_attempted)
        finally:
            orchestrator.coordinator.prism = previous

    def test_readiness_with_prism_required_and_missing_checkpoint(self):
        config = PrismConfig(enabled=True)
        config.checkpoint = config.checkpoint.with_name("does-not-exist.pt")
        config.required = True
        adapter = PrismAdapter(config)
        self.assertFalse(adapter.available)
        orchestrator.coordinator.prism, previous = adapter, orchestrator.coordinator.prism
        try:
            response = self.client.get("/api/v1/health/ready")
            self.assertEqual(response.status_code, 503)
            body = response.json()
            self.assertFalse(body["ready"])
            self.assertEqual(body["prism"]["reason"], "FileNotFoundError")
            self.assertNotIn("/", body["prism"]["checkpoint"])  # file name only, never a directory path
            # The pipeline still serves (fallback) and says so.
            result = self.client.post("/api/v1/transliterate", json={"text": "hello"}).json()
            self.assertTrue(any(w.startswith("prism-unavailable") for w in result["warnings"]))
        finally:
            orchestrator.coordinator.prism = previous

    def test_readiness_ok_with_fake_prism(self):
        self.assertEqual(self.client.get("/api/v1/health/ready").status_code, 200)


class MetricsTests(ApiTestCase):
    def test_metrics_count_requests_without_user_text(self):
        secret = "Zqxwsecretword"
        self.client.post("/api/v1/transliterate", json={"text": secret})
        snap = self.client.get("/api/v1/metrics").json()
        self.assertGreaterEqual(snap["requests"]["by_channel"]["rest"]["ok"], 1)
        self.assertIn("p95_ms", snap["latency"]["rest"])
        self.assertIn("hit_rate", snap["cache"])
        self.assertIn("vmrss_mb", snap["process"])
        self.assertNotIn(secret, json.dumps(snap))
        prom = self.client.get("/api/v1/metrics/prometheus").text
        self.assertIn('nexus_requests_total{channel="rest",outcome="ok"}', prom)
        self.assertNotIn(secret, prom)

    def test_metrics_can_be_disabled(self):
        settings.METRICS_ENABLED = False
        try:
            self.assertEqual(self.client.get("/api/v1/metrics").status_code, 404)
        finally:
            settings.METRICS_ENABLED = True


class WebSocketTests(ApiTestCase):
    def legacy(self, ws, payload):
        ws.send_text(payload if isinstance(payload, str) else json.dumps(payload))
        return json.loads(ws.receive_text())

    def test_legacy_ws_errors_keep_connection_open(self):
        with self.client.websocket_connect("/api/v1/transliterate/ws") as ws:
            self.assertEqual(self.legacy(ws, "{bad json")["error"]["code"], "invalid_json")
            self.assertEqual(self.legacy(ws, "[1, 2]")["error"]["code"], "invalid_input")
            self.assertEqual(self.legacy(ws, {"text": 5})["error"]["code"], "invalid_input")
            self.assertEqual(self.legacy(ws, {"text": "q" * (settings.MAX_INPUT_CHARS + 1)})["error"]["code"], "input_too_large")
            self.assertEqual(self.legacy(ws, '{"text": "a \\ud800"}')["error"]["code"], "invalid_unicode")
            ok = self.legacy(ws, {"text": MIXED})
            self.assertIn("ರಾಹುಲ್", ok["primary_output"])

    def test_frontend_ws_errors_are_events_and_connection_survives(self):
        with self.client.websocket_connect("/ws/transliterate") as ws:
            ws.send_text("{bad")
            event = json.loads(ws.receive_text())
            self.assertEqual((event["type"], event["code"]), ("error", "invalid_json"))
            ws.send_text(json.dumps({"text": "q" * (settings.MAX_INPUT_CHARS + 1)}))
            self.assertEqual(json.loads(ws.receive_text())["code"], "input_too_large")
            ws.send_text(json.dumps({"text": MIXED}))
            while True:
                event = json.loads(ws.receive_text())
                if event["type"] in ("done", "error"):
                    break
            self.assertEqual(event["type"], "done")

    def test_oversized_ws_message_bytes(self):
        with self.client.websocket_connect("/api/v1/transliterate/ws") as ws:
            payload = json.dumps({"text": "a", "pad": "x" * (settings.MAX_WS_MESSAGE_BYTES + 1)})
            self.assertEqual(self.legacy(ws, payload)["error"]["code"], "input_too_large")

    def test_rest_legacy_ws_and_frontend_ws_agree(self):
        for text in (MIXED, "Hello, Priya!", "ಕನ್ನಡ ನಾಡು", "ನಾನು  Google\nಮತ್ತು Microsoft"):
            rest = self.client.post("/api/v1/transliterate", json={"text": text}).json()["primary_output"]
            with self.client.websocket_connect("/api/v1/transliterate/ws") as ws:
                legacy = self.legacy(ws, {"text": text})["primary_output"]
            with self.client.websocket_connect("/ws/transliterate") as ws:
                ws.send_text(json.dumps({"text": text}))
                while True:
                    event = json.loads(ws.receive_text())
                    if event["type"] in ("done", "error"):
                        break
            self.assertEqual(rest, legacy, text)
            self.assertEqual(rest, event["final"], text)


class GateTests(unittest.TestCase):
    """Bounded concurrency, queue limit, timeouts and draining (no HTTP)."""

    def run_async(self, coro):
        return asyncio.run(coro)

    def test_rejects_beyond_concurrency_plus_queue(self):
        gate = service.PipelineGate(max_concurrency=1, max_queue=1, queue_timeout=5)
        release = threading.Event()

        async def go():
            slow = [asyncio.ensure_future(gate.run(release.wait, 5, timeout=10)) for _ in range(2)]
            await asyncio.sleep(0.05)
            with self.assertRaises(service.ServiceError) as ctx:
                await gate.run(lambda: None, timeout=1)
            self.assertEqual((ctx.exception.code, ctx.exception.status, ctx.exception.retry_after), ("busy", 503, 1))
            release.set()
            await asyncio.gather(*slow)
            self.assertEqual(gate.pending, 0)
        self.run_async(go())

    def test_queue_timeout(self):
        gate = service.PipelineGate(max_concurrency=1, max_queue=4, queue_timeout=0.05)
        release = threading.Event()

        async def go():
            holder = asyncio.ensure_future(gate.run(release.wait, 5, timeout=10))
            await asyncio.sleep(0.02)
            with self.assertRaises(service.ServiceError) as ctx:
                await gate.run(lambda: None, timeout=1)
            self.assertEqual(ctx.exception.code, "busy")
            release.set()
            await holder
        self.run_async(go())

    def test_request_timeout_releases_slot_only_when_work_ends(self):
        gate = service.PipelineGate(max_concurrency=1, max_queue=0, queue_timeout=0)

        async def go():
            with self.assertRaises(service.ServiceError) as ctx:
                await gate.run(time.sleep, 0.3, timeout=0.05)
            self.assertEqual((ctx.exception.code, ctx.exception.status), ("timeout", 504))
            self.assertEqual(gate.pending, 1)  # still running in its thread
            await asyncio.sleep(0.4)
            self.assertEqual(gate.pending, 0)
            self.assertEqual(await gate.run(lambda: 42, timeout=1), 42)
        self.run_async(go())

    def test_one_slow_request_does_not_block_others(self):
        gate = service.PipelineGate(max_concurrency=2, max_queue=4, queue_timeout=5)

        async def go():
            slow = asyncio.ensure_future(gate.run(time.sleep, 0.5, timeout=5))
            await asyncio.sleep(0.02)
            started = time.perf_counter()
            await gate.run(lambda: None, timeout=5)
            self.assertLess(time.perf_counter() - started, 0.2)
            await slow
        self.run_async(go())

    def test_drain_rejects_new_work(self):
        gate = service.PipelineGate(max_concurrency=1, max_queue=1, queue_timeout=1)
        gate.drain()

        async def go():
            with self.assertRaises(service.ServiceError) as ctx:
                await gate.run(lambda: None, timeout=1)
            self.assertEqual(ctx.exception.code, "shutting_down")
        self.run_async(go())


class PrismLoadingTests(unittest.TestCase):
    def test_concurrent_first_use_loads_the_model_once(self):
        adapter = PrismAdapter(PrismConfig(enabled=True))
        calls = []

        def fake_load():
            calls.append(1)
            time.sleep(0.1)
            from tests.fakes import FakeScorer
            return FakeScorer()
        adapter._load_scorer = fake_load
        results = []
        threads = [threading.Thread(target=lambda: results.append(adapter.available)) for _ in range(16)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(len(calls), 1)
        self.assertEqual(results, [True] * 16)

    def test_load_failure_falls_back_without_raising_and_is_not_retried(self):
        adapter = PrismAdapter(PrismConfig(enabled=True))
        calls = []

        def failing():
            calls.append(1)
            raise OSError("disk error at /secret/path")
        adapter._load_scorer = failing
        self.assertFalse(adapter.available)
        self.assertFalse(adapter.available)
        self.assertEqual(len(calls), 1)
        self.assertIsNone(adapter.score(["ಕ"], "", ""))
        self.assertEqual(adapter.public_status()["reason"], "OSError")
        self.assertEqual(metrics.model_load_error, "OSError")


if __name__ == "__main__":
    unittest.main()
