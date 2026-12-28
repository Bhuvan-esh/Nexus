"""Two-tier response cache (in-process LRU + optional Redis).

Correctness rules (production readiness v1.0):

* **Exact input.** The key hashes the exact request text (no strip, no case
  folding, no Unicode normalization): the pipeline preserves the original
  whitespace and code points and is case-sensitive (``DNA`` vs ``dna``), so any
  folding could return another input's answer.
* **No stale results after a model/config change.** Every key contains
  ``KEY_VERSION`` and a *pipeline fingerprint* (PRISM checkpoint content hash,
  tokenizer hash, PRISM availability and scoring method, fusion weights,
  phonetic configuration, STAIR index state). Changing any of them changes
  every key, so old entries are never served; they expire by TTL.
* **TTL everywhere.** LRU entries expire after ``CACHE_TTL_SECONDS`` like Redis.
* **Copies.** Values are stored as compact JSON and returned as fresh objects; callers may mutate them.
* **Bounded memory.** The LRU is limited by entry count *and* by bytes
  (``NEXUS_CACHE_MAX_MB``): a response is ~20-35 KB, so a count limit alone
  could hold hundreds of MB.
* **Safe fallback.** Redis errors never fail a request. A broken or missing
  Redis is retried with backoff (``REDIS_RETRY_SECONDS``), so the cache recovers
  when Redis comes back. ``clear()`` deletes only this cache's keys.
"""

from __future__ import annotations

import hashlib
import sys
import json
import logging
import threading
import time
from collections import OrderedDict
from typing import Any, Callable, Dict, Optional, Tuple

from app.core.config import settings

logger = logging.getLogger("nexus.cache")

KEY_PREFIX = "trans:"


