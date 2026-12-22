"""Production cache layer: Redis primary with thread-safe bounded in-memory fallback."""
import json
import logging
import os
import threading
import time
from collections import OrderedDict

logger = logging.getLogger(__name__)

_MAX_MEMORY_ENTRIES = 1000
_REDIS_RETRY_INTERVAL = 30.0

_redis = None
_redis_last_attempt = 0.0
_redis_lock = threading.Lock()
_memory = OrderedDict()
_memory_lock = threading.Lock()


def _get_redis():
    global _redis, _redis_last_attempt
    url = os.environ.get("REDIS_URL")
    if not url:
        return None
    if _redis is not None and _redis is not False:
        return _redis
    now = time.monotonic()
    if _redis is False and (now - _redis_last_attempt) < _REDIS_RETRY_INTERVAL:
        return None
    with _redis_lock:
        if _redis is not None and _redis is not False:
            return _redis
        if _redis is False and (time.monotonic() - _redis_last_attempt) < _REDIS_RETRY_INTERVAL:
            return None
        _redis_last_attempt = time.monotonic()
        try:
            import redis
            client = redis.from_url(
                url,
                decode_responses=True,
                socket_connect_timeout=2,
                socket_timeout=2,
                health_check_interval=30,
            )
            client.ping()
            _redis = client
            return _redis
        except Exception as exc:
            logger.warning("Redis cache unavailable (falling back to memory): %s", exc)
            _redis = False
            return None


def _mark_redis_down():
    global _redis, _redis_last_attempt
    with _redis_lock:
        _redis = False
        _redis_last_attempt = time.monotonic()


def cache_get(key):
    r = _get_redis()
    if r is not None:
        try:
            v = r.get(key)
            return json.loads(v) if v is not None else None
        except Exception as exc:
            logger.warning("Redis GET failed for %s: %s", key, exc)
            _mark_redis_down()
    with _memory_lock:
        entry = _memory.get(key)
        if not entry:
            return None
        if entry[1] > time.time():
            _memory.move_to_end(key)
            return entry[0]
        del _memory[key]
        return None


def cache_set(key, value, ttl=300):
    ttl = max(1, int(ttl))
    serialized = None
    r = _get_redis()
    if r is not None:
        try:
            serialized = json.dumps(value, default=str)
            r.setex(key, ttl, serialized)
            return True
        except Exception as exc:
            logger.warning("Redis SETEX failed for %s: %s", key, exc)
            _mark_redis_down()
    # Keep a safe copy for in-memory storage as well.
    try:
        stored = json.loads(serialized if serialized is not None else json.dumps(value, default=str))
    except Exception:
        stored = value
    with _memory_lock:
        _memory[key] = (stored, time.time() + ttl)
        _memory.move_to_end(key)
        while len(_memory) > _MAX_MEMORY_ENTRIES:
            _memory.popitem(last=False)
    return True


def cache_delete(key):
    r = _get_redis()
    if r is not None:
        try:
            r.delete(key)
        except Exception as exc:
            logger.warning("Redis DELETE failed for %s: %s", key, exc)
            _mark_redis_down()
    with _memory_lock:
        _memory.pop(key, None)


def cache_delete_prefix(prefix):
    """Invalidate all keys starting with prefix using SCAN (never KEYS *)."""
    r = _get_redis()
    if r is not None:
        try:
            batch = []
            for key in r.scan_iter(match=f"{prefix}*", count=200):
                batch.append(key)
                if len(batch) >= 200:
                    r.delete(*batch)
                    batch.clear()
            if batch:
                r.delete(*batch)
        except Exception as exc:
            logger.warning("Redis prefix delete failed for %s: %s", prefix, exc)
            _mark_redis_down()
    with _memory_lock:
        for k in [k for k in _memory if k.startswith(prefix)]:
            del _memory[k]


def cache_ping():
    """Check cache backend status for readiness endpoint."""
    url = os.environ.get("REDIS_URL")
    if not url:
        return True, "memory"
    r = _get_redis()
    if r is None:
        return False, "redis_unavailable"
    try:
        r.ping()
        return True, "redis"
    except Exception:
        _mark_redis_down()
        return False, "redis_error"
