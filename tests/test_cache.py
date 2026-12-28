"""Cache correctness (production readiness v1.0).

Keys hash the exact text and include a pipeline fingerprint; entries expire
(LRU and Redis); values are copies; Redis failures fall back and recover; a
model/tokenizer/fusion/STAIR change can never serve a stale result.
"""

import asyncio
import threading
import time
import unittest
from dataclasses import replace

from app.core.config import settings
from app.db.cache import KEY_PREFIX, HotCache


class FakeRedis:
    """Minimal async Redis double that can be switched off and on."""

    def __init__(self, up=True):
        self.up = up
        self.store = {}
        self.calls = []

    def _check(self, name):
        self.calls.append(name)
        if not self.up:
            raise ConnectionError("redis down")

    async def ping(self):
        self._check("ping")
        return True

    async def get(self, key):
        self._check("get")
        return self.store.get(key)

    async def set(self, key, value, ex=None):
        self._check("set")
        self.store[key] = value

    async def delete(self, key):
        self._check("delete")
        self.store.pop(key, None)

    async def flushdb(self):  # must never be called
        self.calls.append("flushdb")
        self.store.clear()

    async def scan_iter(self, match=None, count=None):
        self._check("scan")
        prefix = (match or "*").rstrip("*")
        for key in list(self.store):
            if key.startswith(prefix):
                yield key

    async def close(self):
        pass


def run(coro):
    return asyncio.run(coro)


class KeyTests(unittest.TestCase):
    def key(self, text, lang=None, fp="fp1"):
        return HotCache.make_key(text, lang, fingerprint=fp)

    def test_key_has_version_fingerprint_and_language(self):
        key = self.key("Namaskara", "kn-Latn")
        self.assertTrue(key.startswith(f"{KEY_PREFIX}{HotCache.KEY_VERSION}:fp1:kn-latn:"))
        self.assertNotIn("Namaskara", key)  # text is hashed, never stored in the key

    def test_case_punctuation_whitespace_and_unicode_form_are_distinct(self):
        variants = ["DNA", "dna", "Dna", "DNA.", "DNA!", " DNA", "DNA ", "DNA\n", "ಕೊ", "ಕೊ"]
        keys = {self.key(v) for v in variants}
        self.assertEqual(len(keys), len(variants))

    def test_same_text_same_key(self):
        self.assertEqual(self.key("ನಿನ್ನೆ Rahul ಬಂದ"), self.key("ನಿನ್ನೆ Rahul ಬಂದ"))

    def test_mixed_language_text_keys(self):
        self.assertNotEqual(self.key("ನಿನ್ನೆ Rahul ಬಂದ"), self.key("ನಿನ್ನೆ rahul ಬಂದ"))

    def test_language_hint_is_part_of_key(self):
        self.assertNotEqual(self.key("Rahul", "kn"), self.key("Rahul", None))

    def test_fingerprint_change_changes_key(self):
        self.assertNotEqual(self.key("Rahul", fp="model-a"), self.key("Rahul", fp="model-b"))

    def test_lone_surrogate_does_not_crash_key(self):
        self.assertTrue(self.key("ab\ud800cd"))

    def test_fingerprint_provider_failure_is_safe(self):
        original = HotCache.fingerprint_provider
        try:
            HotCache.fingerprint_provider = lambda: 1 / 0
            self.assertEqual(HotCache.current_fingerprint(), "nofp")
        finally:
            HotCache.fingerprint_provider = original