class HotCache:
    # Bump when pipeline behaviour changes. v2: token-level mixed-language
    # routing. v3: exact-text keys (whitespace/code points preserved in output)
    # and the pipeline fingerprint.
    KEY_VERSION = "v3"
    # Set by the orchestrator module: returns a short hash of the active
    # model/config state. Kept as a hook so this module has no pipeline imports.
    fingerprint_provider: Optional[Callable[[], str]] = None

    def __init__(self, max_lru_size: int = 10000, ttl_seconds: Optional[int] = None, max_bytes: Optional[int] = None):
        self.max_lru_size = max_lru_size
        self.ttl_seconds = ttl_seconds or settings.CACHE_TTL_SECONDS
        self.max_bytes = int(max_bytes if max_bytes is not None else settings.CACHE_MAX_MB * 1024 * 1024)
        self._bytes = 0
        self._lru: "OrderedDict[str, Tuple[float, str, int]]" = OrderedDict()
        self._lock = threading.Lock()
        self.redis_client = None
        self._redis_connected = False
        self._redis_enabled = False
        self._last_redis_attempt = 0.0
        self.stats = {"hits_lru": 0, "hits_redis": 0, "misses": 0, "sets": 0, "expired": 0,
                      "redis_errors": 0, "redis_reconnects": 0}

    # ------------------------------------------------------------------
    # Redis connection management
    # ------------------------------------------------------------------
    async def initialize(self):
        """Connect to Redis if configured; otherwise (or on failure) run LRU-only."""
        if settings.TESTING or not settings.REDIS_ENABLED:
            self._redis_enabled = False
            self._redis_connected = False
            logger.info("[HotCache] Redis disabled (testing or REDIS_ENABLED=0): in-memory LRU only.")
            return
        self._redis_enabled = True
        await self._connect()

    async def _connect(self) -> bool:
        self._last_redis_attempt = time.monotonic()
        try:
            import asyncio
            import redis.asyncio as aioredis

            if self.redis_client is None:
                self.redis_client = aioredis.from_url(
                    settings.REDIS_URL, decode_responses=True,
                    socket_connect_timeout=0.5, socket_timeout=0.5,
                )
            await asyncio.wait_for(self.redis_client.ping(), timeout=0.8)
            if not self._redis_connected:
                logger.info("[HotCache] Connected to Redis at %s:%s", settings.REDIS_HOST, settings.REDIS_PORT)
            self._redis_connected = True
            return True
        except Exception as error:  # Redis is optional
            self._redis_connected = False
            logger.info("[HotCache] Redis unavailable (%s); in-memory LRU only, retrying in %ss.",
                        type(error).__name__, settings.REDIS_RETRY_SECONDS)
            return False

    async def _redis_ready(self) -> bool:
        """True when Redis can be used now; retries a lost connection with backoff."""
        if not self._redis_enabled:
            return False
        if self._redis_connected:
            return True
        if time.monotonic() - self._last_redis_attempt >= settings.REDIS_RETRY_SECONDS:
            if await self._connect():
                self.stats["redis_reconnects"] += 1
        return self._redis_connected

    def _redis_failed(self, operation: str, error: Exception) -> None:
        self.stats["redis_errors"] += 1
        self._redis_connected = False
        self._last_redis_attempt = time.monotonic()
        logger.warning("[HotCache] Redis %s failed (%s); falling back to LRU.", operation, type(error).__name__)

    async def close(self):
        if self.redis_client:
            try:
                await self.redis_client.close()
            except Exception:
                pass
        self._redis_connected = False

    # ------------------------------------------------------------------
    # Keys
    # ------------------------------------------------------------------
    @classmethod
    def current_fingerprint(cls) -> str:
        provider = cls.fingerprint_provider
        if provider is None:
            return "nofp"
        try:
            return provider()
        except Exception:  # never fail a request because of the fingerprint
            return "nofp"

    @classmethod
    def make_key(cls, text: str, source_lang: Optional[str] = None, fingerprint: Optional[str] = None) -> str:
        """Key of one request: version, pipeline fingerprint, language hint and a hash of the exact text."""
        lang = (source_lang or "auto").lower()
        digest = hashlib.sha256(text.encode("utf-8", "surrogatepass")).hexdigest()
        return f"{KEY_PREFIX}{cls.KEY_VERSION}:{fingerprint or cls.current_fingerprint()}:{lang}:{digest}"

    # ------------------------------------------------------------------
    # Get / set
    # ------------------------------------------------------------------
    def _lru_get(self, key: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            item = self._lru.get(key)
            if item is None:
                return None
            expires, payload, size = item
            if expires <= time.monotonic():
                del self._lru[key]
                self._bytes -= size
                self.stats["expired"] += 1
                return None
            self._lru.move_to_end(key)
        return json.loads(payload)

    def _set_lru(self, key: str, value: Dict[str, Any], ttl: Optional[int] = None):
        payload = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
        size = sys.getsizeof(payload)
        if size > self.max_bytes:
            return  # larger than the whole budget: do not cache in-process
        with self._lock:
            old = self._lru.pop(key, None)
            if old is not None:
                self._bytes -= old[2]
            self._lru[key] = (time.monotonic() + (ttl or self.ttl_seconds), payload, size)
            self._bytes += size
            while self._lru and (len(self._lru) > self.max_lru_size or self._bytes > self.max_bytes):
                _, (_, _, evicted) = self._lru.popitem(last=False)
                self._bytes -= evicted

    async def get(self, key: str) -> Optional[Dict[str, Any]]:
        value = self._lru_get(key)
        if value is not None:
            self.stats["hits_lru"] += 1
            return value
        if await self._redis_ready():
            try:
                raw = await self.redis_client.get(key)
                if raw:
                    data = json.loads(raw)
                    self._set_lru(key, data)
                    self.stats["hits_redis"] += 1
                    return data
            except Exception as error:
                self._redis_failed("get", error)
        self.stats["misses"] += 1
        return None

    async def set(self, key: str, value: Dict[str, Any], ttl: Optional[int] = None) -> bool:
        ttl = ttl or self.ttl_seconds
        self._set_lru(key, value, ttl)
        self.stats["sets"] += 1
        if await self._redis_ready():
            try:
                await self.redis_client.set(key, json.dumps(value, ensure_ascii=False), ex=ttl)
            except Exception as error:
                self._redis_failed("set", error)
        return True

    async def delete(self, key: str) -> bool:
        with self._lock:
            old = self._lru.pop(key, None)
            if old is not None:
                self._bytes -= old[2]
        if await self._redis_ready():
            try:
                await self.redis_client.delete(key)
            except Exception as error:
                self._redis_failed("delete", error)
        return True

    async def clear(self):
        """Remove this cache's entries only (never FLUSHDB a shared Redis)."""
        with self._lock:
            self._lru.clear()
            self._bytes = 0
        if await self._redis_ready():
            try:
                async for key in self.redis_client.scan_iter(match=f"{KEY_PREFIX}*", count=500):
                    await self.redis_client.delete(key)
            except Exception as error:
                self._redis_failed("clear", error)

    def snapshot(self) -> Dict[str, Any]:
        """Counters for the metrics endpoint (no keys or values)."""
        hits = self.stats["hits_lru"] + self.stats["hits_redis"]
        lookups = hits + self.stats["misses"]
        with self._lock:
            size, used = len(self._lru), self._bytes
        return {**self.stats, "lru_entries": size, "lru_capacity": self.max_lru_size, "ttl_seconds": self.ttl_seconds,
                "lru_bytes": used, "lru_max_bytes": self.max_bytes,
                "hit_rate": round(hits / lookups, 4) if lookups else None,
                "redis_enabled": self._redis_enabled, "redis_connected": self._redis_connected,
                "key_version": self.KEY_VERSION, "fingerprint": self.current_fingerprint()}


cache = HotCache()
