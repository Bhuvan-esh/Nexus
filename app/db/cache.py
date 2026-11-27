import json
import logging
from collections import OrderedDict
from typing import Optional, Dict, Any
from app.core.config import settings

logger = logging.getLogger("nexus.cache")

class HotCache:
    """
    Two-Tier Caching Layer:
    - Tier 1: Fast in-memory LRU cache for ultra-low latency (<0.1ms).
    - Tier 2: Distributed Redis cache for shared cluster state (<2ms).
    Falls back gracefully to Tier 1 if Redis is unavailable.
    """

    def __init__(self, max_lru_size: int = 10000):
        self.max_lru_size = max_lru_size
        self._lru: OrderedDict[str, Dict[str, Any]] = OrderedDict()
        self.redis_client = None
        self._redis_connected = False

    async def initialize(self):
        """Attempts to connect to Redis instance."""
        if settings.TESTING:
            self._redis_connected = False
            logger.info("[HotCache] Running in test mode: bypassing Redis network connection.")
            return

        try:
            import asyncio
            import redis.asyncio as aioredis
            self.redis_client = aioredis.from_url(
                settings.REDIS_URL,
                decode_responses=True,
                socket_connect_timeout=0.5,
                socket_timeout=0.5
            )
            await asyncio.wait_for(self.redis_client.ping(), timeout=0.8)
            self._redis_connected = True
            logger.info(f"[HotCache] Connected to Redis at {settings.REDIS_HOST}:{settings.REDIS_PORT}")
        except Exception as e:
            self._redis_connected = False
            logger.info(f"[HotCache] Redis unavailable ({e}). Running in In-Memory LRU Mode.")

    async def close(self):
        if self.redis_client:
            await self.redis_client.close()
            self._redis_connected = False

    @staticmethod
    def make_key(text: str, source_lang: Optional[str] = None) -> str:
        lang_str = (source_lang or "auto").lower()
        cleaned = text.strip().lower()
        return f"trans:{lang_str}:{cleaned}"

    async def get(self, key: str) -> Optional[Dict[str, Any]]:
        # 1. Check local in-memory LRU cache
        if key in self._lru:
            self._lru.move_to_end(key)
            return self._lru[key]

        # 2. Check Redis if available
        if self._redis_connected and self.redis_client:
            try:
                raw = await self.redis_client.get(key)
                if raw:
                    data = json.loads(raw)
                    # Backfill into local LRU
                    self._set_lru(key, data)
                    return data
            except Exception as e:
                logger.debug(f"[HotCache] Redis get error: {e}")

        return None

    async def set(self, key: str, value: Dict[str, Any], ttl: Optional[int] = None) -> bool:
        ttl = ttl or settings.REDIS_CACHE_TTL

        # Update local in-memory LRU
        self._set_lru(key, value)

        # Update Redis if connected
        if self._redis_connected and self.redis_client:
            try:
                await self.redis_client.set(key, json.dumps(value), ex=ttl)
                return True
            except Exception as e:
                logger.debug(f"[HotCache] Redis set error: {e}")

        return True

    def _set_lru(self, key: str, value: Dict[str, Any]):
        if key in self._lru:
            self._lru.move_to_end(key)
        self._lru[key] = value
        if len(self._lru) > self.max_lru_size:
            self._lru.popitem(last=False)

    async def delete(self, key: str) -> bool:
        if key in self._lru:
            del self._lru[key]
        if self._redis_connected and self.redis_client:
            try:
                await self.redis_client.delete(key)
            except Exception:
                pass
        return True

    async def clear(self):
        self._lru.clear()
        if self._redis_connected and self.redis_client:
            try:
                await self.redis_client.flushdb()
            except Exception:
                pass

cache = HotCache()
