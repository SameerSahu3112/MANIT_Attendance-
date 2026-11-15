"""Simple cache layer: Redis if available, else in-memory fallback."""
import os
import json
import time

_redis = None
_memory = {}


def _get_redis():
    global _redis
    if _redis is not None:
        return _redis
    url = os.environ.get("REDIS_URL")
    if not url:
        _redis = False
        return None
    try:
        import redis
        _redis = redis.from_url(url, decode_responses=True)
        _redis.ping()
        return _redis
    except Exception:
        _redis = False
        return None


def cache_get(key):
    r = _get_redis()
    if r:
        try:
            v = r.get(key)
            return json.loads(v) if v is not None else None
        except Exception:
            return None
    entry = _memory.get(key)
    if entry and entry[1] > time.time():
        return entry[0]
    if entry:
        del _memory[key]
    return None


def cache_set(key, value, ttl=300):
    r = _get_redis()
    if r:
        try:
            r.setex(key, ttl, json.dumps(value))
            return True
        except Exception:
            return False
    _memory[key] = (value, time.time() + ttl)
    return True


def cache_delete(key):
    r = _get_redis()
    if r:
        try:
            r.delete(key)
        except Exception:
            pass
    _memory.pop(key, None)