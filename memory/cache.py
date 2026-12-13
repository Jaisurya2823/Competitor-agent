"""
memory/cache.py — Redis cache with in-memory fallback when Redis unavailable.
Fully safe to use with no Redis running.
"""
from __future__ import annotations
import json
import time
from functools import lru_cache
from typing import Any
import structlog

log = structlog.get_logger(__name__)


class Cache:
    def __init__(self):
        self._memory: dict = {}
        self._client = None
        from core.config import settings
        if not settings.redis_url.startswith(("memory://", "")):
            try:
                import redis
                self._client = redis.from_url(
                    settings.redis_url,
                    decode_responses=True,
                    socket_connect_timeout=3,
                    socket_timeout=3,
                )
                self._client.ping()
                log.info("cache.redis_connected")
            except Exception as exc:
                log.warning("cache.redis_unavailable_using_memory", error=str(exc))
                self._client = None

    # ── Core get/set ──
    def get(self, key: str) -> Any | None:
        if self._client is None:
            entry = self._memory.get(key)
            if entry is None:
                return None
            value, expires_at = entry
            if expires_at is not None and expires_at <= time.time():
                self._memory.pop(key, None)
                return None
            return value
        try:
            val = self._client.get(key)
            if val is None:
                return None
            return json.loads(val)
        except Exception:
            return None

    def set(self, key: str, value: Any, ttl_seconds: int = 3600) -> None:
        if self._client is None:
            self._memory[key] = (value, time.time() + ttl_seconds)
            return
        try:
            self._client.setex(key, ttl_seconds, json.dumps(value, default=str))
        except Exception as exc:
            log.warning("cache.set_failed", key=key, error=str(exc))
            self._memory[key] = (value, time.time() + ttl_seconds)

    def delete(self, key: str) -> None:
        self._memory.pop(key, None)
        if self._client:
            try:
                self._client.delete(key)
            except Exception:
                pass

    def publish(self, channel: str, message: Any) -> None:
        if self._client:
            try:
                self._client.publish(channel, json.dumps(message, default=str))
            except Exception as exc:
                log.warning("cache.publish_failed", error=str(exc))

    def rate_limit(self, key: str, limit: int, window_seconds: int = 60) -> bool:
        """Rate limiter — always allows if Redis unavailable."""
        if self._client is None:
            # In-memory rate limit
            entry = self._memory.get(f"rl:{key}")
            now = time.time()
            if entry is None or entry[1] <= now:
                self._memory[f"rl:{key}"] = (1, now + window_seconds)
                return True
            count, exp = entry
            if count >= limit:
                return False
            self._memory[f"rl:{key}"] = (count + 1, exp)
            return True
        try:
            pipe = self._client.pipeline()
            pipe.incr(key)
            pipe.expire(key, window_seconds)
            results = pipe.execute()
            return results[0] <= limit
        except Exception:
            return True  # Allow on Redis error

    def set_job_status(self, job_id: str, status: dict) -> None:
        self.set(f"job:{job_id}:status", status, ttl_seconds=86400)

    def get_job_status(self, job_id: str) -> dict | None:
        return self.get(f"job:{job_id}:status")


@lru_cache(maxsize=1)
def get_cache() -> Cache:
    return Cache()
