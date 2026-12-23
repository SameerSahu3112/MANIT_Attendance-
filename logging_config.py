"""Centralized application logging.

Configures a single, structured stdout log stream suitable for container
log aggregation (Render, Docker, Cloud Run). Every HTTP request is assigned a
correlation ID — honouring an inbound ``X-Request-ID`` header when present and
safe, otherwise generating one — which is attached to every log record emitted
while that request is being handled. This makes it possible to trace a single
user action across workers and services.

The module is intentionally dependency-free and safe to import more than once
(e.g. under ``gunicorn --preload`` or autoreload): re-running :func:`setup_logging`
replaces the previous root handlers instead of stacking duplicates.
"""
from __future__ import annotations

import contextvars
import logging
import os
import re
import sys
import time
import uuid

# Correlation ID for the request currently being handled ("- " outside requests).
_request_id: contextvars.ContextVar[str] = contextvars.ContextVar("request_id", default="-")

# Inbound request IDs are only honoured when they look like an opaque token.
_REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")

_LOG_FORMAT = "%(asctime)s %(levelname)-8s [%(name)s] [rid=%(request_id)s] %(message)s"
_DATE_FORMAT = "%Y-%m-%dT%H:%M:%S"

# Third-party loggers that are noisy at INFO and add no value to operators.
_QUIET_LOGGERS = ("werkzeug", "urllib3", "psycopg2", "asyncio", "qrcode")


class _RequestIdFilter(logging.Filter):
    """Stamp every record with the active request correlation ID."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = _request_id.get()
        return True


class _UtcFormatter(logging.Formatter):
    """Formatter that renders timestamps in UTC regardless of host timezone."""

    def __init__(self, fmt: str = _LOG_FORMAT, datefmt: str = _DATE_FORMAT) -> None:
        super().__init__(fmt, datefmt)
        self.converter = time.gmtime


def new_request_id() -> str:
    """Return a fresh, URL-safe correlation ID."""
    return uuid.uuid4().hex


def get_request_id() -> str:
    """Return the correlation ID for the current request context."""
    return _request_id.get()


def set_request_id(request_id: str):
    """Bind the correlation ID for the current request context."""
    return _request_id.set(request_id or "-")


def sanitize_inbound_request_id(value: str | None) -> str | None:
    """Return the inbound request ID if it is a safe opaque token, else None."""
    if not value:
        return None
    value = value.strip()
    return value if _REQUEST_ID_RE.match(value) else None


def setup_logging(level: str | int | None = None) -> logging.Logger:
    """Configure root logging and return the root logger.

    Args:
        level: Optional explicit level; otherwise ``LOG_LEVEL`` env (default INFO).
    """
    if level is None:
        level = os.environ.get("LOG_LEVEL", "INFO")
    if isinstance(level, str):
        level = getattr(logging, level.strip().upper(), logging.INFO)

    handler = logging.StreamHandler(stream=sys.stdout)
    handler.setFormatter(_UtcFormatter())
    handler.addFilter(_RequestIdFilter())

    root = logging.getLogger()
    for existing in list(root.handlers):
        root.removeHandler(existing)
        try:
            existing.close()
        except Exception:
            pass
    root.addHandler(handler)
    root.setLevel(level)

    for name in _QUIET_LOGGERS:
        logging.getLogger(name).setLevel(max(level, logging.WARNING))

    return root