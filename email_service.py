"""Email + OTP helpers backed by the Brevo (Sendinblue) transactional email API.

The Brevo API key (BREVO_API_KEY) and sender address (SENDER_MAIL) are read from
the environment and are never hardcoded. OTPs are 6-digit codes stored (hashed)
in the cache layer with a short TTL and a bounded number of verification attempts.

When no API key/sender is configured, OTPs are logged to the server console
instead of being emailed, so development and testing can proceed without sending
real mail.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import secrets
import time
import urllib.error
import urllib.request

import cache
from config import Config

logger = logging.getLogger(__name__)

BREVO_API_URL = "https://api.brevo.com/v3/smtp/email"
OTP_LENGTH = 6
OTP_MAX_ATTEMPTS = 5
# Cache TTL outlives the OTP itself by a small buffer so expiry is enforced by
# the stored expires_at (keeps the record alive long enough to expire cleanly).
_CACHE_TTL_BUFFER = 300


def email_configured() -> bool:
    """True when a Brevo API key is available to actually send email."""
    return bool(os.environ.get("BREVO_API_KEY") or getattr(Config, "BREVO_API_KEY", ""))


def _sender_mail() -> str:
    return (os.environ.get("SENDER_MAIL") or getattr(Config, "SENDER_MAIL", "") or "").strip()


def _sender_name() -> str:
    return (os.environ.get("SENDER_NAME") or getattr(Config, "SENDER_NAME", "") or "MANIT Attendance").strip()


def _otp_key(purpose: str, email: str) -> str:
    return f"otp:{purpose}:{(email or '').strip().lower()}"


def _hash_code(code: str) -> str:
    return hashlib.sha256(str(code).encode("utf-8")).hexdigest()


def generate_otp() -> str:
    """Return a new cryptographically-random 6-digit OTP."""
    return f"{secrets.randbelow(10 ** OTP_LENGTH):0{OTP_LENGTH}d}"


def issue_otp(email: str, purpose: str) -> str:
    """Generate and store a fresh OTP for (email, purpose). Returns the code."""
    expiry_minutes = int(getattr(Config, "OTP_EXPIRY_MINUTES", 10))
    code = generate_otp()
    record = {
        "code_hash": _hash_code(code),
        "attempts": 0,
        "expires_at": time.time() + expiry_minutes * 60,
    }
    cache.cache_set(_otp_key(purpose, email), record, ttl=expiry_minutes * 60 + _CACHE_TTL_BUFFER)
    return code


def verify_otp(email: str, purpose: str, code: str) -> bool:
    """Verify a submitted OTP. Bounded attempts; single-use on success."""
    if not code:
        return False
    key = _otp_key(purpose, email)
    record = cache.cache_get(key)
    if not isinstance(record, dict):
        return False
    if time.time() > float(record.get("expires_at", 0)):
        cache.cache_delete(key)
        return False
    if int(record.get("attempts", 0)) >= OTP_MAX_ATTEMPTS:
        logger.warning("OTP attempt limit reached for %s (%s)", email, purpose)
        return False
    if secrets.compare_digest(str(record.get("code_hash", "")), _hash_code(code)):
        cache.cache_delete(key)  # single-use
        return True
    record["attempts"] = int(record.get("attempts", 0)) + 1
    remaining = max(1, int(float(record.get("expires_at", time.time())) - time.time()))
    cache.cache_set(key, record, ttl=remaining + _CACHE_TTL_BUFFER)
    return False


def clear_otp(email: str, purpose: str) -> None:
    cache.cache_delete(_otp_key(purpose, email))


def _build_otp_email(email: str, code: str, purpose: str) -> dict:
    """Build the Brevo transactional-email payload (JSON body)."""
    subject = "Verify your email — MANIT Smart Attendance"
    action = {
        "student_registration": "complete your student registration",
        "professor_registration": "complete your faculty registration",
    }.get(purpose, "verify your email address")
    html = f"""
    <div style="font-family:'DM Sans',Arial,sans-serif;max-width:520px;margin:0 auto;padding:32px;border:1px solid #e2e7eb;border-radius:16px;">
      <h2 style="color:#0a3435;margin:0 0 8px;">MANIT Smart Attendance</h2>
      <p style="color:#64727e;font-size:15px;line-height:1.6;">
        Use the code below to {action}. It expires in
        {int(getattr(Config, 'OTP_EXPIRY_MINUTES', 10))} minutes.
      </p>
      <div style="font-size:38px;font-weight:800;letter-spacing:10px;color:#145b58;text-align:center;
                  padding:18px 0;margin:18px 0;background:#f2f7f6;border-radius:12px;font-family:monospace;">
        {code}
      </div>
      <p style="color:#64727e;font-size:13px;line-height:1.6;">
        If you did not request this, you can safely ignore this email.
      </p>
    </div>
    """
    return {
        "sender": {"name": _sender_name(), "email": _sender_mail()},
        "to": [{"email": email}],
        "subject": subject,
        "htmlContent": html,
    }


def send_otp_email(email: str, code: str, purpose: str) -> bool:
    """Send an OTP via Brevo. Returns True on success.

    If BREVO_API_KEY or the sender address is not configured, logs the OTP to the
    console (dev fallback) and returns False. Never raises — callers degrade
    gracefully so registration is never blocked by an email problem.
    """
    # Never send real email during automated tests, even if BREVO_API_KEY is
    # present in the environment — keeps the suite hermetic and quota-safe.
    try:
        from flask import current_app, has_app_context
        if has_app_context() and current_app.config.get("TESTING"):
            logger.info("[TEST-MODE] OTP for %s (%s): %s", email, purpose, code)
            return False
    except Exception:
        pass

    api_key = os.environ.get("BREVO_API_KEY") or Config.BREVO_API_KEY
    sender_mail = _sender_mail()
    if not api_key or not sender_mail:
        logger.warning(
            "Brevo not fully configured (api_key=%s, sender=%s) — OTP for %s (%s) is: %s",
            bool(api_key), bool(sender_mail), email, purpose, code,
        )
        return False

    payload = _build_otp_email(email, code, purpose)
    request = urllib.request.Request(
        BREVO_API_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "api-key": api_key,
            "accept": "application/json",
            "content-type": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            response.read()
            ok = 200 <= response.status < 300
            if not ok:
                logger.error("Brevo returned status %s for %s", response.status, email)
            return ok
    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            detail = exc.read().decode("utf-8", "replace")[:300]
        except Exception:
            pass
        logger.error("Brevo HTTP %s sending to %s: %s", exc.code, email, detail)
        return False
    except Exception as exc:  # network errors, timeouts, etc.
        logger.error("Brevo send failed for %s: %s", email, exc)
        return False


def issue_and_send_otp(email: str, purpose: str) -> bool:
    """Issue an OTP and attempt to email it. Returns True if the email was sent."""
    code = issue_otp(email, purpose)
    return send_otp_email(email, code, purpose)