class LruTests(unittest.TestCase):
    def test_set_get_copies(self):
        cache = HotCache(max_lru_size=4)

        async def go():
            await cache.set("k", {"a": [1]})
            value = await cache.get("k")
            value["a"].append(2)
            value["cache_hit"] = True
            self.assertEqual(await cache.get("k"), {"a": [1]})
        run(go())

    def test_ttl_expiry(self):
        cache = HotCache(max_lru_size=4, ttl_seconds=1)

        async def go():
            await cache.set("k", {"v": 1}, ttl=0.05)
            self.assertIsNotNone(await cache.get("k"))
            time.sleep(0.08)
            self.assertIsNone(await cache.get("k"))
            self.assertEqual(cache.stats["expired"], 1)
        run(go())

    def test_lru_eviction(self):
        cache = HotCache(max_lru_size=2)

        async def go():
            for k in ("k1", "k2", "k3"):
                await cache.set(k, {"k": k})
            self.assertIsNone(await cache.get("k1"))
            self.assertEqual(await cache.get("k3"), {"k": "k3"})
        run(go())

    def test_byte_budget_bounds_memory(self):
        cache = HotCache(max_lru_size=10000, max_bytes=20000)

        async def go():
            for i in range(50):
                await cache.set(f"k{i}", {"payload": "ಕ" * 500, "i": i})
            snap = cache.snapshot()
            self.assertLessEqual(snap["lru_bytes"], 20000)
            self.assertLess(snap["lru_entries"], 50)
            self.assertIsNotNone(await cache.get("k49"))   # newest kept
            self.assertIsNone(await cache.get("k0"))        # oldest evicted
            await cache.set("huge", {"x": "y" * 50000})     # larger than the budget: not cached in-process
            self.assertIsNone(cache._lru_get("huge"))
        run(go())

    def test_delete_and_clear(self):
        cache = HotCache(max_lru_size=4)

        async def go():
            await cache.set("a", {"x": 1})
            await cache.delete("a")
            self.assertIsNone(await cache.get("a"))
            await cache.set("b", {"x": 1})
            await cache.clear()
            self.assertIsNone(await cache.get("b"))
        run(go())

    def test_concurrent_access_threads_and_tasks(self):
        cache = HotCache(max_lru_size=50)
        errors = []

        def worker(n):
            try:
                for i in range(300):
                    cache._set_lru(f"k{(n * 7 + i) % 80}", {"n": n, "i": i})
                    cache._lru_get(f"k{i % 80}")
            except Exception as error:  # pragma: no cover - reported below
                errors.append(error)

        threads = [threading.Thread(target=worker, args=(n,)) for n in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        async def tasks():
            await asyncio.gather(*(cache.set(f"t{i}", {"i": i}) for i in range(100)),
                                 *(cache.get(f"t{i}") for i in range(100)))
        run(tasks())
        self.assertEqual(errors, [])
        self.assertLessEqual(len(cache._lru), 50)

    def test_snapshot_has_hit_rate_and_no_keys(self):
        cache = HotCache(max_lru_size=4)

        async def go():
            await cache.get("missing")
            await cache.set("k", {"v": 1})
            await cache.get("k")
        run(go())
        snap = cache.snapshot()
        self.assertEqual(snap["hit_rate"], 0.5)
        self.assertNotIn("k", str(snap.get("keys", "")))


class RedisFallbackTests(unittest.TestCase):
    def make(self, redis):
        cache = HotCache(max_lru_size=4)
        cache.redis_client = redis
        cache._redis_enabled = True
        cache._redis_connected = redis.up
        return cache

    def test_redis_unavailable_falls_back_to_lru(self):
        redis = FakeRedis(up=False)
        cache = self.make(redis)
        original = settings.REDIS_RETRY_SECONDS
        settings.REDIS_RETRY_SECONDS = 3600
        try:
            cache._redis_connected = True  # was up, then fails mid-flight

            async def go():
                await cache.set("k", {"v": 1})          # Redis set fails -> LRU still stores
                self.assertEqual(await cache.get("k"), {"v": 1})
            run(go())
            self.assertFalse(cache._redis_connected)
            self.assertGreaterEqual(cache.stats["redis_errors"], 1)
        finally:
            settings.REDIS_RETRY_SECONDS = original

    def test_redis_recovery_reconnects_after_backoff(self):
        redis = FakeRedis(up=False)
        cache = self.make(redis)
        original = settings.REDIS_RETRY_SECONDS
        settings.REDIS_RETRY_SECONDS = 0.01
        try:
            async def go():
                await cache.set("k1", {"v": 1})        # down: LRU only
                redis.up = True
                time.sleep(0.02)
                await cache.set("k2", {"v": 2})        # backoff elapsed: reconnects, writes Redis
            run(go())
            self.assertTrue(cache._redis_connected)
            self.assertEqual(cache.stats["redis_reconnects"], 1)
            self.assertIn("k2", redis.store)
        finally:
            settings.REDIS_RETRY_SECONDS = original

    def test_redis_hit_backfills_lru(self):
        redis = FakeRedis(up=True)
        redis.store["k"] = '{"v": 7}'
        cache = self.make(redis)
        self.assertEqual(run(cache.get("k")), {"v": 7})
        self.assertEqual(cache.stats["hits_redis"], 1)
        self.assertIsNotNone(cache._lru_get("k"))

    def test_clear_never_flushes_the_shared_database(self):
        redis = FakeRedis(up=True)
        redis.store = {f"{KEY_PREFIX}x": "1", "other-app:key": "2"}
        cache = self.make(redis)
        run(cache.clear())
        self.assertNotIn("flushdb", redis.calls)
        self.assertEqual(redis.store, {"other-app:key": "2"})


class PipelineFingerprintTests(unittest.TestCase):
    """Model, tokenizer, fusion and STAIR changes must change every cache key."""

    def setUp(self):
        from app.pipeline.orchestrator import orchestrator
        from app.pipeline.postprocessor.fusion import CandidateFusion

        self.orchestrator = orchestrator
        self.fusion = CandidateFusion
        self.original_weights = CandidateFusion.weights

    def tearDown(self):
        self.fusion.weights = self.original_weights

    def test_provider_is_registered(self):
        self.assertEqual(HotCache.current_fingerprint(), self.orchestrator.pipeline_fingerprint())

    def test_fusion_weight_change_changes_fingerprint(self):
        before = self.orchestrator.pipeline_fingerprint()
        self.fusion.weights = replace(self.original_weights, gamma_prism=self.original_weights.gamma_prism + 0.01)
        self.assertNotEqual(before, self.orchestrator.pipeline_fingerprint())

    def test_model_or_tokenizer_change_changes_fingerprint(self):
        prism = self.orchestrator.coordinator.prism
        before = self.orchestrator.pipeline_fingerprint()
        original = prism.fingerprint
        try:
            prism.fingerprint = lambda: "prism:other-checkpoint:other-tokenizer:word_l2r/sum"
            self.assertNotEqual(before, self.orchestrator.pipeline_fingerprint())
        finally:
            prism.fingerprint = original

    def test_stair_update_changes_fingerprint(self):
        from app.pipeline.structural_intelligence.retrieval.stair_retriever import STAIRRetriever

        original = self.orchestrator.coordinator.retriever
        try:
            self.orchestrator.coordinator.retriever = STAIRRetriever(load_attested=False)
            before = self.orchestrator.pipeline_fingerprint()
            self.orchestrator.coordinator.retriever.register_verified_node("test/fp", "ಪರೀಕ್ಷೆ", ["zzfingerprint"])
            self.assertNotEqual(before, self.orchestrator.pipeline_fingerprint())
        finally:
            self.orchestrator.coordinator.retriever = original

    def test_prism_fingerprint_does_not_load_model(self):
        from app.pipeline.structural_intelligence.attention.prism_adapter import PrismAdapter, PrismConfig

        adapter = PrismAdapter(PrismConfig(enabled=True))
        self.assertEqual(adapter.fingerprint(), "prism-not-loaded")
        self.assertFalse(adapter.load_attempted)


if __name__ == "__main__":
    unittest.main()
