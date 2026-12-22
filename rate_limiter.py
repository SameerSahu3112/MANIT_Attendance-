"""Rate limiter factory: uses Flask-Limiter when installed, else Redis/memory fixed-window fallback."""
import functools
import logging
import math
import threading
import time

from flask import jsonify, request

logger = logging.getLogger(__name__)

_PERIOD_SECONDS = {
    "second": 1,
    "sec": 1,
    "s": 1,
    "minute": 60,
    "min": 60,
    "m": 60,
    "hour": 3600,
    "hr": 3600,
    "h": 3600,
    "day": 86400,
    "d": 86400,
}


def _parse_limit(limit_string):
    parts = str(limit_string).strip().lower().split("/", 1)
    if len(parts) != 2:
        raise ValueError(f"Invalid rate limit string: {limit_string}")
    count = int(parts[0].strip())
    unit = parts[1].strip().rstrip("s") if len(parts[1].strip()) > 1 else parts[1].strip()
    if unit not in _PERIOD_SECONDS:
        raise ValueError(f"Unsupported rate limit period: {parts[1]}")
    return count, _PERIOD_SECONDS[unit]


class _FallbackLimiter:
    """Thread-safe fixed-window rate limiter with optional Redis backing."""

    def __init__(self, key_func, app=None, default_limits=None, storage_uri="memory://",
                 headers_enabled=True, swallow_errors=True):
        self._key_func = key_func
        self._app = app
        self._headers_enabled = headers_enabled
        self._swallow_errors = swallow_errors
        self._storage_uri = storage_uri or "memory://"
        self._redis = None
        self._buckets = {}
        self._lock = threading.Lock()
        if self._storage_uri.startswith(("redis://", "rediss://")):
            try:
                import redis
                client = redis.from_url(self._storage_uri, decode_responses=True, socket_connect_timeout=2, socket_timeout=2)
                client.ping()
                self._redis = client
            except Exception as exc:
                logger.warning("Fallback rate limiter Redis unavailable, using memory: %s", exc)
        if app is not None:
            self.init_app(app)

    def init_app(self, app):
        self._app = app

    def _hit(self, bucket_key, limit, window):
        now = time.time()
        window_id = int(now // window)
        reset_at = (window_id + 1) * window
        redis_key = f"rl:{bucket_key}:{window_id}"

        if self._redis is not None:
            try:
                pipe = self._redis.pipeline()
                pipe.incr(redis_key, 1)
                pipe.expire(redis_key, window + 1)
                count, _ = pipe.execute()
                return int(count) <= limit, max(0, limit - int(count)), int(math.ceil(reset_at))
            except Exception as exc:
                if not self._swallow_errors:
                    raise
                logger.warning("Rate limiter Redis error, falling back to memory: %s", exc)

        with self._lock:
            if len(self._buckets) > 10000:
                cutoff = now - 3600
                for k in [k for k, v in self._buckets.items() if v[1] < cutoff]:
                    del self._buckets[k]
            count, exp = self._buckets.get(redis_key, (0, reset_at))
            if exp <= now:
                count = 0
                exp = reset_at
            count += 1
            self._buckets[redis_key] = (count, exp)
            return count <= limit, max(0, limit - count), int(math.ceil(exp))

    def limit(self, limit_string, key_func=None, exempt_when=None):
        max_hits, window_seconds = _parse_limit(limit_string)

        def decorator(fn):
            @functools.wraps(fn)
            def wrapper(*args, **kwargs):
                if self._app is not None and not self._app.config.get("RATELIMIT_ENABLED", True):
                    return fn(*args, **kwargs)
                if self._app is not None and self._app.config.get("TESTING", False):
                    return fn(*args, **kwargs)
                if exempt_when and exempt_when():
                    return fn(*args, **kwargs)
                try:
                    ident = (key_func or self._key_func)()
                except Exception:
                    ident = request.remote_addr or "unknown"
                bucket = f"{fn.__name__}:{ident}:{max_hits}:{window_seconds}"
                allowed, remaining, reset_at = self._hit(bucket, max_hits, window_seconds)
                if not allowed:
                    retry_after = max(1, reset_at - int(time.time()))
                    resp = jsonify({
                        "success": False,
                        "message": "Too many requests. Please slow down and try again.",
                        "retry_after": retry_after,
                    })
                    resp.status_code = 429
                    resp.headers["Retry-After"] = str(retry_after)
                    if self._headers_enabled:
                        resp.headers["X-RateLimit-Limit"] = str(max_hits)
                        resp.headers["X-RateLimit-Remaining"] = "0"
                        resp.headers["X-RateLimit-Reset"] = str(reset_at)
                    return resp
                result = fn(*args, **kwargs)
                if self._headers_enabled and self._app is not None:
                    resp = self._app.make_response(result)
                    resp.headers["X-RateLimit-Limit"] = str(max_hits)
                    resp.headers["X-RateLimit-Remaining"] = str(remaining)
                    resp.headers["X-RateLimit-Reset"] = str(reset_at)
                    return resp
                return result
            return wrapper
        return decorator


def create_limiter(key_func, app, default_limits=None, storage_uri="memory://",
                   headers_enabled=True, swallow_errors=True):
    try:
        from flask_limiter import Limiter
        return Limiter(
            key_func=key_func,
            app=app,
            default_limits=default_limits or [],
            storage_uri=storage_uri,
            headers_enabled=headers_enabled,
            swallow_errors=swallow_errors,
            enabled=app.config.get("RATELIMIT_ENABLED", True),
        )
    except ImportError:
        logger.warning("flask-limiter not installed; using built-in Redis/memory rate limiter.")
        return _FallbackLimiter(
            key_func=key_func,
            app=app,
            default_limits=default_limits or [],
            storage_uri=storage_uri,
            headers_enabled=headers_enabled,
            swallow_errors=swallow_errors,
        )
