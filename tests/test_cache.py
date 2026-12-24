import unittest
import asyncio
from app.db.cache import HotCache

class TestHotCache(unittest.TestCase):
    def setUp(self):
        self.cache = HotCache(max_lru_size=2)

    def test_make_key(self):
        key = self.cache.make_key("  Namaskara  ", "kn-Latn")
        self.assertEqual(key, "trans:kn-latn:namaskara")

    def test_lru_set_and_get(self):
        async def run_test():
            await self.cache.set("key1", {"val": "1"})
            val = await self.cache.get("key1")
            self.assertEqual(val, {"val": "1"})
        asyncio.run(run_test())

    def test_lru_eviction(self):
        async def run_test():
            await self.cache.set("k1", {"val": 1})
            await self.cache.set("k2", {"val": 2})
            await self.cache.set("k3", {"val": 3}) # should evict k1
            self.assertIsNone(await self.cache.get("k1"))
            self.assertEqual(await self.cache.get("k2"), {"val": 2})
            self.assertEqual(await self.cache.get("k3"), {"val": 3})
        asyncio.run(run_test())

    def test_delete(self):
        async def run_test():
            await self.cache.set("del_key", {"val": "x"})
            await self.cache.delete("del_key")
            self.assertIsNone(await self.cache.get("del_key"))
        asyncio.run(run_test())

if __name__ == "__main__":
    unittest.main()
