import threading
import time
import logging
import os

logger = logging.getLogger(__name__)


class InProcessCache:
    """Thread-safe in-process cache. Swappable with Redis."""
    def __init__(self):
        self._store = {}
        self._lock = threading.Lock()

    def get(self, key: str):
        with self._lock:
            entry = self._store.get(key)
            if entry is None:
                return None
            value, expires_at = entry
            if expires_at and time.time() > expires_at:
                del self._store[key]
                return None
            return value

    def set(self, key: str, value, ttl_seconds: int = None):
        with self._lock:
            expires_at = time.time() + ttl_seconds if ttl_seconds else None
            self._store[key] = (value, expires_at)

    def is_stale(self, key: str) -> bool:
        return self.get(key) is None

    def delete(self, key: str):
        with self._lock:
            self._store.pop(key, None)

    def keys_matching(self, prefix: str) -> list:
        with self._lock:
            return [k for k in self._store if k.startswith(prefix)]

    def get_or_set(self, key: str, fetch_fn, ttl_seconds: int = 300):
        """Get from cache or call fetch_fn() and cache the result."""
        val = self.get(key)
        if val is not None:
            return val
        val = fetch_fn()
        if val is not None:
            self.set(key, val, ttl_seconds)
        return val

    def invalidate_pattern(self, prefix: str):
        """Remove all cache keys starting with prefix."""
        with self._lock:
            keys_to_del = [k for k in self._store if k.startswith(prefix)]
            for k in keys_to_del:
                del self._store[k]
        return len(keys_to_del)


def _build_cache():
    redis_url = os.getenv('REDIS_URL')
    if redis_url:
        try:
            import redis
            r = redis.Redis.from_url(redis_url, decode_responses=True)
            r.ping()
            logger.info("Cache: Redis connected at %s", redis_url)

            import json

            class RedisCache:
                def get(self, key):
                    val = r.get(key)
                    return json.loads(val) if val is not None else None

                def set(self, key, value, ttl_seconds=None):
                    if ttl_seconds:
                        r.setex(key, ttl_seconds, json.dumps(value))
                    else:
                        r.set(key, json.dumps(value))

                def is_stale(self, key):
                    return r.exists(key) == 0

                def delete(self, key):
                    r.delete(key)

                def keys_matching(self, prefix):
                    return [k.decode() if isinstance(k, bytes) else k
                            for k in r.scan_iter(f"{prefix}*")]

            return RedisCache()
        except Exception as e:
            logger.warning("Redis unavailable (%s), falling back to in-process cache", e)
    return InProcessCache()


cache = _build_cache()
