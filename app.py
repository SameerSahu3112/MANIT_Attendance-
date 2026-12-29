import io
import base64
import json
import uuid
import csv
import re
import secrets
import os
import time
import ipaddress
import hashlib
import hmac
from datetime import datetime, timedelta
from urllib.parse import urlsplit

from flask import Flask, render_template, request, jsonify, redirect, url_for, session, Response, send_from_directory, current_app, g
import qrcode
from psycopg2 import IntegrityError as PostgresIntegrityError
from werkzeug.exceptions import HTTPException
from werkzeug.security import check_password_hash, generate_password_hash

from config import Config
from db import get_connection, init_db, parse_datetime, utc_now, ping_db, _NullConnection
from rate_limiter import create_limiter
import logging_config
import email_service
import wifi_manager
import cache
import student_store
import professor_store
import subjects_store

app = Flask(__name__)
app.config.from_object(Config)

# Configure structured, request-correlated logging before anything logs.
logging_config.setup_logging(app.config.get("LOG_LEVEL"))
logger = app.logger


def audit_log(event, **fields):
    """Emit a structured, security-relevant audit record (never logs secrets)."""
    details = " ".join(
        f"{key}={value}" for key, value in fields.items() if value is not None and value != ""
    )
    logger.info("AUDIT %s%s", event, f" {details}" if details else "")


@app.route("/debug", methods=["GET"])
def debug():
    denied = _debug_access_denied()
    if denied:
        return denied
    return {"status": "ok"}

# Initialize the PostgreSQL schema and indexes during import for Gunicorn workers.
init_db()


def normalize_scholar_number(value):
    """Normalize scholar number: strip and uppercase."""
    if value is None:
        return ""
    return str(value).strip().upper()

def password_matches(stored_password, supplied_password):
    """Support hashed passwords and legacy plain demo passwords."""
    if not stored_password or not supplied_password:
        return False
    try:
        if stored_password.startswith(("pbkdf2:", "scrypt:")):
            return check_password_hash(stored_password, supplied_password)
    except (TypeError, ValueError):
        pass
    return secrets.compare_digest(str(stored_password), str(supplied_password))


def _is_trusted_proxy(address):
    if not address or not current_app.config.get("TRUST_PROXY_HEADERS"):
        return False
    try:
        proxy_ip = ipaddress.ip_address(address)
    except ValueError:
        return False
    for network_text in current_app.config.get("TRUSTED_PROXY_IPS", ()):
        try:
            if proxy_ip in ipaddress.ip_network(network_text, strict=False):
                return True
        except ValueError:
            current_app.logger.error("Invalid TRUSTED_PROXY_IPS entry: %s", network_text)
    return False


def get_real_client_ip():
    """Resolve the client only through explicitly trusted proxy hops."""
    remote_addr = request.remote_addr
    if not _is_trusted_proxy(remote_addr):
        return remote_addr

    if current_app.config.get("TRUST_CLOUDFLARE"):
        cloudflare_ip = request.headers.get("CF-Connecting-IP", "").strip()
        try:
            return str(ipaddress.ip_address(cloudflare_ip))
        except ValueError:
            pass

    forwarded = []
    for value in request.headers.get("X-Forwarded-For", "").split(","):
        try:
            forwarded.append(str(ipaddress.ip_address(value.strip())))
        except ValueError:
            continue

    trusted_count = current_app.config.get("TRUSTED_PROXY_COUNT", 1)
    if len(forwarded) >= trusted_count:
        return forwarded[-trusted_count]
    return remote_addr


def get_login_rate_limit_key():
    data = request.get_json(silent=True) or request.form
    identifier = (
        data.get("identifier") or data.get("email") or data.get("roll_number")
        or data.get("scholar_number") or "unknown"
    )
    return f"{get_real_client_ip()}:{str(identifier).strip().lower()[:128]}"


def get_user_rate_limit_key():
    return f"{get_real_client_ip()}:{session.get('user_id', 'anonymous')}"


limiter = create_limiter(
    key_func=get_real_client_ip,
    app=app,
    default_limits=[],
    storage_uri=Config.RATELIMIT_STORAGE_URI,
    headers_enabled=True,
    swallow_errors=Config.RATELIMIT_FAIL_OPEN,
)


# -------------------------------------------------------------
# Request Lifecycle: correlation ID + access timing
# -------------------------------------------------------------
@app.before_request
def assign_request_correlation_id():
    """Attach a correlation ID to every request for log tracing.

    Runs before all other handlers so every log line — including rejections —
    carries the same request ID, and echoes it back on the response.
    """
    inbound = logging_config.sanitize_inbound_request_id(request.headers.get("X-Request-ID"))
    request_id = inbound or logging_config.new_request_id()
    logging_config.set_request_id(request_id)
    g.request_id = request_id
    g.request_started = time.monotonic()
    return None


def _debug_access_denied():
    """Gate internal diagnostics: 404 when disabled, 403 for non-professors.

    Debug endpoints are off by default (ENABLE_DEBUG_ENDPOINTS) and, even when
    explicitly enabled, are restricted to authenticated professors so they can
    never be exposed to anonymous scanners in any environment.
    """
    if not current_app.config.get("ENABLE_DEBUG_ENDPOINTS"):
        return jsonify({"success": False, "message": "Not found"}), 404
    if session.get("role") != "professor" or not session.get("user_id"):
        current_app.logger.warning(
            "Unauthenticated debug probe from %s", get_real_client_ip()
        )
        return jsonify({"success": False, "message": "Forbidden"}), 403
    return None


def _health_details_authorized():
    """True when the caller may read full /health/ready diagnostics.

    Anonymous probes (including the hosting load balancer) receive only the
    up/down status. Detailed database/cache internals are revealed solely to
    authenticated professors or holders of the configured health token.
    """
    if session.get("role") == "professor" and session.get("user_id"):
        return True
    expected = current_app.config.get("HEALTH_CHECK_TOKEN", "")
    supplied = request.headers.get("X-Health-Token", "")
    return bool(expected) and bool(supplied) and secrets.compare_digest(supplied, expected)


def sign_qr_payload(session_id, session_code, token, section, prof_id):
    """Create a deterministic HMAC-SHA256 signature for QR payload anti-tampering."""
    message = f"{session_id}|{session_code}|{token}|{section}|{prof_id}".encode("utf-8")
    secret = str(current_app.config["SECRET_KEY"]).encode("utf-8")
    return hmac.new(secret, message, hashlib.sha256).hexdigest()[:32]


def invalidate_subjects_cache(prof_id):
    cache.cache_delete(f"subjects:{prof_id}")
    cache.cache_delete_prefix(f"prof_dash:{prof_id}:")


def invalidate_history_cache(prof_id=None):
    if prof_id is not None:
        cache.cache_delete(f"history:{prof_id}")
    else:
        cache.cache_delete_prefix("history:")


def invalidate_students_cache():
    cache.cache_delete_prefix("students_list:")
    cache.cache_delete_prefix("prof_dash:")


# -------------------------------------------------------------
# Registration Validation (seed roster is a whitelist, never a live roster)
# -------------------------------------------------------------
def load_authorized_roster():
    """Load the official seed roster (data/students.json) used ONLY to validate
    new registrations. Returns a mapping of scholar_number -> {roll_number, section}.

    The seeded roster is never shown on the site; it exists purely so registration
    can reject fabricated or malformed entries (e.g. roll number "115")."""
    roster = {}
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "students.json")
    try:
        with open(path) as handle:
            students = json.load(handle)
        for student in students:
            scholar = normalize_scholar_number(student.get("scholar_number"))
            if scholar:
                roster[scholar] = {
                    "roll_number": normalize_roll_number(student.get("roll_number")),
                    "section": (student.get("section") or "").strip().upper(),
                }
    except Exception as exc:
        current_app.logger.error("Could not load authorized roster for validation: %s", exc)
    return roster


def validate_student_registration(roll_number, scholar_number, section):
    """Validate a registration against the official seed roster and the strict
    MANIT roll-number format. Returns ``(ok: bool, message: str)``."""
    roll_number = (roll_number or "").strip().upper()
    section = (section or "").strip().upper()

    # 1. Strict MANIT roll-number format: two digits + section letter + digits (26J001).
    if not re.fullmatch(r"\d{2}[A-Z]\d+", roll_number):
        return False, (
            "Invalid roll number format. Use the MANIT format such as 26J001 "
            "(two digits, a section letter, then the roll digits)."
        )

    # 2. The section letter embedded in the roll number must match the chosen section.
    if roll_number[2] != section:
        return False, f"Roll number section ({roll_number[2]}) does not match selected section ({section})."

    # 3. The scholar number must exist in the official (seed) records.
    record = load_authorized_roster().get(normalize_scholar_number(scholar_number))
    if record is None:
        return False, "This scholar number is not in the official student records. Please contact your administrator."

    # 4. Roll number and section must match the official record for that scholar number.
    if record["roll_number"] != roll_number:
        return False, "Roll number does not match the official records for this scholar number."
    if record["section"] != section:
        return False, "Section does not match the official records for this scholar number."

    return True, ""


def validate_email_domain(email, role):
    """Restrict registration to official MANIT email domains.

    Students must register with an ``@stu.manit.ac.in`` address and professors
    with an ``@manit.ac.in`` address. Returns ``(ok: bool, message: str)``.
    """
    email = (email or "").strip().lower()
    domain = current_app.config.get(
        "STUDENT_EMAIL_DOMAIN" if role == "student" else "PROFESSOR_EMAIL_DOMAIN", ""
    )
    if not domain:
        # Domain enforcement disabled via config — allow any well-formed email.
        return True, ""
    if not re.fullmatch(r"[^@\s]+@" + re.escape(domain), email):
        if role == "student":
            return False, (
                f"Only MANIT student emails (@{domain}) are allowed to register. "
                "Use the email address issued to you by the college."
            )
        return False, (
            f"Only official faculty emails (@{domain}) are allowed to register. "
            "Use your MANIT email address."
        )
    return True, ""


# -------------------------------------------------------------
# Wi-Fi Gatekeeper Middleware
# -------------------------------------------------------------
@app.before_request
def restrict_to_classroom_network():
    """Prevent access from outside the configured classroom Wi-Fi."""
    # Health checks must remain available to the hosting load balancer.
    if request.path in ("/health", "/healthz", "/health/ready"):
        return None
    if (
        request.path.startswith(("/static/", "/assets/"))
        or request.path in ("/favicon.ico", "/debug-wifi", "/wifi-blocked")
    ):
        return None

    client_ip = get_real_client_ip()
    allowed, reason = wifi_manager.is_client_allowed(client_ip)
    if allowed:
        return None

    current_app.logger.info("Classroom network denied request from %s", client_ip)
    info = wifi_manager.get_network_summary()

    if request.path.startswith("/api/"):
        return jsonify({
            "success": False,
            "message": f"Classroom Wi-Fi required. Connect to '{info['wifi_ssid']}'",
        }), 403

    return render_template(
        "wifi_blocked.html",
        info={"wifi_ssid": info["wifi_ssid"]},
        allowed=False,
    ), 403


@app.before_request
def validate_request_origin():
    """Reject cross-site state-changing API requests when an Origin is supplied."""
    if request.method not in ("POST", "PUT", "PATCH", "DELETE") or not request.path.startswith("/api/"):
        return None
    origin = request.headers.get("Origin")
    if not origin:
        return None
    allowed_origins = set(current_app.config["CORS_ORIGINS"])
    origin_host = urlsplit(origin).netloc.lower()
    if origin in allowed_origins or (origin_host and origin_host == request.host.lower()):
        return None
    return jsonify({"success": False, "message": "Request origin is not allowed."}), 403


@app.before_request
def enforce_single_browser_session():
    """Reject API requests from an older browser after a lock is taken over."""
    if not request.path.startswith("/api/") or not session.get("user_id"):
        return None
    if request.path in (
        "/api/auth/student/login", "/api/auth/professor/login",
        "/api/auth/student/register", "/api/auth/professor/register",
        "/api/auth/logout",
    ):
        return None
    session_browser_id = session.get("browser_id")
    if not session_browser_id:
        if current_app.config["IS_PRODUCTION"]:
            session.clear()
            return jsonify({"success": False, "code": "BROWSER_ID_REQUIRED", "message": "Please sign in again."}), 401
        return None

    db = get_connection()
    if isinstance(db, _NullConnection):
        return None
    cursor = None
    try:
        cursor = db.cursor()
        cursor.execute("SELECT browser_id FROM browser_login_locks WHERE user_id = %s", (session["user_id"],))
        row = cursor.fetchone()
    finally:
        if cursor is not None:
            cursor.close()
        db.close()
    if row and row[0] != session_browser_id:
        session.clear()
        return jsonify({"success": False, "code": "BROWSER_SESSION_REPLACED", "message": "This browser session is no longer active. Please sign in again."}), 409
    return None


# -------------------------------------------------------------
# Helper Functions
# -------------------------------------------------------------
def require_professor():
    """Decorator-like check to ensure user is a professor with valid professor ID."""
    if session.get("role") != "professor" or not session.get("user_id"):
        return False, "Professor login required"
    if not session.get("professor_id_code"):
        return False, "Invalid professor account - missing professor ID"
    return True, None

def require_student():
    """Decorator-like check to ensure user is a student."""
    if session.get("role") != "student" or not session.get("user_id"):
        return False, "Student login required"
    return True, None

def get_professor_initials(name):
    """
    Extracts initials from professor's name (e.g. 'Dr. Bholanath Roy' -> 'BR').
    """
    clean_name = name.replace("Dr.", "").replace("Prof.", "").replace("Mr.", "").replace("Mrs.", "").strip()
    parts = [p for p in clean_name.split() if p]
    if len(parts) >= 2:
        return (parts[0][0] + parts[-1][0]).upper()
    elif len(parts) == 1:
        return parts[0][:2].upper()
    return "XY"

def generate_professor_id(db=None):
    """Generates a unique system professor ID in format PROF-MANIT-XXXX."""
    should_close = False
    if db is None:
        db = get_connection()
        should_close = True
    cursor = db.cursor()
    # Use MAX to ensure we don't collide with existing IDs even after deletions
    cursor.execute("SELECT MAX(CAST(SUBSTRING(professor_id_code FROM 11) AS INTEGER)) FROM users WHERE role = 'professor'")
    row = cursor.fetchone()
    max_id = row[0] if row and row[0] else 1000
    count = max_id + 1
    cursor.close()
    if should_close:
        db.close()
    return f"PROF-MANIT-{count}"

def generate_session_code(professor_name, subject_id, db=None):
    """Generate a unique, non-predictable manual session code."""
    initials = get_professor_initials(professor_name)
    year_str = str(Config.ACADEMIC_YEAR)
    should_close = db is None
    if db is None:
        db = get_connection()
    cursor = db.cursor()
    try:
        for _ in range(10):
            session_code = f"{initials}{year_str}{secrets.token_hex(3).upper()}"
            cursor.execute("SELECT 1 FROM sessions WHERE session_code = %s", (session_code,))
            if not cursor.fetchone():
                return session_code
        raise RuntimeError("Could not allocate a unique attendance session code")
    finally:
        cursor.close()
        if should_close:
            db.close()

def create_qr_code_data_url(payload_dict):
    """Encodes JSON payload into a high-res Base64 Data URL QR Code image."""
    json_str = json.dumps(payload_dict)
    qr = qrcode.QRCode(
        version=1,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=10,
        border=4,
    )
    qr.add_data(json_str)
    qr.make(fit=True)
    img = qr.make_image(fill_color="#0F2B48", back_color="white")
    
    buffered = io.BytesIO()
    img.save(buffered, format="PNG")
    img_b64 = base64.b64encode(buffered.getvalue()).decode("utf-8")
    return f"data:image/png;base64,{img_b64}"

def normalize_roll_number(value):
    """Normalize roll number (trimmed, uppercase)."""
    return (value or "").strip().upper()

def claim_browser_login(user_id, browser_id):
    """Allow one browser profile per account until that profile logs out."""
    if not browser_id or not isinstance(browser_id, str) or len(browser_id) > 64:
        return False
    db = get_connection()
    if not db:
        return not current_app.config["IS_PRODUCTION"]
    cursor = db.cursor(dictionary=True)
    try:
        if current_app.config["IS_PRODUCTION"]:
            cursor.execute("SELECT pg_advisory_xact_lock(%s)", (int(user_id),))
        cursor.execute("SELECT browser_id, (signed_in_at < NOW() - INTERVAL '2 minutes') AS expired FROM browser_login_locks WHERE user_id = %s", (user_id,))
        lock = cursor.fetchone()
        if lock and lock["browser_id"] != browser_id and not lock["expired"]:
            db.rollback()
            return False
        cursor.execute("""
            INSERT INTO browser_login_locks (user_id, browser_id) VALUES (%s, %s)
            ON CONFLICT(user_id) DO UPDATE SET browser_id = excluded.browser_id, signed_in_at = CURRENT_TIMESTAMP
        """, (user_id, browser_id))
        db.commit()
        return True
    except Exception as exc:
        db.rollback()
        current_app.logger.error("Browser lock failed: %s", exc)
        return not current_app.config["IS_PRODUCTION"]
    finally:
        cursor.close()
        db.close()


def release_browser_login(user_id, browser_id):
    if not user_id or not browser_id:
        return
    db = get_connection()
    cursor = db.cursor()
    cursor.execute("DELETE FROM browser_login_locks WHERE user_id = %s AND browser_id = %s", (user_id, browser_id))
    db.commit()
    cursor.close()
    db.close()


def sync_json_fallback_data(db, professor_id, legacy_professor_id=None):
    """Migrate a legacy JSON professor's *subjects* into PostgreSQL.

    Students are deliberately NEVER imported here. The live roster lives only in
    Neon and is populated exclusively through registration, which is validated
    against the seed roster in data/students.json (a whitelist used to reject bad
    entries, not a data source). This guarantees seeded or intentionally removed
    students can never resurface on the site — even if the database is empty.
    """
    cursor = db.cursor()
    try:
        if legacy_professor_id is not None:
            for subject in subjects_store.list_subjects(legacy_professor_id):
                cursor.execute("""
                    INSERT INTO subjects (subject_code, subject_name, professor_id, semester, section)
                    VALUES (%s, %s, %s, %s, %s)
                    ON CONFLICT (professor_id, subject_code, section) DO NOTHING
                """, (
                    subject.get("subject_code"),
                    subject.get("subject_name"),
                    professor_id,
                    subject.get("semester") or 5,
                    (subject.get("section") or "A").strip().upper(),
                ))

        db.commit()
    except Exception as e:
        db.rollback()
        logger.error("Could not sync JSON fallback data: %s", e)
    finally:
        cursor.close()


def create_database_student_from_json(db, json_student):
    """Give a fallback student a real database ID for attendance foreign keys."""
    cursor = db.cursor(dictionary=True)
    try:
        scholar_number = normalize_scholar_number(json_student.get("scholar_number"))
        cursor.execute("""
            INSERT INTO users (name, email, password, role, roll_number, scholar_number, department, section)
            VALUES (%s, %s, %s, 'student', %s, %s, %s, %s)
            ON CONFLICT DO NOTHING
            RETURNING user_id
        """, (
            json_student.get("name") or "Student",
            (json_student.get("email") or "").strip().lower(),
            json_student.get("password"),
            json_student.get("roll_number") or scholar_number[-3:],
            scholar_number,
            json_student.get("department") or "Computer Science & Engineering",
            (json_student.get("section") or "A").strip().upper(),
        ))
        row = cursor.fetchone()
        if row:
            student = dict(json_student)
            student["user_id"] = row["user_id"]
            db.commit()
            return student

        # Another request may have inserted the account first.
        cursor.execute("""
            SELECT * FROM users
            WHERE scholar_number = %s OR LOWER(email) = %s
        """, (scholar_number, (json_student.get("email") or "").strip().lower()))
        student = cursor.fetchone()
        db.commit()
        return student
    except Exception as e:
        db.rollback()
        logger.error("Could not sync fallback student: %s", e)
        return None
    finally:
        cursor.close()


# -------------------------------------------------------------
# CORS & Security Headers
# -------------------------------------------------------------
_NO_STORE_PREFIXES = (
    "/api/session-attendees/",
    "/api/auth/",
    "/api/mark-attendance",
    "/api/generate-session",
    "/api/professor/active-session",
    "/api/professor/page-violations",
    "/api/student/dashboard",
)

# Content Security Policy for the React SPA and server-rendered pages.
# Scripts are locked to same-origin bundles (no inline/eval); inline styles are
# permitted because the UI framework emits them, while data:/blob: images cover
# the generated QR codes and camera captures.
_CONTENT_SECURITY_POLICY = "; ".join((
    "default-src 'self'",
    "base-uri 'self'",
    "script-src 'self'",
    "style-src 'self' 'unsafe-inline'",
    "img-src 'self' data: blob:",
    "font-src 'self' data:",
    "connect-src 'self'",
    "form-action 'self'",
    "frame-ancestors 'none'",
    "object-src 'none'",
))


@app.after_request
def after_request(response):
    """Apply strict CORS allowlist, security headers, and cache controls."""
    origin = request.headers.get("Origin")
    allowed_origins = set(current_app.config.get("CORS_ORIGINS", ()))
    origin_host = urlsplit(origin).netloc.lower() if origin else ""
    if origin and (origin in allowed_origins or (origin_host and origin_host == request.host.lower())):
        response.headers["Access-Control-Allow-Origin"] = origin
        response.headers["Access-Control-Allow-Headers"] = "Content-Type,Authorization,X-Browser-ID"
        response.headers["Access-Control-Allow-Methods"] = "GET,PUT,POST,DELETE,OPTIONS"
        response.headers["Access-Control-Allow-Credentials"] = "true"
        response.headers["Vary"] = "Origin"

    # Security headers
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "camera=(self), microphone=(), geolocation=()")
    response.headers.setdefault("Cross-Origin-Opener-Policy", "same-origin")
    response.headers.setdefault("Cross-Origin-Resource-Policy", "same-origin")
    response.headers.setdefault("Content-Security-Policy", _CONTENT_SECURITY_POLICY)
    if current_app.config.get("IS_PRODUCTION"):
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")

    # Echo the correlation ID so clients and upstream proxies can trace it.
    request_id = getattr(g, "request_id", None)
    if request_id:
        response.headers["X-Request-ID"] = request_id

    # Never cache live attendance, auth, or mutable endpoints
    if any(request.path.startswith(prefix) for prefix in _NO_STORE_PREFIXES):
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
        response.headers["Pragma"] = "no-cache"
    elif request.path.startswith("/assets/"):
        response.headers.setdefault("Cache-Control", "public, max-age=31536000, immutable")

    return response

@app.route("/<path:path>", methods=["OPTIONS"])
def handle_options(path):
    """Handle CORS preflight requests."""
    return "", 200


DIST_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dist")

def should_serve_react():
    return os.path.exists(os.path.join(DIST_DIR, "index.html"))

@app.route("/assets/<path:path>")
def serve_react_assets(path):
    """Serve static assets from React Vite production build."""
    assets_dir = os.path.join(DIST_DIR, "assets")
    full = os.path.join(assets_dir, path)
    if os.path.exists(full):
        return send_from_directory(assets_dir, path)
    # Fallback: search dist root
    if os.path.exists(os.path.join(DIST_DIR, path)):
        return send_from_directory(DIST_DIR, path)
    return "Asset not found", 404

@app.route("/debug-dist")
def debug_dist():
    denied = _debug_access_denied()
    if denied:
        return denied
    import os as _os
    info = {"DIST_DIR": DIST_DIR, "exists": _os.path.exists(DIST_DIR)}
    if _os.path.exists(DIST_DIR):
        info["files"] = _os.listdir(DIST_DIR)
        assets = _os.path.join(DIST_DIR, "assets")
        if _os.path.exists(assets):
            info["assets"] = _os.listdir(assets)
    return jsonify(info)

# -------------------------------------------------------------
# Web Page Routes
# -------------------------------------------------------------
@app.route("/")
def index():
    """Landing page featuring separate Professor and Student portals."""
    if should_serve_react():
        return send_from_directory(DIST_DIR, "index.html")
    net_info = wifi_manager.get_network_summary()
    logger.debug("Index page - enforce_wifi_restriction: %s", net_info.get("enforce_wifi_restriction"))
    return render_template("index.html", wifi_info=net_info)

@app.route("/health")
@app.route("/healthz")
def health():
    return jsonify({"status": "ok"}), 200


@app.route("/health/ready")
def health_ready():
    """Readiness probe for the hosting load balancer.

    Always returns 200 (ready) or 503 (degraded) so platform health checks keep
    working, but only discloses database/cache internals to authorized callers
    (authenticated professors or a valid X-Health-Token). Anonymous probes see
    only the aggregate status.
    """
    db_ok, db_status = ping_db()
    if not db_ok and not os.environ.get("DATABASE_URL"):
        # Distinguish a missing configuration from a failed connection.
        db_status = "not_configured"
    cache_ok, cache_status = cache.cache_ping()
    ready = db_ok and (cache_ok or not current_app.config.get("IS_PRODUCTION"))

    payload = {"status": "ready" if ready else "degraded"}
    if _health_details_authorized():
        payload["database"] = db_status
        payload["cache"] = cache_status
    return jsonify(payload), (200 if ready else 503)


@app.errorhandler(HTTPException)
def handle_http_exception(e):
    if request.path.startswith("/api/"):
        resp = jsonify({"success": False, "message": e.description or e.name})
        resp.status_code = e.code or 500
        return resp
    return e


@app.errorhandler(Exception)
def handle_exception(e):
    if isinstance(e, HTTPException):
        return handle_http_exception(e)
    current_app.logger.exception("Unhandled error on %s %s", request.method, request.path)
    payload = {"success": False, "message": "Internal server error"}
    if current_app.config.get("DEBUG"):
        payload["detail"] = str(e)
    return jsonify(payload), 500


@app.route("/debug-db")
def debug_db():
    denied = _debug_access_denied()
    if denied:
        return denied
    ok, status = ping_db()
    return jsonify({"ok": ok, "status": status}), (200 if ok else 503)


@app.route("/debug-students")
def debug_students():
    denied = _debug_access_denied()
    if denied:
        return denied
    import json as _j, os as _o
    info = {}
    db = get_connection()
    if not isinstance(db, _NullConnection):
        try:
            cur = db.cursor(dictionary=True)
            cur.execute("SELECT user_id, name, section, role FROM users WHERE role='student' LIMIT 5")
            info["db_students_sample"] = cur.fetchall()
            cur.execute("SELECT COUNT(*) as c FROM users WHERE role='student'")
            r = cur.fetchone()
            info["db_student_count"] = (r.get("c") if isinstance(r, dict) else (r[0] if r else 0))
            cur.close()
        except Exception as e:
            info["db_error"] = str(e)
        finally:
            db.close()
    else:
        info["db"] = "null connection"
    try:
        with open(os.path.join(_o.path.dirname(_o.path.abspath(__file__)), "data", "students.json")) as f:
            data = _j.load(f)
        from collections import Counter
        info["json_student_count"] = len(data)
        info["json_sections"] = dict(Counter(s.get("section") for s in data))
    except Exception as e:
        info["json_error"] = str(e)
    return jsonify(info)


@app.route("/debug-users")
def debug_users():
    denied = _debug_access_denied()
    if denied:
        return denied
    info = {}
    db = get_connection()
    if not isinstance(db, _NullConnection):
        try:
            cur = db.cursor(dictionary=True)
            cur.execute("SELECT user_id, name, email, role, section FROM users LIMIT 50")
            info["db_users"] = cur.fetchall()
            cur.close()
        except Exception as e:
            info["db_error"] = str(e)
        finally:
            db.close()
    else:
        info["db"] = "null connection"
    return jsonify(info)


@app.route("/debug-subjects")
def debug_subjects():
    denied = _debug_access_denied()
    if denied:
        return denied
    import json as _j, os as _o
    info = {}
    db = get_connection()
    if not isinstance(db, _NullConnection):
        try:
            cur = db.cursor(dictionary=True)
            cur.execute("SELECT * FROM subjects")
            info["db_subjects"] = cur.fetchall()
            cur.close()
        except Exception as e:
            info["db_error"] = str(e)
        finally:
            db.close()
    else:
        info["db"] = "null connection"
    try:
        with open(os.path.join(_o.path.dirname(_o.path.abspath(__file__)), "data", "subjects.json")) as f:
            info["json_subjects"] = _j.load(f)
    except Exception as e:
        info["json_error"] = str(e)
    return jsonify(info)

@app.route("/debug-wifi")
def debug_wifi():
    """Debug endpoint to check wifi configuration."""
    cached = cache.cache_get("wifi_summary")
    if cached is None:
        config = wifi_manager.load_wifi_config()
        cached = {
            "wifi_ssid": config.get("wifi_ssid", "MANIT"),
            "enforce_wifi_restriction": config.get("enforce_wifi_restriction", True),
        }
        cache.cache_set("wifi_summary", cached, ttl=60)
    client_ip = get_real_client_ip()
    allowed, reason = wifi_manager.is_client_allowed(client_ip)

    return jsonify({
        "config": {
            "wifi_ssid": cached["wifi_ssid"],
        },
        "allowed": allowed,
        "enforce_wifi_restriction": cached["enforce_wifi_restriction"],
    })


# ----------------- Professor Auth Routes -----------------
@app.route("/professor/auth")
def professor_auth():
    return professor_login()

@app.route("/professor/login", methods=["GET", "POST"])
@limiter.limit("5/minute", key_func=get_login_rate_limit_key)
def professor_login():
    """Professor login route with dedicated view."""
    if request.method == "POST" and current_app.config["IS_PRODUCTION"]:
        return jsonify({"success": False, "message": "Use the React API login endpoint"}), 404
    if request.method == "GET" and should_serve_react():
        return send_from_directory(DIST_DIR, "index.html")

    if session.get("role") == "professor" and session.get("user_id"):
        return redirect(url_for("professor_dashboard"))

    if request.method == "GET":
        return render_template(
            "professor_auth.html",
            active_tab="login",
            error=None,
            success=request.args.get("success"),
            email=request.args.get("email", "")
        )

    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")

    if not email or not password:
        return render_template(
            "professor_auth.html",
            active_tab="login",
            error="Faculty email and password are required.",
            email=email
        ), 400

    db = get_connection()
    if not db:
        return render_template(
            "professor_auth.html",
            active_tab="login",
            error="Database connection failed. Please try again.",
            email=email
        ), 503

    cursor = db.cursor(dictionary=True)
    cursor.execute("SELECT * FROM users WHERE LOWER(email) = %s AND role = 'professor'", (email,))
    user = cursor.fetchone()
    cursor.close()
    db.close()

    if user and password_matches(user.get("password"), password):
        session.clear()
        session["user_id"] = user["user_id"]
        session["name"] = user["name"]
        session["role"] = "professor"
        session["email"] = user["email"]
        session["department"] = user.get("department", "Computer Science & Engineering")
        return redirect(url_for("professor_dashboard"))

    return render_template(
        "professor_auth.html",
        active_tab="login",
        error="Invalid faculty email or password.",
        email=email
    ), 401


@app.route("/professor/register", methods=["GET", "POST"])
@limiter.limit("5/hour", key_func=get_login_rate_limit_key)
def professor_register():
    """Register a new professor account."""
    if request.method == "POST":
        # Legacy form registration is disabled in EVERY mode. The only path to
        # create a professor is the code-protected React API endpoint
        # (/api/auth/professor/register), so this route can never be used to
        # bypass the faculty invitation code.
        return jsonify({"success": False, "message": "Use the React app to register"}), 404
    if request.method == "GET" and should_serve_react():
        return send_from_directory(DIST_DIR, "index.html")

    if request.method == "GET":
        return render_template("professor_auth.html", active_tab="register", error=None)

    name = request.form.get("name", "").strip()
    email = request.form.get("email", "").strip().lower()
    department = request.form.get("department", "Computer Science & Engineering").strip()
    password = request.form.get("password", "")
    confirm_password = request.form.get("confirm_password", "")

    if not name or not email or not password:
        return render_template(
            "professor_auth.html",
            active_tab="register",
            error="All fields are required.",
            name=name,
            email=email
        ), 400

    if len(password) < 6:
        return render_template(
            "professor_auth.html",
            active_tab="register",
            error="Password must contain at least 6 characters.",
            name=name,
            email=email
        ), 400

    if password != confirm_password:
        return render_template(
            "professor_auth.html",
            active_tab="register",
            error="Passwords do not match.",
            name=name,
            email=email
        ), 400

    db = get_connection()
    if not db:
        return render_template(
            "professor_auth.html",
            active_tab="register",
            error="Database connection error. Try again.",
            name=name,
            email=email
        ), 503

    cursor = db.cursor(dictionary=True)
    cursor.execute("SELECT user_id FROM users WHERE LOWER(email) = %s", (email,))
    existing = cursor.fetchone()

    if existing:
        cursor.close()
        db.close()
        return render_template(
            "professor_auth.html",
            active_tab="register",
            error="A faculty member with this email is already registered.",
            name=name,
            email=email
        ), 409

    try:
        prof_code = generate_professor_id(db)
        cursor.execute("""
            INSERT INTO users (name, email, password, role, department, section, professor_id_code)
            VALUES (%s, %s, %s, 'professor', %s, 'A', %s)
        """, (name, email, generate_password_hash(password, method="pbkdf2:sha256"), department, prof_code))
        new_prof_id = cursor.lastrowid

        db.commit()
    except Exception as e:
        db.rollback()
        cursor.close()
        db.close()
        return render_template(
            "professor_auth.html",
            active_tab="register",
            error=f"Registration failed: {e}",
            name=name,
            email=email
        ), 500

    cursor.close()
    db.close()

    return render_template(
        "professor_auth.html",
        active_tab="login",
        success="Professor registration successful! Please log in with your credentials.",
        email=email
    )


# ----------------- Student Auth Routes -----------------
@app.route("/student/auth")
def student_auth():
    return student_login()

@app.route("/student/login", methods=["GET", "POST"])
@limiter.limit("5/minute", key_func=get_login_rate_limit_key)
def student_login():
    """Student login route."""
    if request.method == "POST" and current_app.config["IS_PRODUCTION"]:
        return jsonify({"success": False, "message": "Use the React API login endpoint"}), 404
    if request.method == "GET" and should_serve_react():
        return send_from_directory(DIST_DIR, "index.html")

    if session.get("role") == "student" and session.get("user_id"):
        return redirect(url_for("student_portal"))

    if request.method == "GET":
        return render_template(
            "student_auth.html",
            active_tab="login",
            error=None,
            success=request.args.get("success"),
            identifier=request.args.get("identifier", "")
        )

    identifier = request.form.get("identifier", "").strip()
    password = request.form.get("password", "")

    if not identifier or not password:
        return render_template(
            "student_auth.html",
            active_tab="login",
            error="Scholar number or email and password are required.",
            identifier=identifier
        ), 400

    db = get_connection()
    if not db:
        return render_template(
            "student_auth.html",
            active_tab="login",
            error="Database connection failed.",
            identifier=identifier
        ), 503

    norm_scholar = normalize_scholar_number(identifier)
    cursor = db.cursor(dictionary=True)
    cursor.execute("""
        SELECT * FROM users
        WHERE (scholar_number = %s OR LOWER(email) = %s) AND role = 'student'
    """, (norm_scholar, identifier.lower()))
    user = cursor.fetchone()
    cursor.close()
    db.close()

    if user and password_matches(user.get("password"), password):
        session.clear()
        session["user_id"] = user["user_id"]
        session["name"] = user["name"]
        session["role"] = "student"
        session["email"] = user["email"]
        session["roll_number"] = user.get("roll_number")
        session["scholar_number"] = user.get("scholar_number")
        session["department"] = user.get("department", "Computer Science & Engineering")
        return redirect(url_for("student_portal"))

    return render_template(
        "student_auth.html",
        active_tab="login",
        error="Invalid scholar number or password.",
        identifier=identifier
    ), 401


@app.route("/student/register", methods=["GET", "POST"])
@limiter.limit("5/hour", key_func=get_login_rate_limit_key)
def student_register():
    """Register a new student account."""
    if request.method == "POST" and current_app.config["IS_PRODUCTION"]:
        return jsonify({"success": False, "message": "Use the React API registration endpoint"}), 404
    if request.method == "GET" and should_serve_react():
        return send_from_directory(DIST_DIR, "index.html")

    if request.method == "GET":
        return render_template("student_auth.html", active_tab="register", error=None)

    name = request.form.get("name", "").strip()
    scholar_number = normalize_scholar_number(request.form.get("scholar_number"))
    email = request.form.get("email", "").strip().lower()
    department = request.form.get("department", "Computer Science & Engineering").strip()
    section = request.form.get("section", "A").strip().upper()
    password = request.form.get("password", "")
    confirm_password = request.form.get("confirm_password", "")

    form_data = {"name": name, "scholar_number": scholar_number, "email": email}

    if not name or not scholar_number or not email or not password:
        return render_template(
            "student_auth.html",
            active_tab="register",
            error="All fields are required.",
            **form_data
        ), 400

    if len(password) < 6:
        return render_template(
            "student_auth.html",
            active_tab="register",
            error="Password must contain at least 6 characters.",
            **form_data
        ), 400

    if password != confirm_password:
        return render_template(
            "student_auth.html",
            active_tab="register",
            error="Passwords do not match.",
            **form_data
        ), 400

    db = get_connection()
    if not db:
        return render_template(
            "student_auth.html",
            active_tab="register",
            error="Database connection failed.",
            **form_data
        ), 503

    cursor = db.cursor(dictionary=True)
    cursor.execute("""
        SELECT user_id, email, scholar_number FROM users
        WHERE email = %s OR scholar_number = %s
    """, (email, scholar_number))
    existing = cursor.fetchone()

    if existing:
        cursor.close()
        db.close()
        dup = "Email" if existing.get("email", "").lower() == email else "Scholar number"
        return render_template(
            "student_auth.html",
            active_tab="register",
            error=f"{dup} is already registered. Please log in.",
            **form_data
        ), 409

    try:
        # Extract roll number from last 3 digits of scholar number
        roll_number = scholar_number[-3:] if len(scholar_number) >= 3 else scholar_number
        cursor.execute("""
            INSERT INTO users (name, email, scholar_number, password, role, roll_number, department, section)
            VALUES (%s, %s, %s, %s, 'student', %s, %s, %s)
        """, (
            name,
            email,
            scholar_number,
            generate_password_hash(password, method="pbkdf2:sha256"),
            roll_number,
            department,
            section
        ))
        db.commit()
    except Exception as e:
        db.rollback()
        cursor.close()
        db.close()
        return render_template(
            "student_auth.html",
            active_tab="register",
            error=f"Registration error: {e}",
            **form_data
        ), 500

    cursor.close()
    db.close()

    return render_template(
        "student_auth.html",
        active_tab="login",
        success="Registration successful! You can now log in with your scholar number and password.",
        identifier=scholar_number
    )


# Backward compatibility redirects
@app.route("/login", methods=["GET", "POST"])
def login():
    role = request.args.get("role") or request.form.get("role", "student")
    if role == "professor":
        return redirect(url_for("professor_login"))
    return redirect(url_for("student_login"))

@app.route("/register", methods=["GET", "POST"])
def register():
    return redirect(url_for("student_register"))


@app.route("/change-password", methods=["GET", "POST"])
@app.route("/password", methods=["GET"])
def change_password():
    """Allow logged-in student to update their password."""
    if request.method == "POST" and current_app.config["IS_PRODUCTION"]:
        return jsonify({"success": False, "message": "Use the React API password endpoint"}), 404
    if request.method == "GET" and should_serve_react():
        return send_from_directory(DIST_DIR, "index.html")

    if session.get("role") != "student" or not session.get("user_id"):
        return redirect(url_for("student_login"))

    if request.method == "GET":
        return render_template("change_password.html", error=None, success=None)

    current_password = request.form.get("current_password", "")
    new_password = request.form.get("new_password", "")
    confirm_password = request.form.get("confirm_password", "")

    if len(new_password) < 6:
        return render_template("change_password.html", error="Password must have at least 6 characters.", success=None), 400
    if new_password != confirm_password:
        return render_template("change_password.html", error="Passwords do not match.", success=None), 400

    user = student_store.find_student(session["user_id"])
    if not user or not password_matches(user.get("password"), current_password):
        return render_template("change_password.html", error="Current password is incorrect.", success=None), 400

    student_store.update_password(session["user_id"], generate_password_hash(new_password, method="pbkdf2:sha256"))

    return render_template("change_password.html", error=None, success="Password updated successfully.")


@app.route("/logout")
def logout():
    release_browser_login(session.get("user_id"), session.get("browser_id"))
    session.clear()
    return redirect(url_for("index"))


# ----------------- Dashboard Routes -----------------
@app.route("/professor")
@app.route("/teacher")
def professor_dashboard():
    """Faculty Dashboard: QR generator, live attendance, and student details."""
    if should_serve_react():
        return send_from_directory(DIST_DIR, "index.html")

    prof_id = session.get("user_id")
    if not prof_id or session.get("role") != "professor":
        return redirect(url_for("professor_login"))

    db = get_connection()
    cursor = db.cursor(dictionary=True)

    # Fetch professor's subjects
    cursor.execute("SELECT * FROM subjects WHERE professor_id = %s", (prof_id,))
    subjects = cursor.fetchall()

    # Fetch all registered students for student details section
    cursor.execute("""
        SELECT u.user_id, u.name, u.email, u.scholar_number, u.roll_number, u.department, u.section,
               COUNT(DISTINCT a.log_id) as total_attended,
               (SELECT COUNT(DISTINCT session_id) FROM sessions) as total_held
        FROM users u
        LEFT JOIN attendance_logs a ON u.user_id = a.student_id AND a.status = 'Present'
        WHERE u.role = 'student'
        GROUP BY u.user_id, u.name, u.email, u.scholar_number, u.roll_number, u.department, u.section
        ORDER BY u.roll_number ASC
    """)
    students_list = cursor.fetchall()

    for s in students_list:
        held = s.get("total_held", 0) or 0
        att = s.get("total_attended", 0) or 0
        s["percentage"] = round((att / held * 100), 1) if held > 0 else 100.0

    cursor.close()
    db.close()

    wifi_info = wifi_manager.get_network_summary()
    return render_template(
        "professor.html",
        professor_name=session.get("name"),
        subjects=subjects,
        students_list=students_list,
        wifi_info=wifi_info
    )

@app.route("/teacher_portfolio")
def teacher_portfolio():
    return redirect(url_for("professor_dashboard"))

@app.route("/professor/page-violations")
def professor_page_violations():
    if should_serve_react():
        return send_from_directory(DIST_DIR, "index.html")
    return redirect(url_for("professor_dashboard"))



@app.route("/student")
def student_portal():
    """Student portfolio with subject-wise pie charts, data boxes, and QR scanner."""
    if should_serve_react():
        return send_from_directory(DIST_DIR, "index.html")

    student_id = session.get("user_id")
    if not student_id or session.get("role") != "student":
        return redirect(url_for("student_login"))

    db = get_connection()
    cursor = db.cursor(dictionary=True)

    # Fetch student's attendance summary across all subjects
    query = """
    SELECT s.subject_id, s.subject_code, s.subject_name,
           COUNT(DISTINCT sess.session_id) as total_sessions,
           COUNT(DISTINCT a.log_id) as attended_sessions
    FROM subjects s
    LEFT JOIN sessions sess ON s.subject_id = sess.subject_id
    LEFT JOIN attendance_logs a ON sess.session_id = a.session_id AND a.student_id = %s AND a.status = 'Present'
    GROUP BY s.subject_id, s.subject_code, s.subject_name
    ORDER BY s.subject_code ASC
    """
    cursor.execute(query, (student_id,))
    stats = cursor.fetchall()

    # Calculate percentages and missed sessions for pie charts
    total_all_sessions = 0
    total_all_attended = 0

    for s in stats:
        tot = s["total_sessions"] or 0
        att = s["attended_sessions"] or 0
        missed = max(0, tot - att)
        s["missed_sessions"] = missed
        s["percentage"] = round((att / tot * 100), 1) if tot > 0 else 100.0
        s["eligible"] = (s["percentage"] >= 75.0)
        total_all_sessions += tot
        total_all_attended += att

    overall_missed = max(0, total_all_sessions - total_all_attended)
    overall_percentage = round((total_all_attended / total_all_sessions * 100), 1) if total_all_sessions > 0 else 100.0
    overall_summary = {
        "total_sessions": total_all_sessions,
        "attended_sessions": total_all_attended,
        "missed_sessions": overall_missed,
        "percentage": overall_percentage,
        "eligible": overall_percentage >= 75.0
    }

    # Recent attendance logs
    cursor.execute("""
        SELECT a.scanned_at, a.status, s.session_code, sub.subject_name, sub.subject_code
        FROM attendance_logs a
        JOIN sessions s ON a.session_id = s.session_id
        JOIN subjects sub ON s.subject_id = sub.subject_id
        WHERE a.student_id = %s
        ORDER BY a.scanned_at DESC LIMIT 10
    """, (student_id,))
    recent_logs = cursor.fetchall()

    cursor.execute("SELECT user_id, name, email, roll_number, scholar_number, department, section FROM users WHERE user_id = %s", (student_id,))
    student_row = cursor.fetchone() or {}

    cursor.close()
    db.close()

    student = {
        "user_id": student_id,
        "name": student_row.get("name", session.get("name", "Student")),
        "email": student_row.get("email", session.get("email", "")),
        "roll_number": student_row.get("roll_number", session.get("roll_number", "")),
        "scholar_number": student_row.get("scholar_number", session.get("scholar_number", "")),
        "department": student_row.get("department", "Computer Science & Engineering"),
        "section": student_row.get("section", "A"),
        "role": "student"
    }

    wifi_info = wifi_manager.get_network_summary()
    return render_template(
        "student.html",
        student=student,
        stats=stats,
        overall=overall_summary,
        recent_logs=recent_logs,
        wifi_info=wifi_info
    )


@app.route("/history")
def history():
    """Master archive of past lecture sessions and logs."""
    if should_serve_react():
        return send_from_directory(DIST_DIR, "index.html")
    if session.get("role") != "professor" or not session.get("user_id"):
        return redirect(url_for("professor_login"))

    db = get_connection()
    cursor = db.cursor(dictionary=True)

    cursor.execute("""
        SELECT s.session_id, s.session_code, s.section, s.status, s.created_at, s.expires_at,
               sub.subject_code, sub.subject_name, u.name as professor_name,
               COUNT(a.log_id) as student_count
        FROM sessions s
        JOIN subjects sub ON s.subject_id = sub.subject_id
        JOIN users u ON s.professor_id = u.user_id
        LEFT JOIN attendance_logs a ON s.session_id = a.session_id
        WHERE s.professor_id = %s
        GROUP BY s.session_id, s.session_code, s.section, s.status, s.created_at, s.expires_at,
                 sub.subject_code, sub.subject_name, u.name
        ORDER BY s.created_at DESC
    """, (session.get("user_id"),))
    sessions_list = cursor.fetchall()
    cursor.close()
    db.close()
    return render_template("history.html", sessions=sessions_list)


@app.route("/wifi-blocked")
def serve_wifi_blocked_page():
    """Serve the standalone Wi-Fi restriction page without requiring React assets."""
    info = wifi_manager.get_network_summary()
    client_ip = get_real_client_ip()
    allowed, reason = wifi_manager.is_client_allowed(client_ip)
    return render_template(
        "wifi_blocked.html",
        info={"wifi_ssid": info["wifi_ssid"]},
        allowed=allowed,
    ), 200 if allowed else 403


@app.route("/browser-restricted")
def serve_browser_restricted_page():
    if should_serve_react():
        return send_from_directory(DIST_DIR, "index.html")
    return render_template("browser_restricted.html")


@app.route("/terms")
def serve_terms_page():
    if should_serve_react():
        return send_from_directory(DIST_DIR, "index.html")
    return render_template("terms.html")


# -------------------------------------------------------------
# REST Backend APIs
# -------------------------------------------------------------
@app.route("/api/auth/me", methods=["GET"])
def api_auth_me():
    """Return currently authenticated user session details."""
    user_id = session.get("user_id")
    if not user_id:
        return jsonify({"authenticated": False, "user": None})

    browser_id = request.headers.get("X-Browser-ID", "")
    if session.get("browser_id") and session["browser_id"] != browser_id:
        session.clear()
        return jsonify({"authenticated": False, "user": None, "browser_restricted": True}), 409

    db = get_connection()
    cursor = db.cursor(dictionary=True)
    cursor.execute("SELECT user_id, name, email, scholar_number, roll_number, role, department, section, professor_id_code FROM users WHERE user_id = %s", (user_id,))
    user = cursor.fetchone()
    cursor.close()
    db.close()

    if not user:
        session.clear()
        return jsonify({"authenticated": False, "user": None})

    return jsonify({"authenticated": True, "user": user})


def _professor_has_live_session(prof_id):
    """True when the professor has an attendance session whose timer is still running.

    Used to lock logout while a class QR is active. Fails open (returns False) on
    database errors so a transient glitch can never permanently lock a professor out.
    """
    db = get_connection()
    if isinstance(db, _NullConnection):
        return False
    cursor = None
    try:
        cursor = db.cursor(dictionary=True)
        cursor.execute(
            "SELECT expires_at FROM sessions WHERE professor_id = %s AND status = 'active'",
            (prof_id,),
        )
        now = utc_now()
        for row in (cursor.fetchall() or []):
            expires_at = parse_datetime(row.get("expires_at"))
            if expires_at and expires_at > now:
                return True
        return False
    except Exception as exc:
        current_app.logger.warning("Could not check live session for logout lock: %s", exc)
        return False
    finally:
        if cursor is not None:
            cursor.close()
        db.close()


@app.route("/api/auth/logout", methods=["POST", "GET"])
def api_auth_logout():
    """Clear session and log out.

    Professors cannot log out while a class QR session is still running (the
    timer has not hit zero) so a live class is never interrupted accidentally.
    Students are unaffected. The check fails open on database errors.
    """
    user_id = session.get("user_id")
    role = session.get("role")
    if role == "professor" and user_id and _professor_has_live_session(user_id):
        audit_log("logout_blocked_live_session", user_id=user_id, ip=get_real_client_ip())
        return jsonify({
            "success": False,
            "code": "CLASS_SESSION_ACTIVE",
            "message": "You cannot log out while a class QR session is running. Wait for the timer to finish, then try again.",
        }), 409

    audit_log("logout", user_id=user_id, role=role, ip=get_real_client_ip())
    release_browser_login(user_id, session.get("browser_id"))
    session.clear()
    return jsonify({"success": True, "message": "Logged out successfully"})


_OTP_PURPOSES = ("student_registration", "professor_registration")


@app.route("/api/auth/verify-otp", methods=["POST"])
@limiter.limit("10/minute", key_func=get_login_rate_limit_key)
def api_verify_otp():
    """Verify an emailed OTP and activate (mark verified) the account."""
    data = request.get_json() or {}
    email = (data.get("email") or "").strip().lower()
    code = (data.get("code") or "").strip()
    purpose = (data.get("purpose") or "").strip()
    if purpose not in _OTP_PURPOSES:
        return jsonify({"success": False, "message": "Invalid verification purpose"}), 400
    if not email or not code:
        return jsonify({"success": False, "message": "Email and verification code are required"}), 400

    if not email_service.verify_otp(email, purpose, code):
        audit_log("otp_verification_failed", email=email, purpose=purpose, ip=get_real_client_ip())
        return jsonify({"success": False, "message": "Invalid or expired code. Please check and try again."}), 400

    role = "student" if purpose == "student_registration" else "professor"
    db = get_connection()
    if isinstance(db, _NullConnection):
        return jsonify({"success": False, "message": "Database unavailable. Please try again."}), 503
    try:
        cursor = db.cursor()
        cursor.execute(
            "UPDATE users SET verified = TRUE WHERE LOWER(email) = %s AND role = %s",
            (email, role),
        )
        db.commit()
        updated = cursor.rowcount
        cursor.close()
        db.close()
        if updated == 0:
            return jsonify({"success": False, "message": "No account found for this email"}), 404
        audit_log("email_verified", email=email, purpose=purpose)
        return jsonify({"success": True, "message": "Email verified! You can now log in."})
    except Exception as exc:
        try:
            db.rollback()
        except Exception:
            pass
        current_app.logger.exception("OTP verification failed: %s", exc)
        return jsonify({"success": False, "message": "Verification failed. Please try again."}), 500


@app.route("/api/auth/resend-otp", methods=["POST"])
@limiter.limit("3/hour", key_func=get_login_rate_limit_key)
def api_resend_otp():
    """Re-send an OTP to an unverified account's email."""
    data = request.get_json() or {}
    email = (data.get("email") or "").strip().lower()
    purpose = (data.get("purpose") or "").strip()
    if purpose not in _OTP_PURPOSES:
        return jsonify({"success": False, "message": "Invalid verification purpose"}), 400
    if not email:
        return jsonify({"success": False, "message": "Email is required"}), 400

    role = "student" if purpose == "student_registration" else "professor"
    db = get_connection()
    if isinstance(db, _NullConnection):
        return jsonify({"success": False, "message": "Database unavailable"}), 503
    try:
        cursor = db.cursor(dictionary=True)
        cursor.execute(
            "SELECT verified FROM users WHERE LOWER(email) = %s AND role = %s",
            (email, role),
        )
        row = cursor.fetchone()
        cursor.close()
        db.close()
        if not row:
            return jsonify({"success": False, "message": "No pending account found for this email"}), 404
        if row.get("verified", True):
            return jsonify({"success": False, "message": "This account is already verified. Please log in."}), 400
        email_service.issue_and_send_otp(email, purpose)
        audit_log("otp_resent", email=email, purpose=purpose)
        return jsonify({"success": True, "message": "A new verification code has been sent to your email."})
    except Exception as exc:
        current_app.logger.exception("OTP resend failed: %s", exc)
        return jsonify({"success": False, "message": "Could not resend code. Please try again."}), 500


@app.route("/api/auth/browser-heartbeat", methods=["POST"])
def api_browser_heartbeat():
    """Keep the browser lock alive while its authenticated app is open."""
    user_id = session.get("user_id")
    browser_id = session.get("browser_id")
    if not user_id or not browser_id:
        return jsonify({"success": False}), 401
    db = get_connection()
    cursor = db.cursor()
    cursor.execute("UPDATE browser_login_locks SET signed_in_at = CURRENT_TIMESTAMP WHERE user_id = %s AND browser_id = %s", (user_id, browser_id))
    db.commit()
    updated = cursor.rowcount == 1
    cursor.close()
    db.close()
    return jsonify({"success": updated}), (200 if updated else 409)


@app.route("/api/auth/professor/login", methods=["POST"])
@limiter.limit("5/minute", key_func=get_login_rate_limit_key)
@limiter.limit("5000/day")
def api_professor_login():
    """API endpoint for professor authentication."""
    data = request.get_json() or {}
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""
    if not email or not password:
        return jsonify({"success": False, "message": "Email and password are required"}), 400

    db = get_connection()
    use_db = not isinstance(db, _NullConnection)
    if not use_db and current_app.config["IS_PRODUCTION"]:
        return jsonify({"success": False, "message": "Authentication database unavailable"}), 503

    user = None
    from_database = False
    if use_db:
        try:
            cursor = db.cursor(dictionary=True)
            cursor.execute("SELECT * FROM users WHERE LOWER(email) = %s AND role = 'professor'", (email,))
            user = cursor.fetchone()
            cursor.close()
            from_database = user is not None
        except Exception as exc:
            db.rollback()
            current_app.logger.error("Professor login database error: %s", exc)
            if current_app.config["IS_PRODUCTION"]:
                db.close()
                return jsonify({"success": False, "message": "Authentication database unavailable"}), 503

    if user is None and current_app.config["ALLOW_JSON_FALLBACK"]:
        user = professor_store.find_professor(email)
    if not user or not password_matches(user.get("password"), password):
        db.close()
        audit_log("professor_login_failure", email=email, ip=get_real_client_ip())
        return jsonify({"success": False, "message": "Invalid faculty email or password"}), 401

    # Email-verification gate: accounts created via registration must confirm
    # their email with an OTP before signing in. Pre-existing accounts default
    # to verified and are unaffected.
    if not user.get("verified", True):
        db.close()
        audit_log("professor_login_unverified", email=email, ip=get_real_client_ip())
        return jsonify({
            "success": False,
            "code": "EMAIL_NOT_VERIFIED",
            "message": "Please verify your email with the code we sent to activate your account.",
            "email": user.get("email") or email,
        }), 403

    if use_db and current_app.config["ALLOW_JSON_FALLBACK"]:
        try:
            if not from_database:
                cursor = db.cursor(dictionary=True)
                cursor.execute("""
                    INSERT INTO users (name, email, password, role, department, section, professor_id_code)
                    VALUES (%s, %s, %s, 'professor', %s, 'A', %s)
                    RETURNING user_id
                """, (user.get("name"), user.get("email"), user.get("password"), user.get("department"), user.get("professor_id_code")))
                row = cursor.fetchone()
                cursor.close()
                if row:
                    user = dict(user)
                    user["user_id"] = row["user_id"]
            json_professor = professor_store.find_professor(email)
            legacy_professor_id = json_professor.get("user_id") if json_professor else None
            sync_json_fallback_data(db, user["user_id"], legacy_professor_id)
            db.commit()
        except Exception as exc:
            db.rollback()
            current_app.logger.error("Professor account synchronization failed: %s", exc)
    db.close()

    browser_id = request.headers.get("X-Browser-ID", "")
    if not browser_id:
        return jsonify({"success": False, "code": "BROWSER_ID_REQUIRED", "message": "Browser identity is required"}), 400
    if not claim_browser_login(user["user_id"], browser_id):
        return jsonify({"success": False, "code": "BROWSER_ALREADY_ACTIVE", "message": "This account is already signed in from another browser. Sign out there before continuing."}), 409

    session.clear()
    session.permanent = True
    session["user_id"] = user["user_id"]
    session["name"] = user["name"]
    session["role"] = "professor"
    session["email"] = user["email"]
    session["department"] = user.get("department", "Computer Science & Engineering")
    session["professor_id_code"] = user.get("professor_id_code") or f"PROF-MANIT-{user['user_id']}"
    session["browser_id"] = browser_id
    audit_log("professor_login_success", user_id=user["user_id"], email=user["email"], ip=get_real_client_ip())
    return jsonify({
        "success": True,
        "message": "Login successful",
        "user": {
            "user_id": user["user_id"],
            "name": user["name"],
            "email": user["email"],
            "role": "professor",
            "department": session["department"],
            "professor_id_code": session["professor_id_code"]
        }
    })


@app.route("/api/auth/professor/register", methods=["POST"])
@limiter.limit("5/hour", key_func=get_login_rate_limit_key)
@limiter.limit("100/day")
def api_professor_register():
    """API endpoint for invited professor registration."""
    data = request.get_json() or {}
    name = (data.get("name") or "").strip()
    email = (data.get("email") or "").strip().lower()
    department = (data.get("department") or "Computer Science & Engineering").strip()
    password = data.get("password") or ""
    confirm_password = data.get("confirm_password") or ""
    registration_code = data.get("registration_code") or ""

    # Professor accounts are privileged, so self-registration is ALWAYS gated by
    # the invitation code — regardless of environment. If no code is configured,
    # self-registration is disabled entirely and the admin creates faculty
    # accounts out-of-band. This stops students from creating professor IDs even
    # if a deployment is not running in production mode.
    expected_code = current_app.config.get("PROFESSOR_REGISTRATION_CODE", "")
    if not expected_code:
        return jsonify({
            "success": False,
            "message": "Professor registration is currently disabled. Please contact your administrator.",
        }), 503
    if not registration_code or not secrets.compare_digest(str(registration_code), str(expected_code)):
        return jsonify({
            "success": False,
            "message": "A valid faculty invitation code is required to register as a professor.",
        }), 403

    if not name or not email or not password:
        return jsonify({"success": False, "message": "All fields are required"}), 400

    if len(password) < 6:
        return jsonify({"success": False, "message": "Password must contain at least 6 characters"}), 400

    if confirm_password and password != confirm_password:
        return jsonify({"success": False, "message": "Passwords do not match"}), 400

    # Only official MANIT faculty emails may create a professor account.
    domain_ok, domain_msg = validate_email_domain(email, "professor")
    if not domain_ok:
        return jsonify({"success": False, "message": domain_msg}), 400

    # Try database first (if available), else fall back to JSON store
    db = get_connection()
    if not isinstance(db, _NullConnection):
        try:
            cursor = db.cursor(dictionary=True)
            cursor.execute("SELECT user_id FROM users WHERE LOWER(email) = %s", (email,))
            existing = cursor.fetchone()
            if existing:
                cursor.close()
                db.close()
                return jsonify({"success": False, "message": "A faculty member with this email is already registered"}), 409
            import uuid
            prof_code = f"PROF-MANIT-{uuid.uuid4().hex[:6].upper()}"
            # Require verification only when email can actually be sent; if the
            # Brevo key/sender is missing or delivery fails, activate the account
            # instead of locking the faculty member out.
            email_verification = bool(current_app.config.get("ENABLE_EMAIL_VERIFICATION", True)) and email_service.email_configured()
            verified = not email_verification
            cursor.execute("""
                INSERT INTO users (name, email, password, role, department, section, professor_id_code, verified)
                VALUES (%s, %s, %s, 'professor', %s, 'A', %s, %s)
            """, (name, email, generate_password_hash(password, method="pbkdf2:sha256"), department, prof_code, verified))
            db.commit()

            otp_sent = False
            if email_verification:
                otp_sent = email_service.issue_and_send_otp(email, "professor_registration")
                if not otp_sent:
                    current_app.logger.warning("OTP email failed for %s; activating faculty account without verification.", email)
                    cursor.execute("UPDATE users SET verified = TRUE WHERE email = %s AND role = 'professor'", (email,))
                    db.commit()
                    email_verification = False

            cursor.close()
            db.close()
            audit_log("professor_registered", email=email, professor_id_code=prof_code, verified=verified, otp_sent=otp_sent)
            if email_verification and otp_sent:
                return jsonify({
                    "success": True,
                    "message": f"Professor registration successful! Assigned Professor ID: {prof_code}. We've emailed you a verification code — enter it to activate your account.",
                    "professor_id_code": prof_code,
                    "email_verification_required": True,
                    "email": email,
                })
            return jsonify({
                "success": True,
                "message": f"Professor registration successful! Assigned Professor ID: {prof_code}. Please log in.",
                "professor_id_code": prof_code
            })
        except Exception as e:
            try:
                db.rollback()
            except Exception:
                pass
    if current_app.config["IS_PRODUCTION"]:
        return jsonify({"success": False, "message": "Registration database unavailable"}), 503
    ok, prof_code = professor_store.add_professor(
        name=name,
        email=email,
        department=department,
        password=password,
    )
    if not ok:
        return jsonify({"success": False, "message": prof_code}), 409

    return jsonify({
        "success": True,
        "message": f"Professor registration successful! Assigned Professor ID: {prof_code}. Please log in.",
        "professor_id_code": prof_code
    })


@app.route("/api/auth/student/login", methods=["POST"])
@limiter.limit("5/minute", key_func=get_login_rate_limit_key)
@limiter.limit("5000/day")
def api_student_login():
    """API endpoint for student authentication."""
    data = request.get_json() or {}
    identifier = (data.get("identifier") or data.get("roll_number") or data.get("scholar_number") or "").strip()
    password = data.get("password") or ""
    if not identifier or not password:
        return jsonify({"success": False, "message": "Scholar number or email and password are required"}), 400

    db = get_connection()
    use_db = not isinstance(db, _NullConnection)
    if not use_db and current_app.config["IS_PRODUCTION"]:
        return jsonify({"success": False, "message": "Authentication database unavailable"}), 503

    user = None
    from_database = False
    if use_db:
        try:
            cursor = db.cursor(dictionary=True)
            cursor.execute("SELECT * FROM users WHERE (scholar_number = %s OR LOWER(email) = %s OR roll_number = %s) AND role = 'student'", (identifier, identifier.lower(), identifier))
            user = cursor.fetchone()
            cursor.close()
            from_database = user is not None
        except Exception as exc:
            db.rollback()
            current_app.logger.error("Student login database error: %s", exc)
            if current_app.config["IS_PRODUCTION"]:
                db.close()
                return jsonify({"success": False, "message": "Authentication database unavailable"}), 503

    if user is None and current_app.config["ALLOW_JSON_FALLBACK"]:
        user = student_store.find_student(identifier)
    if not user or not password_matches(user.get("password"), password):
        db.close()
        audit_log("student_login_failure", identifier=identifier, ip=get_real_client_ip())
        return jsonify({"success": False, "message": "Invalid scholar number or password"}), 401

    # Student accounts no longer use email verification. Any legacy account
    # registered before this change is auto-activated on first login instead
    # of being blocked by an OTP gate.
    if not user.get("verified", True):
        if use_db and user.get("user_id") is not None:
            try:
                cursor = db.cursor()
                cursor.execute("UPDATE users SET verified = TRUE WHERE user_id = %s AND role = 'student'", (user["user_id"],))
                db.commit()
                cursor.close()
            except Exception as exc:
                db.rollback()
                current_app.logger.warning("Could not auto-activate legacy student account: %s", exc)
        user["verified"] = True
        audit_log("student_login_auto_activated", identifier=identifier, ip=get_real_client_ip())

    if use_db and current_app.config["ALLOW_JSON_FALLBACK"] and not from_database:
        user = create_database_student_from_json(db, user) or user
    db.close()

    browser_id = request.headers.get("X-Browser-ID", "")
    if not browser_id:
        return jsonify({"success": False, "code": "BROWSER_ID_REQUIRED", "message": "Browser identity is required"}), 400
    if not claim_browser_login(user["user_id"], browser_id):
        return jsonify({"success": False, "code": "BROWSER_ALREADY_ACTIVE", "message": "This account is already signed in from another browser. Sign out there before continuing."}), 409

    session.clear()
    session.permanent = True
    session["user_id"] = user["user_id"]
    session["name"] = user["name"]
    session["role"] = "student"
    session["email"] = user["email"]
    session["roll_number"] = user.get("roll_number")
    session["scholar_number"] = user.get("scholar_number")
    session["department"] = user.get("department", "Computer Science & Engineering")
    session["section"] = user.get("section", "A")
    session["browser_id"] = browser_id
    audit_log("student_login_success", user_id=user["user_id"], email=user["email"], ip=get_real_client_ip())
    return jsonify({
        "success": True,
        "message": "Login successful",
        "user": {
            "user_id": user["user_id"],
            "name": user["name"],
            "email": user["email"],
            "scholar_number": user.get("scholar_number"),
            "roll_number": user.get("roll_number"),
            "department": session["department"],
            "section": session["section"],
            "role": "student"
        }
    })


@app.route("/api/auth/student/register", methods=["POST"])
@limiter.limit("5/hour", key_func=get_login_rate_limit_key)
@limiter.limit("2000/day")
def api_student_register():
    """API endpoint for student registration.

    New students are stored in Neon (the live roster). The seeded roster in
    data/students.json is used ONLY to validate that the registrant is an
    official student with a well-formed roll number."""
    data = request.get_json() or {}
    name = (data.get("name") or "").strip()
    roll_number = (data.get("roll_number") or "").strip().upper()
    scholar_number = normalize_scholar_number(data.get("scholar_number") or roll_number)
    # Auto-generate MANIT email from scholar number if not provided
    email = (data.get("email") or "").strip().lower()
    if not email and scholar_number:
        email = f"{scholar_number.lower()}@stu.manit.ac.in"
    department = (data.get("department") or "Computer Science & Engineering").strip()
    section = (data.get("section") or "A").strip().upper()
    password = data.get("password") or ""
    confirm_password = data.get("confirm_password") or ""

    if not name or not roll_number or not scholar_number or not email or not password:
        return jsonify({"success": False, "message": "All fields are required"}), 400

    if len(password) < 6:
        return jsonify({"success": False, "message": "Password must contain at least 6 characters"}), 400

    if confirm_password and password != confirm_password:
        return jsonify({"success": False, "message": "Passwords do not match"}), 400

    # Only official MANIT student emails may create a student account.
    domain_ok, domain_msg = validate_email_domain(email, "student")
    if not domain_ok:
        return jsonify({"success": False, "message": domain_msg}), 400

    # Reject malformed roll numbers and anyone not in the official seed records.
    valid, message = validate_student_registration(roll_number, scholar_number, section)
    if not valid:
        return jsonify({"success": False, "message": message}), 400

    # Try database first (if available), else fall back to JSON store
    db = get_connection()
    if not isinstance(db, _NullConnection):
        try:
            cursor = db.cursor(dictionary=True)
            cursor.execute("SELECT user_id FROM users WHERE email = %s OR scholar_number = %s", (email, scholar_number))
            existing = cursor.fetchone()
            if existing:
                cursor.close()
                db.close()
                return jsonify({"success": False, "message": "Email or scholar number is already registered"}), 409
            # Students skip email verification entirely: accounts are created
            # active and can log in immediately (OTP is professor-only now).
            verified = True
            cursor.execute("""
                INSERT INTO users (name, email, password, role, roll_number, scholar_number, department, section, verified)
                VALUES (%s, %s, %s, 'student', %s, %s, %s, %s, %s)
            """, (name, email, generate_password_hash(password, method="pbkdf2:sha256"), roll_number, scholar_number, department, section, verified))
            db.commit()
            invalidate_students_cache()

            cursor.close()
            db.close()
            audit_log("student_registered", email=email, section=section, verified=verified)
            return jsonify({"success": True, "message": "Registration successful! You can now log in."})
        except Exception as e:
            try:
                db.rollback()
            except Exception:
                pass
            # fall through to JSON store in development only
    if current_app.config["IS_PRODUCTION"]:
        return jsonify({"success": False, "message": "Registration database unavailable"}), 503
    ok, msg = student_store.add_student(
        name=name,
        scholar_number=scholar_number,
        email=email,
        department=department,
        section=section,
        password=generate_password_hash(password, method="pbkdf2:sha256"),
        roll_number=roll_number,
    )
    if not ok:
        return jsonify({"success": False, "message": msg}), 409
    return jsonify({"success": True, "message": "Registration successful! You can now log in."})


def _update_user_password(user_id, current_password, new_password):
    hashed = generate_password_hash(new_password, method="pbkdf2:sha256")
    db = get_connection()
    if not isinstance(db, _NullConnection):
        cursor = None
        try:
            cursor = db.cursor(dictionary=True)
            cursor.execute("SELECT user_id, password FROM users WHERE user_id = %s", (user_id,))
            user = cursor.fetchone()
            if not user:
                return False, "Account not found", 404
            if not password_matches(user.get("password"), current_password):
                return False, "Current password is incorrect", 400
            cursor.execute("UPDATE users SET password = %s WHERE user_id = %s", (hashed, user_id))
            db.commit()
            return True, "Password updated successfully", 200
        except Exception as exc:
            db.rollback()
            current_app.logger.error("Password update failed: %s", exc)
            return False, "Could not update password", 500
        finally:
            if cursor is not None:
                cursor.close()
            db.close()

    if not current_app.config.get("ALLOW_JSON_FALLBACK"):
        return False, "Database unavailable", 503
    user = student_store.find_student(user_id)
    if not user or not password_matches(user.get("password"), current_password):
        return False, "Current password is incorrect", 400
    student_store.update_password(user_id, hashed)
    return True, "Password updated successfully", 200


@app.route("/api/auth/change-password", methods=["POST"])
@limiter.limit("5/minute", key_func=get_user_rate_limit_key)
def api_change_password():
    """API endpoint for changing user password."""
    user_id = session.get("user_id")
    if not user_id:
        return jsonify({"success": False, "message": "Authentication required"}), 401

    data = request.get_json() or {}
    current_password = data.get("current_password") or ""
    new_password = data.get("new_password") or ""
    confirm_password = data.get("confirm_password") or ""

    if len(new_password) < 6:
        return jsonify({"success": False, "message": "Password must have at least 6 characters"}), 400
    if confirm_password and new_password != confirm_password:
        return jsonify({"success": False, "message": "Passwords do not match"}), 400

    ok, msg, status = _update_user_password(user_id, current_password, new_password)
    return jsonify({"success": ok, "message": msg}), status


@app.route("/api/student/dashboard", methods=["GET"])
def api_student_dashboard():
    """API endpoint returning full student dashboard data."""
    student_id = session.get("user_id")
    if not student_id or session.get("role") != "student":
        return jsonify({"success": False, "message": "Student authentication required"}), 401

    db = get_connection()
    if not db:
        return jsonify({"success": True, "subjects": [], "message": "Database not configured."}), 200
    cursor = db.cursor(dictionary=True)

    # Load the student first so session stats can be scoped to their section —
    # a Section J class must never appear in a Section D student's dashboard.
    cursor.execute("SELECT user_id, name, email, roll_number, scholar_number, department, section FROM users WHERE user_id = %s", (student_id,))
    student_row = cursor.fetchone() or {}
    student_section = (student_row.get("section") or "A").strip().upper()

    query = """
    SELECT s.subject_id, s.subject_code, s.subject_name,
           COUNT(DISTINCT sess.session_id) as total_sessions,
           COUNT(DISTINCT a.log_id) as attended_sessions
    FROM subjects s
    LEFT JOIN sessions sess ON s.subject_id = sess.subject_id
         AND UPPER(TRIM(sess.section)) = %s
    LEFT JOIN attendance_logs a ON sess.session_id = a.session_id AND a.student_id = %s AND a.status = 'Present'
    GROUP BY s.subject_id, s.subject_code, s.subject_name
    ORDER BY s.subject_code ASC
    """
    cursor.execute(query, (student_section, student_id))
    stats = cursor.fetchall()

    total_all_sessions = 0
    total_all_attended = 0

    for s in stats:
        tot = s["total_sessions"] or 0
        att = s["attended_sessions"] or 0
        missed = max(0, tot - att)
        s["missed_sessions"] = missed
        s["percentage"] = round((att / tot * 100), 1) if tot > 0 else 100.0
        s["eligible"] = (s["percentage"] >= 75.0)
        total_all_sessions += tot
        total_all_attended += att

    overall_missed = max(0, total_all_sessions - total_all_attended)
    overall_percentage = round((total_all_attended / total_all_sessions * 100), 1) if total_all_sessions > 0 else 100.0
    overall_summary = {
        "total_sessions": total_all_sessions,
        "attended_sessions": total_all_attended,
        "missed_sessions": overall_missed,
        "percentage": overall_percentage,
        "eligible": overall_percentage >= 75.0
    }

    cursor.execute("""
        SELECT a.scanned_at, a.status, s.session_code, sub.subject_name, sub.subject_code
        FROM attendance_logs a
        JOIN sessions s ON a.session_id = s.session_id
        JOIN subjects sub ON s.subject_id = sub.subject_id
        WHERE a.student_id = %s
        ORDER BY a.scanned_at DESC LIMIT 10
    """, (student_id,))
    recent_logs = cursor.fetchall()
    for log in recent_logs:
        if log.get("scanned_at"):
            log["scanned_at_formatted"] = str(log["scanned_at"])

    cursor.close()
    db.close()

    student = {
        "user_id": student_id,
        "name": student_row.get("name", session.get("name", "Student")),
        "email": student_row.get("email", session.get("email", "")),
        "roll_number": student_row.get("roll_number", session.get("roll_number", "")),
        "scholar_number": student_row.get("scholar_number", session.get("scholar_number", "")),
        "department": student_row.get("department", "Computer Science & Engineering"),
        "section": student_row.get("section", "A"),
        "role": "student"
    }

    wifi_info = wifi_manager.get_network_summary()
    return jsonify({
        "success": True,
        "student": student,
        "stats": stats,
        "overall": overall_summary,
        "recent_logs": recent_logs,
        "wifi_info": wifi_info
    })


def _fetch_active_session_for_professor(db, prof_id):
    """Return unexpired active session metadata for a professor, or None."""
    if isinstance(db, _NullConnection):
        return None
    cursor = None
    try:
        cursor = db.cursor(dictionary=True)
        cursor.execute("""
            SELECT s.session_id, s.subject_id, s.section, s.session_code, s.token,
                   s.created_at, s.expires_at, s.status,
                   sub.subject_code, sub.subject_name,
                   u.professor_id_code
            FROM sessions s
            JOIN subjects sub ON s.subject_id = sub.subject_id
            JOIN users u ON s.professor_id = u.user_id
            WHERE s.professor_id = %s AND s.status = 'active'
            ORDER BY s.session_id DESC
            LIMIT 1
        """, (prof_id,))
        active = cursor.fetchone()
        if not active:
            return None
        now = utc_now()
        exp = parse_datetime(active.get("expires_at"))
        created = parse_datetime(active.get("created_at"))
        remaining = max(0, int((exp - now).total_seconds())) if exp else 0
        if remaining <= 0:
            cursor.execute("UPDATE sessions SET status = 'expired' WHERE session_id = %s", (active["session_id"],))
            db.commit()
            return None
        section = (active.get("section") or "A").strip().upper()
        prof_code = active.get("professor_id_code") or f"PROF-MANIT-{prof_id}"
        payload = {
            "session_id": active["session_id"],
            "session_code": active["session_code"],
            "token": active["token"],
            "subject_code": active["subject_code"],
            "subject_name": active["subject_name"],
            "section": section,
            "professor_id": prof_id,
            "professor_id_code": prof_code,
            "timestamp": created.isoformat() if created else now.isoformat(),
            "sig": sign_qr_payload(active["session_id"], active["session_code"], active["token"], section, prof_id),
        }
        return {
            "session_id": active["session_id"],
            "session_code": active["session_code"],
            "token": active["token"],
            "subject_id": active["subject_id"],
            "subject_code": active["subject_code"],
            "subject_name": active["subject_name"],
            "section": section,
            "professor_id_code": prof_code,
            "created_at": created.strftime("%Y-%m-%d %H:%M:%S") if created else "",
            "expires_at": exp.strftime("%Y-%m-%d %H:%M:%S") if exp else "",
            "ttl_seconds": remaining,
            "qr_image": create_qr_code_data_url(payload),
            "payload": payload,
        }
    except Exception as exc:
        current_app.logger.warning("Failed to load active session for prof %s: %s", prof_id, exc)
        try:
            db.rollback()
        except Exception:
            pass
        return None
    finally:
        if cursor is not None:
            cursor.close()


@app.route("/api/professor/active-session", methods=["GET"])
def api_professor_active_session():
    """Return the professor's current active unexpired session if one exists."""
    authorized, error = require_professor()
    if not authorized:
        return jsonify({"success": False, "message": error}), 401
    db = get_connection()
    if isinstance(db, _NullConnection):
        return jsonify({"success": True, "active_session": None}), 200
    try:
        active = _fetch_active_session_for_professor(db, session["user_id"])
        return jsonify({"success": True, "active_session": active})
    finally:
        db.close()


@app.route("/api/professor/dashboard", methods=["GET"])
def api_professor_dashboard():
    """API endpoint returning full professor dashboard data (section-scoped & cached)."""
    prof_id = session.get("user_id")
    if not prof_id or session.get("role") != "professor":
        return jsonify({"success": False, "message": "Professor authentication required"}), 401

    filter_section = request.args.get("section", "").strip().upper()
    cache_key = f"prof_dash:{prof_id}:{filter_section or 'ALL'}"
    cached = cache.cache_get(cache_key)

    db = get_connection()
    use_db = not isinstance(db, _NullConnection)
    try:
        if cached is None:
            prof_info = {}
            prof_code = f"PROF-MANIT-{prof_id}"
            subjects = []

            if use_db:
                cursor = None
                try:
                    cursor = db.cursor(dictionary=True)
                    cursor.execute("SELECT professor_id_code, name, department FROM users WHERE user_id = %s", (prof_id,))
                    prof_info = cursor.fetchone() or {}
                    prof_code = prof_info.get("professor_id_code") or prof_code
                    cursor.execute("SELECT * FROM subjects WHERE professor_id = %s ORDER BY subject_code ASC", (prof_id,))
                    subjects = cursor.fetchall() or []
                except Exception as exc:
                    current_app.logger.error("Dashboard subject query failed: %s", exc)
                    try:
                        db.rollback()
                    except Exception:
                        pass
                    subjects = []
                finally:
                    if cursor is not None:
                        cursor.close()

            if not subjects and current_app.config.get("ALLOW_JSON_FALLBACK"):
                subjects = subjects_store.list_subjects(prof_id)

            students_list = None
            if use_db:
                cursor = None
                try:
                    cursor = db.cursor(dictionary=True)
                    if filter_section:
                        cursor.execute("""
                            SELECT u.user_id, u.name, u.email, u.scholar_number, u.roll_number, u.department, u.section,
                                   0 as total_attended, 0 as total_held
                            FROM users u
                            WHERE u.role = 'student' AND UPPER(TRIM(u.section)) = %s
                            ORDER BY u.roll_number ASC
                        """, (filter_section,))
                    else:
                        cursor.execute("""
                            SELECT u.user_id, u.name, u.email, u.scholar_number, u.roll_number, u.department, u.section,
                                   0 as total_attended, 0 as total_held
                            FROM users u
                            WHERE u.role = 'student'
                            ORDER BY u.roll_number ASC
                        """)
                    students_list = cursor.fetchall() or []
                except Exception as exc:
                    current_app.logger.error("Dashboard student query failed: %s", exc)
                    try:
                        db.rollback()
                    except Exception:
                        pass
                    students_list = None
                finally:
                    if cursor is not None:
                        cursor.close()

            if students_list is None or (filter_section and not students_list and current_app.config.get("ALLOW_JSON_FALLBACK")):
                if current_app.config.get("ALLOW_JSON_FALLBACK"):
                    fallback_list = []
                    for s in student_store._load():
                        sec = str(s.get("section", "")).strip().upper()
                        if filter_section and sec != filter_section:
                            continue
                        fallback_list.append({
                            "user_id": s.get("scholar_number"),
                            "name": s.get("name"),
                            "email": s.get("email"),
                            "scholar_number": s.get("scholar_number"),
                            "roll_number": s.get("roll_number"),
                            "department": s.get("department"),
                            "section": sec,
                            "total_attended": 0,
                            "total_held": 0,
                            "percentage": 100.0,
                        })
                    if students_list is None or fallback_list:
                        students_list = fallback_list
                elif students_list is None:
                    students_list = []

            for s in (students_list or []):
                if not isinstance(s, dict):
                    continue
                if "percentage" not in s:
                    held = s.get("total_held", 0) or 0
                    att = s.get("total_attended", 0) or 0
                    s["percentage"] = round((att / held * 100), 1) if held > 0 else 100.0

            cached = {
                "professor_name": prof_info.get("name") or session.get("name"),
                "professor_id_code": prof_code,
                "available_sections": ["A", "B", "C", "D", "E", "F", "G", "H", "I", "J"],
                "subjects": subjects,
                "students_list": students_list,
            }
            cache.cache_set(cache_key, cached, ttl=current_app.config.get("CACHE_TTL_DASHBOARD", 30))

        active_session = _fetch_active_session_for_professor(db, prof_id) if use_db else None
    finally:
        if use_db:
            db.close()

    wifi_info = wifi_manager.get_network_summary()
    return jsonify({
        "success": True,
        **cached,
        "section_filter": filter_section or None,
        "active_session": active_session,
        "wifi_info": wifi_info,
    })


@app.route("/api/history", methods=["GET"])
def api_history():
    """API endpoint for past session records (Redis-backed cache, PostgreSQL primary)."""
    if session.get("role") != "professor" or not session.get("user_id"):
        return jsonify({"success": False, "message": "Professor authentication required"}), 403

    prof_id = session["user_id"]
    cache_key = f"history:{prof_id}"
    cached = cache.cache_get(cache_key)
    if cached is not None:
        return jsonify({"success": True, "cached": True, **cached}), 200

    db = get_connection()
    if isinstance(db, _NullConnection):
        return jsonify({"success": True, "sessions": [], "total_sessions": 0, "total_students": 0}), 200

    cursor = None
    try:
        cursor = db.cursor(dictionary=True)
        cursor.execute("""
            SELECT UPPER(TRIM(section)) as section, COUNT(*) as total
            FROM users
            WHERE role = 'student'
            GROUP BY UPPER(TRIM(section))
        """)
        section_counts = {
            (r["section"] or "A"): int(r["total"] or 0)
            for r in (cursor.fetchall() or [])
        }
        total_students = sum(section_counts.values())

        cursor.execute("""
            SELECT s.session_id, s.session_code, s.section, s.status, s.created_at, s.expires_at,
                   sub.subject_code, sub.subject_name, u.name as professor_name,
                   COUNT(a.log_id) as student_count
            FROM sessions s
            JOIN subjects sub ON s.subject_id = sub.subject_id
            JOIN users u ON s.professor_id = u.user_id
            LEFT JOIN attendance_logs a ON s.session_id = a.session_id
            WHERE s.professor_id = %s
            GROUP BY s.session_id, s.session_code, s.section, s.status, s.created_at, s.expires_at,
                     sub.subject_code, sub.subject_name, u.name
            ORDER BY s.created_at DESC
            LIMIT 500
        """, (prof_id,))
        sessions_list = cursor.fetchall() or []

        for s in sessions_list:
            sec = (s.get("section") or "A").strip().upper()
            s["section"] = sec
            created_dt = parse_datetime(s.get("created_at"))
            expires_dt = parse_datetime(s.get("expires_at"))
            s["created_at_str"] = created_dt.strftime("%Y-%m-%d %H:%M:%S UTC") if created_dt else str(s.get("created_at") or "")
            s["expires_at_str"] = expires_dt.strftime("%Y-%m-%d %H:%M:%S UTC") if expires_dt else str(s.get("expires_at") or "")
            sec_total = section_counts.get(sec, 0) or total_students or 1
            count = int(s.get("student_count", 0) or 0)
            s["section_student_count"] = sec_total
            s["rate"] = round((count / sec_total * 100), 1) if sec_total > 0 else 0

        payload = {
            "sessions": sessions_list,
            "total_sessions": len(sessions_list),
            "total_students": total_students,
        }
        cache.cache_set(cache_key, payload, ttl=current_app.config.get("CACHE_TTL_HISTORY", 15))
        return jsonify({"success": True, **payload})
    except Exception as exc:
        current_app.logger.exception("Failed loading session history: %s", exc)
        return jsonify({"success": False, "message": "Failed to load session history"}), 500
    finally:
        if cursor is not None:
            cursor.close()
        db.close()


@app.route("/api/mark-attendance-manual", methods=["POST"])
@limiter.limit("30/minute", key_func=get_user_rate_limit_key)
def api_mark_attendance_manual():
    """Manually mark a student Present for a session (late arrival / missed scan).

    Only the authenticated professor who owns the session may use it, and the
    roll number must belong to a registered student in that session's section.
    Wrong or malformed roll numbers are rejected with a clear message.
    """
    authorized, error = require_professor()
    if not authorized:
        return jsonify({"success": False, "message": error}), 401

    data = request.get_json() or {}
    session_id = data.get("session_id")
    roll_number = normalize_roll_number(data.get("roll_number"))

    if not session_id or not roll_number:
        return jsonify({"success": False, "message": "Session ID and roll number are required"}), 400

    # First line of defence against typos: roll numbers must match the MANIT
    # format (e.g. 26J001). This rejects obviously-wrong entries like "115".
    if not re.fullmatch(r"\d{2}[A-Z]\d+", roll_number):
        return jsonify({
            "success": False,
            "message": f"'{roll_number}' is not a valid roll number. Use the MANIT format, e.g. 26J001.",
        }), 400

    db = get_connection()
    if isinstance(db, _NullConnection):
        return jsonify({"success": False, "message": "Database unavailable"}), 503
    cursor = db.cursor(dictionary=True)
    try:
        cursor.execute(
            "SELECT session_id, professor_id, section FROM sessions WHERE session_id = %s",
            (session_id,),
        )
        sess = cursor.fetchone()
        if not sess:
            return jsonify({"success": False, "message": "Session not found"}), 404
        if sess["professor_id"] != session["user_id"]:
            return jsonify({"success": False, "message": "You are not authorized for this session"}), 403

        session_section = (sess.get("section") or "A").strip().upper()

        # The roll number must belong to a REGISTERED student (Neon is the only
        # source of truth); anything else is a wrong roll number.
        cursor.execute(
            "SELECT user_id, name, section FROM users WHERE UPPER(TRIM(roll_number)) = %s AND role = 'student'",
            (roll_number,),
        )
        student = cursor.fetchone()
        if not student:
            return jsonify({
                "success": False,
                "message": f"No registered student with roll number {roll_number}. Check the roll number and try again.",
            }), 404

        student_section = (student.get("section") or "A").strip().upper()
        if student_section != session_section:
            return jsonify({
                "success": False,
                "message": f"Roll number {roll_number} belongs to Section {student_section}, but this session is for Section {session_section}.",
            }), 403

        student_id = student["user_id"]
        now_utc = utc_now()
        cursor.execute(
            "SELECT log_id FROM attendance_logs WHERE session_id = %s AND student_id = %s",
            (session_id, student_id),
        )
        already_marked = cursor.fetchone() is not None

        cursor.execute("""
            INSERT INTO attendance_logs (session_id, student_id, section, scanned_at, status)
            VALUES (%s, %s, %s, %s, 'Present')
            ON CONFLICT (session_id, student_id) DO UPDATE SET status = 'Present'
        """, (session_id, student_id, session_section, now_utc.strftime("%Y-%m-%d %H:%M:%S")))
        db.commit()
        invalidate_history_cache(session["user_id"])
        invalidate_students_cache()
        audit_log(
            "manual_attendance_marked",
            session_id=session_id,
            student_id=student_id,
            roll_number=roll_number,
            professor_id=session["user_id"],
        )

        if already_marked:
            message = f"{student['name']} ({roll_number}) was already marked Present for this session."
        else:
            message = f"Attendance marked Present for {student['name']} ({roll_number})."
        return jsonify({
            "success": True,
            "message": message,
            "student": {"name": student["name"], "roll_number": roll_number},
        })
    except Exception as exc:
        db.rollback()
        current_app.logger.exception("Manual attendance mark failed: %s", exc)
        return jsonify({"success": False, "message": "Manual marking failed"}), 500
    finally:
        cursor.close()
        db.close()

@app.route("/api/generate-session", methods=["POST"])
@limiter.limit("20/minute", key_func=get_user_rate_limit_key)
def api_generate_session():
    """Professor generates dynamic 1-minute QR session persisted in PostgreSQL."""
    if session.get("role") != "professor" or not session.get("user_id"):
        return jsonify({"success": False, "message": "Professor login required"}), 403

    prof_id = session.get("user_id")
    prof_code = session.get("professor_id_code")
    if not prof_code:
        return jsonify({"success": False, "message": "Invalid professor account"}), 403

    data = request.get_json() or {}
    subject_id = data.get("subject_id")
    if not subject_id:
        return jsonify({"success": False, "message": "Subject is required"}), 400

    db = get_connection()
    if isinstance(db, _NullConnection):
        return jsonify({"success": False, "message": "Database unavailable. Cannot save session right now."}), 503

    cursor = db.cursor(dictionary=True)
    try:
        cursor.execute("""
            SELECT s.subject_id, s.subject_name, s.subject_code, s.section, u.name as professor_name, u.professor_id_code
            FROM subjects s
            JOIN users u ON s.professor_id = u.user_id
            WHERE s.subject_id = %s AND s.professor_id = %s AND u.role = 'professor'
        """, (subject_id, prof_id))
        subject = cursor.fetchone()

        if not subject:
            return jsonify({"success": False, "message": "Subject not found or unauthorized - you can only generate QR codes for your assigned subjects"}), 403

        section = (data.get("section") or subject.get("section") or "A").strip().upper()

        # Expire any previous active session for this subject and section to avoid overlap.
        cursor.execute(
            "UPDATE sessions SET status = 'expired' WHERE subject_id = %s AND UPPER(TRIM(section)) = %s AND status = 'active'",
            (subject_id, section),
        )

        professor_name = subject["professor_name"]
        prof_code = subject.get("professor_id_code") or f"PROF-MANIT-{prof_id}"
        session_code = generate_session_code(professor_name, subject_id, db=db)
        token = uuid.uuid4().hex

        created_at = utc_now()
        expires_at = created_at + timedelta(minutes=Config.QR_EXPIRY_MINUTES)

        cursor.execute("""
            INSERT INTO sessions (subject_id, professor_id, section, session_code, token, created_at, expires_at, status)
            VALUES (%s, %s, %s, %s, %s, %s, %s, 'active')
            RETURNING session_id
        """, (
            subject_id,
            prof_id,
            section,
            session_code,
            token,
            created_at.strftime("%Y-%m-%d %H:%M:%S"),
            expires_at.strftime("%Y-%m-%d %H:%M:%S"),
        ))
        inserted_session = cursor.fetchone()
        if not inserted_session:
            raise RuntimeError("PostgreSQL did not return the new attendance session ID")
        session_id = inserted_session["session_id"]
        db.commit()
    except Exception as exc:
        db.rollback()
        current_app.logger.exception("Failed generating attendance session: %s", exc)
        return jsonify({"success": False, "message": "Could not save attendance session"}), 500
    finally:
        cursor.close()
        db.close()

    invalidate_history_cache(prof_id)
    audit_log("session_created", session_id=session_id, professor_id=prof_id, subject_id=subject_id, section=section)

    payload = {
        "session_id": session_id,
        "session_code": session_code,
        "token": token,
        "subject_code": subject["subject_code"],
        "subject_name": subject["subject_name"],
        "section": section,
        "professor_id": prof_id,
        "professor_id_code": prof_code,
        "timestamp": created_at.isoformat() + "Z",
        "sig": sign_qr_payload(session_id, session_code, token, section, prof_id),
    }
    qr_data_url = create_qr_code_data_url(payload)

    return jsonify({
        "success": True,
        "session_id": session_id,
        "session_code": session_code,
        "token": token,
        "subject_name": subject["subject_name"],
        "subject_code": subject["subject_code"],
        "section": section,
        "professor_id_code": prof_code,
        "created_at": created_at.strftime("%Y-%m-%d %H:%M:%S UTC"),
        "expires_at": expires_at.strftime("%Y-%m-%d %H:%M:%S UTC"),
        "ttl_seconds": Config.QR_EXPIRY_MINUTES * 60,
        "qr_image": qr_data_url,
        "payload": payload,
    })


@app.route("/api/mark-attendance", methods=["POST"])
@limiter.limit("30/minute", key_func=get_user_rate_limit_key)
def api_mark_attendance():
    """Student marks attendance via scanned QR token or manual session code."""
    authorized, error = require_student()
    if not authorized:
        return jsonify({"success": False, "message": error}), 401

    student_id = session["user_id"]
    data = request.get_json() or {}
    token = data.get("token")
    session_id = data.get("session_id")
    session_code = (data.get("session_code") or "").strip().upper() or None
    qr_sig = data.get("sig")

    db = get_connection()
    if isinstance(db, _NullConnection):
        return jsonify({"success": False, "message": "Database unavailable. Please try again."}), 503

    cursor = db.cursor(dictionary=True)
    try:
        if session_id and token:
            cursor.execute("SELECT * FROM sessions WHERE session_id = %s AND token = %s", (session_id, token))
        elif session_code:
            cursor.execute(
                "SELECT * FROM sessions WHERE UPPER(session_code) = %s AND status = 'active' ORDER BY session_id DESC LIMIT 1",
                (session_code,),
            )
        elif token:
            cursor.execute("SELECT * FROM sessions WHERE token = %s", (token,))
        else:
            return jsonify({"success": False, "message": "Invalid scan payload. Token or Session Code missing."}), 400

        sess = cursor.fetchone()
        if not sess:
            return jsonify({"success": False, "message": "Invalid QR code or session does not exist."}), 404

        session_id = sess["session_id"]
        session_section = (sess.get("section") or "A").strip().upper()

        # Verify HMAC signature when supplied by a scanned QR payload
        if qr_sig:
            expected_sig = sign_qr_payload(
                session_id, sess["session_code"], sess["token"], session_section, sess["professor_id"]
            )
            if not hmac.compare_digest(str(qr_sig), expected_sig):
                return jsonify({"success": False, "message": "Invalid or tampered QR code signature."}), 403

        expires_at = parse_datetime(sess["expires_at"])
        current_time = utc_now()

        if not expires_at or current_time >= expires_at or sess["status"] != "active":
            cursor.execute("UPDATE sessions SET status = 'expired' WHERE session_id = %s", (session_id,))
            db.commit()
            return jsonify({
                "success": False,
                "expired": True,
                "message": "QR Code Expired! The 1-minute attendance window has closed.",
            }), 400

        # Prevent rapid duplicate attempts from the same student
        cursor.execute("""
            SELECT log_id FROM attendance_logs
            WHERE student_id = %s AND scanned_at >= %s
        """, (student_id, (current_time - timedelta(seconds=5)).strftime("%Y-%m-%d %H:%M:%S")))
        recent_attempts = cursor.fetchall()
        if len(recent_attempts) >= 3:
            return jsonify({
                "success": False,
                "message": "Too many attempts. Please wait before trying again.",
            }), 429

        cursor.execute(
            "SELECT name, roll_number, scholar_number, section, department FROM users WHERE user_id = %s",
            (student_id,),
        )
        student_info = cursor.fetchone()
        if not student_info:
            return jsonify({"success": False, "message": "Student profile not found."}), 404

        student_section = (student_info.get("section") or "A").strip().upper()
        if session_section and student_section and session_section != student_section:
            return jsonify({
                "success": False,
                "message": f"Section Mismatch: You are registered in Section {student_section}, but this attendance session is for Section {session_section}.",
            }), 403

        cursor.execute("""
            SELECT COUNT(*) as cnt FROM users
            WHERE user_id = %s AND role = 'student' AND UPPER(TRIM(section)) = %s
        """, (student_id, session_section))
        enrollment_check = cursor.fetchone()
        ec_val = (list(enrollment_check.values())[0] if isinstance(enrollment_check, dict) else (enrollment_check[0] if enrollment_check else 0)) if enrollment_check else 0
        if not enrollment_check or ec_val == 0:
            return jsonify({
                "success": False,
                "message": f"Enrollment verification failed: You are not enrolled in Section {session_section}.",
            }), 403

        cursor.execute(
            "SELECT * FROM attendance_logs WHERE session_id = %s AND student_id = %s",
            (session_id, student_id),
        )
        existing = cursor.fetchone()
        if existing:
            scanned_str = str(existing["scanned_at"])
            return jsonify({
                "success": False,
                "already_marked": True,
                "message": f"You have already marked attendance for this session at {scanned_str}.",
            }), 409

        try:
            cursor.execute("""
                INSERT INTO attendance_logs (session_id, student_id, section, scanned_at, status)
                VALUES (%s, %s, %s, %s, 'Present')
            """, (session_id, student_id, session_section, current_time.strftime("%Y-%m-%d %H:%M:%S")))
            db.commit()
        except PostgresIntegrityError:
            db.rollback()
            return jsonify({
                "success": False,
                "already_marked": True,
                "message": "You have already marked attendance for this session.",
            }), 409

        cursor.execute("""
            SELECT s.subject_code, s.subject_name
            FROM sessions sess
            JOIN subjects s ON sess.subject_id = s.subject_id
            WHERE sess.session_id = %s
        """, (session_id,))
        subj_info = cursor.fetchone() or {"subject_code": "", "subject_name": ""}

        invalidate_history_cache(sess["professor_id"])
        invalidate_students_cache()

        audit_log(
            "attendance_marked",
            session_id=session_id,
            student_id=student_id,
            section=session_section,
            professor_id=sess["professor_id"],
        )
        return jsonify({
            "success": True,
            "message": "Attendance Recorded Successfully!",
            "session_id": session_id,
            "session_code": sess["session_code"],
            "student_name": student_info["name"],
            "roll_number": student_info.get("roll_number") or student_info.get("scholar_number"),
            "section": session_section,
            "subject_code": subj_info["subject_code"],
            "subject_name": subj_info["subject_name"],
            "subject": f"{subj_info['subject_code']} - {subj_info['subject_name']}",
            "scanned_at": current_time.strftime("%d %b %Y, %I:%M:%S %p UTC"),
        })
    except Exception as exc:
        db.rollback()
        current_app.logger.exception("Error marking attendance: %s", exc)
        return jsonify({"success": False, "message": "Could not record attendance. Please try again."}), 500
    finally:
        cursor.close()
        db.close()


@app.route("/api/session-attendees/<int:session_id>")
@limiter.limit("60/minute", key_func=get_user_rate_limit_key)
def api_session_attendees(session_id):
    """
    Live real-time attendee feed for Professor screen:
    Returns ONLY students registered in the session's section with Present/Absent status.
    """
    authorized, error = require_professor()
    if not authorized:
        return jsonify({"success": False, "message": error}), 403

    db = get_connection()
    if isinstance(db, _NullConnection):
        return jsonify({"success": False, "message": "Database unavailable"}), 503

    cursor = db.cursor(dictionary=True)
    try:
        cursor.execute("SELECT * FROM sessions WHERE session_id = %s", (session_id,))
        sess = cursor.fetchone()
        if not sess:
            return jsonify({"success": False, "message": "Session not found"}), 404

        if sess.get("professor_id") != session.get("user_id"):
            return jsonify({"success": False, "message": "Unauthorized for this session"}), 403

        # Expiry evaluation in UTC
        current_time = utc_now()
        expires_at = parse_datetime(sess["expires_at"])
        seconds_remaining = max(0, int((expires_at - current_time).total_seconds())) if expires_at else 0
        is_expired = (seconds_remaining <= 0)

        if is_expired and sess["status"] == "active":
            cursor.execute("UPDATE sessions SET status = 'expired' WHERE session_id = %s", (session_id,))
            db.commit()

        # 1. Fetch all students who marked attendance (Present)
        cursor.execute("""
            SELECT a.student_id, a.scanned_at, a.status
            FROM attendance_logs a
            WHERE a.session_id = %s
        """, (session_id,))
        logged_rows = cursor.fetchall() or []
        present_dict = {row["student_id"]: row for row in logged_rows}

        # 1b. Fetch student page change / tab switch violations for this session
        violation_rows = []
        violation_dict = {}
        try:
            cursor.execute("""
                SELECT student_id, event_type, detected_at
                FROM page_change_logs
                WHERE session_id = %s
                ORDER BY detected_at ASC
            """, (session_id,))
            violation_rows = cursor.fetchall() or []
            for vr in violation_rows:
                sid = vr["student_id"]
                if sid not in violation_dict:
                    violation_dict[sid] = {
                        "count": 0,
                        "events": [],
                        "last_detected_at": vr["detected_at"],
                    }
                violation_dict[sid]["count"] += 1
                violation_dict[sid]["events"].append(vr["event_type"])
                violation_dict[sid]["last_detected_at"] = vr["detected_at"]
        except Exception as exc:
            current_app.logger.warning("Could not load violations for session %s: %s", session_id, exc)
            try:
                db.rollback()
            except Exception:
                pass

        session_section = (sess.get("section") or "A").strip().upper()

        # 2. Fetch registered students strictly in THIS section only
        cursor.execute("""
            SELECT user_id, name, roll_number, scholar_number, email, section, department
            FROM users
            WHERE role = 'student' AND UPPER(TRIM(section)) = %s
            ORDER BY roll_number ASC
        """, (session_section,))
        all_students = cursor.fetchall() or []

        # Dev-only fallback to JSON store when DB has no students seeded for this section
        if not all_students and current_app.config.get("ALLOW_JSON_FALLBACK"):
            for s in student_store._load():
                sec = str(s.get("section", "")).strip().upper()
                if sec != session_section:
                    continue
                all_students.append({
                    "user_id": s.get("scholar_number"),
                    "name": s.get("name"),
                    "roll_number": s.get("roll_number"),
                    "scholar_number": s.get("scholar_number"),
                    "email": s.get("email"),
                    "section": sec,
                    "department": s.get("department"),
                })

        students_result = []
        present_count = 0

        for s in all_students:
            uid = s["user_id"]
            v_info = violation_dict.get(uid)
            has_v = bool(v_info)
            v_count = v_info["count"] if v_info else 0
            last_v_at = str(v_info["last_detected_at"]) if v_info else None
            row_section = (s.get("section") or session_section).strip().upper()

            if uid in present_dict:
                present_count += 1
                log = present_dict[uid]
                scanned_dt = parse_datetime(log["scanned_at"])
                scanned_fmt = scanned_dt.strftime("%I:%M:%S %p UTC") if scanned_dt else str(log["scanned_at"])
                students_result.append({
                    "user_id": uid,
                    "name": s["name"],
                    "roll_number": s.get("roll_number") or (s.get("scholar_number") or "")[-3:],
                    "scholar_number": s.get("scholar_number") or "N/A",
                    "email": s["email"],
                    "section": row_section,
                    "is_present": True,
                    "status": "Present",
                    "scanned_at_formatted": scanned_fmt,
                    "has_violation": has_v,
                    "violation_count": v_count,
                    "last_violation_at": last_v_at,
                })
            else:
                students_result.append({
                    "user_id": uid,
                    "name": s["name"],
                    "roll_number": s.get("roll_number") or (s.get("scholar_number") or "")[-3:],
                    "scholar_number": s.get("scholar_number") or "N/A",
                    "email": s["email"],
                    "section": row_section,
                    "is_present": False,
                    "status": "Absent",
                    "scanned_at_formatted": "— Not Checked In —",
                    "has_violation": has_v,
                    "violation_count": v_count,
                    "last_violation_at": last_v_at,
                })

        # Sort so Present students appear at top, followed by Absent
        students_result.sort(key=lambda x: (not x["is_present"], str(x["roll_number"] or "")))

        total_registered = len(all_students)
        absent_count = total_registered - present_count
        attendance_pct = round((present_count / total_registered * 100), 1) if total_registered > 0 else 0.0

        return jsonify({
            "success": True,
            "session_id": session_id,
            "session_code": sess["session_code"],
            "section": session_section,
            "seconds_remaining": seconds_remaining,
            "is_expired": is_expired,
            "total_registered": total_registered,
            "present_count": present_count,
            "absent_count": absent_count,
            "attendance_percentage": attendance_pct,
            "violations_count": len(violation_rows),
            "flagged_students_count": len(violation_dict),
            "students": students_result,
            "server_time": current_time.isoformat() + "Z",
        })
    except Exception as exc:
        current_app.logger.exception("Error loading live attendees for session %s: %s", session_id, exc)
        return jsonify({"success": False, "message": "Failed to load session attendees"}), 500
    finally:
        cursor.close()
        db.close()


@app.route("/api/students-list")
def api_students_list():
    """Return roster of registered students with attendance stats (optionally filtered by section)."""
    if session.get("role") != "professor" or not session.get("user_id"):
        return jsonify({"success": False, "message": "Professor login required."}), 403

    filter_section = request.args.get("section", "").strip().upper()
    cache_key = f"students_list:{filter_section or 'ALL'}"
    cached = cache.cache_get(cache_key)
    if cached is not None:
        return jsonify({"success": True, "cached": True, "students": cached})

    db = get_connection()
    if isinstance(db, _NullConnection):
        return jsonify({"success": True, "students": []}), 200
    cursor = None
    try:
        cursor = db.cursor(dictionary=True)
        if filter_section:
            cursor.execute("""
                SELECT u.user_id, u.name, u.email, u.scholar_number, u.roll_number, u.department, u.section,
                       COUNT(DISTINCT a.log_id) as total_attended,
                       (SELECT COUNT(DISTINCT session_id) FROM sessions WHERE UPPER(TRIM(section)) = %s) as total_sessions
                FROM users u
                LEFT JOIN attendance_logs a ON u.user_id = a.student_id AND a.status = 'Present'
                WHERE u.role = 'student' AND UPPER(TRIM(u.section)) = %s
                GROUP BY u.user_id, u.name, u.email, u.scholar_number, u.roll_number, u.department, u.section
                ORDER BY u.roll_number ASC
            """, (filter_section, filter_section))
        else:
            cursor.execute("""
                SELECT u.user_id, u.name, u.email, u.scholar_number, u.roll_number, u.department, u.section,
                       COUNT(DISTINCT a.log_id) as total_attended,
                       (SELECT COUNT(DISTINCT session_id) FROM sessions) as total_sessions
                FROM users u
                LEFT JOIN attendance_logs a ON u.user_id = a.student_id AND a.status = 'Present'
                WHERE u.role = 'student'
                GROUP BY u.user_id, u.name, u.email, u.scholar_number, u.roll_number, u.department, u.section
                ORDER BY u.roll_number ASC
            """)
        students = cursor.fetchall() or []
    except Exception as exc:
        current_app.logger.exception("Failed fetching students list: %s", exc)
        return jsonify({"success": False, "message": "Failed to load students"}), 500
    finally:
        if cursor is not None:
            cursor.close()
        db.close()

    for s in students:
        if not isinstance(s, dict):
            continue
        held = s.get("total_sessions") or 0
        att = s.get("total_attended") or 0
        s["percentage"] = round((att / held * 100), 1) if held > 0 else 100.0
        s["eligible"] = (s["percentage"] >= 75.0)

    cache.cache_set(cache_key, students, ttl=current_app.config.get("CACHE_TTL_STUDENTS", 30))
    return jsonify({"success": True, "students": students})


@app.route("/api/professor-analytics")
def api_professor_analytics():
    """Return subject-level totals for professor analytics."""
    if session.get("role") != "professor" or not session.get("user_id"):
        return jsonify({"success": False, "message": "Professor login required"}), 403

    db = get_connection()
    cursor = db.cursor(dictionary=True)
    cursor.execute("""
        SELECT sub.subject_code, sub.subject_name,
               COUNT(DISTINCT sess.session_id) AS total_sessions,
               COUNT(a.log_id) AS total_checkins
        FROM subjects sub
        LEFT JOIN sessions sess ON sub.subject_id = sess.subject_id
        LEFT JOIN attendance_logs a ON sess.session_id = a.session_id
        WHERE sub.professor_id = %s
        GROUP BY sub.subject_id, sub.subject_code, sub.subject_name
        ORDER BY sub.subject_code
    """, (session["user_id"],))
    rows = cursor.fetchall()
    cursor.close()
    db.close()

    return jsonify({"success": True, "subjects": rows})


@app.route("/api/subjects", methods=["GET", "POST"])
def api_subjects():
    """Get or create subjects for the current professor."""
    if session.get("role") != "professor" or not session.get("user_id"):
        return jsonify({"success": False, "message": "Professor login required"}), 403

    prof_id = session["user_id"]
    cache_key = f"subjects:{prof_id}"

    if request.method == "GET":
        cached = cache.cache_get(cache_key)
        if cached is not None:
            return jsonify({"success": True, "cached": True, "subjects": cached})

        db = get_connection()
        use_db = not isinstance(db, _NullConnection)
        subjects = []
        if use_db:
            cursor = None
            try:
                cursor = db.cursor(dictionary=True)
                cursor.execute("""
                    SELECT subject_id, subject_code, subject_name, semester, section
                    FROM subjects
                    WHERE professor_id = %s
                    ORDER BY subject_code ASC
                """, (prof_id,))
                subjects = cursor.fetchall() or []
            except Exception as exc:
                current_app.logger.error("Subjects list query failed: %s", exc)
            finally:
                if cursor is not None:
                    cursor.close()
                db.close()
        if not subjects and current_app.config.get("ALLOW_JSON_FALLBACK"):
            subjects = subjects_store.list_subjects(prof_id)
        cache.cache_set(cache_key, subjects, ttl=current_app.config.get("CACHE_TTL_SUBJECTS", 60))
        return jsonify({"success": True, "subjects": subjects})

    # POST: Create new subject
    data = request.get_json() or {}
    subject_code = (data.get("subject_code") or "").strip().upper()
    subject_name = (data.get("subject_name") or "").strip()
    semester = data.get("semester", 5)
    section = (data.get("section") or "A").strip().upper()

    if not subject_code or not subject_name:
        return jsonify({"success": False, "message": "Subject code and name are required"}), 400

    db = get_connection()
    use_db = not isinstance(db, _NullConnection)
    if use_db:
        cursor = None
        try:
            cursor = db.cursor(dictionary=True)
            cursor.execute("""
                SELECT subject_id FROM subjects
                WHERE professor_id = %s AND subject_code = %s AND UPPER(TRIM(section)) = %s
            """, (prof_id, subject_code, section))
            if cursor.fetchone():
                return jsonify({"success": False, "message": f"Subject code {subject_code} with Section {section} already exists"}), 409
            cursor.execute("""
                INSERT INTO subjects (subject_code, subject_name, professor_id, semester, section)
                VALUES (%s, %s, %s, %s, %s)
                RETURNING subject_id
            """, (subject_code, subject_name, prof_id, semester, section))
            inserted = cursor.fetchone()
            db.commit()
            invalidate_subjects_cache(prof_id)
            return jsonify({
                "success": True,
                "message": "Subject created successfully",
                "subject": {
                    "subject_id": inserted["subject_id"] if inserted else None,
                    "subject_code": subject_code,
                    "subject_name": subject_name,
                    "semester": semester,
                    "section": section,
                },
            }), 201
        except Exception as exc:
            try:
                db.rollback()
            except Exception:
                pass
            current_app.logger.exception("Subject creation failed: %s", exc)
            if current_app.config.get("IS_PRODUCTION"):
                return jsonify({"success": False, "message": "Failed to create subject"}), 500
        finally:
            if cursor is not None:
                cursor.close()
            db.close()

    if not current_app.config.get("ALLOW_JSON_FALLBACK"):
        return jsonify({"success": False, "message": "Database unavailable"}), 503

    ok, msg = subjects_store.add_subject(prof_id, subject_code, subject_name, semester, section)
    if not ok:
        return jsonify({"success": False, "message": msg}), 409
    invalidate_subjects_cache(prof_id)
    return jsonify({"success": True, "message": "Subject created successfully"})


@app.route("/api/subjects/<int:subject_id>", methods=["DELETE"])
def api_delete_subject(subject_id):
    """Delete a subject (only if owned by current professor)."""
    if session.get("role") != "professor" or not session.get("user_id"):
        return jsonify({"success": False, "message": "Professor login required"}), 403

    prof_id = session["user_id"]
    db = get_connection()
    use_db = not isinstance(db, _NullConnection)

    if use_db:
        cursor = None
        try:
            cursor = db.cursor(dictionary=True)
            cursor.execute("""
                SELECT subject_id FROM subjects
                WHERE subject_id = %s AND professor_id = %s
            """, (subject_id, prof_id))
            if not cursor.fetchone():
                return jsonify({"success": False, "message": "Subject not found or unauthorized"}), 404
            cursor.execute("DELETE FROM subjects WHERE subject_id = %s", (subject_id,))
            db.commit()
            invalidate_subjects_cache(prof_id)
            invalidate_history_cache(prof_id)
            return jsonify({"success": True, "message": "Subject deleted successfully"})
        except Exception as exc:
            try:
                db.rollback()
            except Exception:
                pass
            current_app.logger.exception("Subject delete failed: %s", exc)
            if current_app.config.get("IS_PRODUCTION"):
                return jsonify({"success": False, "message": "Failed to delete subject"}), 500
        finally:
            if cursor is not None:
                cursor.close()
            db.close()

    if not current_app.config.get("ALLOW_JSON_FALLBACK"):
        return jsonify({"success": False, "message": "Database unavailable"}), 503

    if subjects_store.delete_subject(subject_id, prof_id):
        invalidate_subjects_cache(prof_id)
        return jsonify({"success": True, "message": "Subject deleted successfully"})
    return jsonify({"success": False, "message": "Subject not found or unauthorized"}), 404


@app.route("/api/wifi-config", methods=["GET", "POST"])
@limiter.limit("10/minute", key_func=get_user_rate_limit_key)
def api_wifi_config():
    """Read or update Wi-Fi configuration (SSID, password, IP/subnet)."""
    if request.method == "GET":
        return jsonify({"success": True, "config": wifi_manager.get_network_summary()})

    # Only professors can modify Wi-Fi settings
    if session.get("role") != "professor":
        return jsonify({"success": False, "message": "Unauthorized"}), 403

    data = request.get_json() or {}
    current = wifi_manager.load_wifi_config()

    if "wifi_ssid" in data:
        current["wifi_ssid"] = str(data["wifi_ssid"]).strip()
    if "wifi_password" in data:
        current["wifi_password"] = str(data["wifi_password"])
    if "allowed_ip_or_subnet" in data:
        try:
            current["allowed_ip_or_subnet"] = wifi_manager.normalize_allowed_network(
                data["allowed_ip_or_subnet"]
            )
        except ValueError as e:
            return jsonify({"success": False, "message": str(e)}), 400

    current["enforce_wifi_restriction"] = True

    saved = wifi_manager.save_wifi_config(current)
    if saved:
        cache.cache_delete("wifi_summary")
    return jsonify({
        "success": saved,
        "message": "Wi-Fi configuration updated successfully." if saved else "Failed to save config.",
        "config": wifi_manager.get_network_summary()
    })


_CSV_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def _csv_safe(value):
    """Neutralize spreadsheet formula injection in exported CSV cells.

    A student could register with a name like ``=cmd|...`` or ``+HYPERLINK(...)``
    which Excel/LibreOffice would execute when a professor opens the export.
    Prefixing dangerous leading characters with a single quote forces the
    cell to be treated as text.
    """
    text = "" if value is None else str(value)
    if text and text[0] in _CSV_FORMULA_PREFIXES:
        return "'" + text
    return text


@app.route("/api/export-attendance/<int:session_id>")
@limiter.limit("15/minute", key_func=get_user_rate_limit_key)
def export_attendance(session_id):
    """Download attendance log as CSV spreadsheet with Present and Absent status for selected section."""
    if session.get("role") != "professor" or not session.get("user_id"):
        return jsonify({"success": False, "message": "Professor login required."}), 403

    db = get_connection()
    if isinstance(db, _NullConnection):
        return jsonify({"success": False, "message": "Database unavailable"}), 503
    cursor = db.cursor(dictionary=True)
    try:
        cursor.execute("""
            SELECT s.session_code, s.section, s.professor_id, s.created_at, sub.subject_code, sub.subject_name,
                   u.name as prof_name, u.professor_id_code
            FROM sessions s
            JOIN subjects sub ON s.subject_id = sub.subject_id
            JOIN users u ON s.professor_id = u.user_id
            WHERE s.session_id = %s
        """, (session_id,))
        sess = cursor.fetchone()

        if not sess:
            return "Session not found", 404

        if sess.get("professor_id") != session.get("user_id"):
            return jsonify({"success": False, "message": "Unauthorized for this session"}), 403

        session_section = (sess.get("section") or "A").strip().upper()

        cursor.execute("""
            SELECT u.roll_number, u.scholar_number, u.name, u.email, u.section, a.scanned_at,
                   CASE WHEN a.log_id IS NOT NULL THEN 'Present' ELSE 'Absent' END as status
            FROM users u
            LEFT JOIN attendance_logs a ON u.user_id = a.student_id AND a.session_id = %s
            WHERE u.role = 'student' AND UPPER(TRIM(u.section)) = %s
            ORDER BY status DESC, u.roll_number ASC
        """, (session_id, session_section))
        rows = cursor.fetchall() or []
    finally:
        cursor.close()
        db.close()

    present_count = sum(1 for r in rows if r["status"] == "Present")
    absent_count = len(rows) - present_count
    turnout_pct = round((present_count / len(rows) * 100), 1) if rows else 0.0

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["MANIT Attendance System - Official Classroom Attendance Roster"])
    writer.writerow(["Subject", _csv_safe(f"{sess['subject_code']} - {sess['subject_name']}")])
    writer.writerow(["Section", session_section])
    writer.writerow(["Session Code", _csv_safe(sess["session_code"])])
    writer.writerow(["Date", str(sess["created_at"])])
    writer.writerow(["Faculty", _csv_safe(f"{sess['prof_name']} ({sess.get('professor_id_code') or 'N/A'})")])
    writer.writerow(["Present Count", present_count, "Absent Count", absent_count, "Turnout", f"{turnout_pct}%"])
    writer.writerow([])
    writer.writerow(["S.No.", "Roll Number", "Scholar Number", "Student Name", "Section", "Email", "Status", "Verified Scan Time"])

    for idx, r in enumerate(rows, 1):
        writer.writerow([
            idx,
            _csv_safe(r["roll_number"] or "N/A"),
            _csv_safe(r["scholar_number"] or "N/A"),
            _csv_safe(r["name"]),
            _csv_safe(r.get("section") or session_section),
            _csv_safe(r["email"]),
            _csv_safe(r["status"]),
            _csv_safe(str(r["scanned_at"])) if r.get("scanned_at") else "—",
        ])

    output.seek(0)
    filename = f"Attendance_{sess['session_code']}_{sess['subject_code']}_Sec{session_section}.csv"
    return Response(
        output.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": f"attachment; filename={filename}"}
    )


# -------------------------------------------------------------
# Attendance Integrity & Page-Change Detection APIs
# -------------------------------------------------------------
@app.route("/api/student/report-page-change", methods=["POST"])
@limiter.limit("30/minute", key_func=get_user_rate_limit_key)
def api_report_page_change():
    """
    Records student leaving / switching the attendance page WHILE an active QR session is running.
    """
    if session.get("role") != "student" or not session.get("user_id"):
        return jsonify({"success": False, "message": "Student login required"}), 401

    student_id = session.get("user_id")

    # Handle JSON or beacon/form-data
    data = {}
    if request.is_json:
        data = request.get_json(silent=True) or {}
    else:
        raw_data = request.get_data(as_text=True)
        if raw_data:
            try:
                data = json.loads(raw_data)
            except Exception:
                data = request.form.to_dict() or {}

    event_type = (data.get("event_type") or "tab_switched").strip()
    details = (data.get("details") or "").strip()[:255]

    db = get_connection()
    if not db:
        return jsonify({"success": False, "message": "Database unavailable."}), 503

    cursor = db.cursor(dictionary=True)
    try:
        # Check if an active QR session is currently running
        cursor.execute("""
            SELECT session_id, subject_id, session_code, expires_at, status
            FROM sessions
            WHERE status = 'active'
            ORDER BY session_id DESC
            LIMIT 1
        """)
        active_sess = cursor.fetchone()

        if not active_sess:
            return jsonify({
                "success": True,
                "recorded": False,
                "message": "No active QR session running."
            })

        now_dt = utc_now()
        expires_at = parse_datetime(active_sess["expires_at"])
        if expires_at and expires_at <= now_dt:
            cursor.execute("UPDATE sessions SET status = 'expired' WHERE session_id = %s", (active_sess["session_id"],))
            db.commit()
            return jsonify({
                "success": True,
                "recorded": False,
                "message": "QR session has already expired."
            })

        session_id = active_sess["session_id"]

        # Prevent duplicate log spam within 3 seconds for the same student & session
        recent_threshold = (now_dt - timedelta(seconds=3)).strftime("%Y-%m-%d %H:%M:%S")
        cursor.execute("""
            SELECT log_id FROM page_change_logs
            WHERE session_id = %s AND student_id = %s AND detected_at >= %s
            LIMIT 1
        """, (session_id, student_id, recent_threshold))
        recent = cursor.fetchone()

        if recent:
            return jsonify({
                "success": True,
                "recorded": True,
                "deduplicated": True,
                "session_id": session_id
            })

        now_str = now_dt.strftime("%Y-%m-%d %H:%M:%S")
        cursor.execute("""
            INSERT INTO page_change_logs (session_id, student_id, event_type, detected_at, details)
            VALUES (%s, %s, %s, %s, %s)
        """, (session_id, student_id, event_type, now_str, details))
        db.commit()

        return jsonify({
            "success": True,
            "recorded": True,
            "session_id": session_id,
            "session_code": active_sess["session_code"],
            "event_type": event_type,
            "detected_at": now_str
        })
    except Exception as e:
        db.rollback()
        current_app.logger.exception("Page change report failed: %s", e)
        return jsonify({"success": False, "message": "Server error"}), 500
    finally:
        cursor.close()
        db.close()


@app.route("/api/professor/page-violations", methods=["GET"])
def api_professor_page_violations():
    """
    Professor endpoint: Fetches student page-change violations during QR sessions.
    """
    if session.get("role") != "professor" or not session.get("user_id"):
        return jsonify({"success": False, "message": "Professor login required"}), 403

    prof_id = session.get("user_id")
    filter_session_id = request.args.get("session_id", type=int)

    db = get_connection()
    if not db:
        return jsonify({"success": False, "message": "Database connection failed"}), 503

    cursor = db.cursor(dictionary=True)
    try:
        # Check if an active session is currently running for this professor
        cursor.execute("""
            SELECT s.session_id, s.session_code, s.created_at, s.expires_at, s.status,
                   subj.subject_code, subj.subject_name
            FROM sessions s
            JOIN subjects subj ON s.subject_id = subj.subject_id
            WHERE subj.professor_id = %s AND s.status = 'active'
            ORDER BY s.session_id DESC
            LIMIT 1
        """, (prof_id,))
        active_sess = cursor.fetchone()

        active_session_info = None
        if active_sess:
            exp = parse_datetime(active_sess["expires_at"])
            remaining = max(0, int((exp - utc_now()).total_seconds())) if exp else 0
            if remaining <= 0:
                cursor.execute("UPDATE sessions SET status = 'expired' WHERE session_id = %s", (active_sess["session_id"],))
                db.commit()
            else:
                active_session_info = {
                    "session_id": active_sess["session_id"],
                    "session_code": active_sess["session_code"],
                    "subject_code": active_sess["subject_code"],
                    "subject_name": active_sess["subject_name"],
                    "remaining_seconds": remaining,
                    "expires_at": str(active_sess["expires_at"])
                }

        # Query violations
        query = """
            SELECT l.log_id, l.session_id, l.student_id, l.event_type, l.detected_at, l.details,
                   u.name as student_name, u.scholar_number, u.roll_number, u.department as student_department, u.email as student_email,
                   s.session_code, s.status as session_status,
                   subj.subject_code, subj.subject_name
            FROM page_change_logs l
            JOIN users u ON l.student_id = u.user_id
            JOIN sessions s ON l.session_id = s.session_id
            JOIN subjects subj ON s.subject_id = subj.subject_id
            WHERE subj.professor_id = %s
        """
        params = [prof_id]

        if filter_session_id:
            query += " AND l.session_id = %s"
            params.append(filter_session_id)

        query += " ORDER BY l.log_id DESC LIMIT 300"

        cursor.execute(query, tuple(params))
        rows = cursor.fetchall()

        formatted_violations = []
        flagged_student_ids = set()

        for r in rows:
            flagged_student_ids.add(r["student_id"])
            det_dt = parse_datetime(r["detected_at"])
            det_fmt = det_dt.strftime("%d %b %Y, %I:%M:%S %p") if det_dt else str(r["detected_at"])
            det_time_only = det_dt.strftime("%I:%M:%S %p") if det_dt else str(r["detected_at"])

            formatted_violations.append({
                "log_id": r["log_id"],
                "session_id": r["session_id"],
                "session_code": r["session_code"],
                "subject_code": r["subject_code"],
                "subject_name": r["subject_name"],
                "student_id": r["student_id"],
                "student_name": r["student_name"],
                "scholar_number": r["scholar_number"] or "N/A",
                "roll_number": r["roll_number"] or (r["scholar_number"] or "")[-3:],
                "student_department": r["student_department"] or "MANIT",
                "student_email": r["student_email"],
                "event_type": r["event_type"],
                "details": r["details"] or "",
                "detected_at": str(r["detected_at"]),
                "detected_at_formatted": det_fmt,
                "detected_time": det_time_only
            })

        cursor.close()
        db.close()

        return jsonify({
            "success": True,
            "active_session": active_session_info,
            "violations": formatted_violations,
            "total_violations": len(formatted_violations),
            "flagged_students_count": len(flagged_student_ids)
        })
    except Exception as e:
        cursor.close()
        db.close()
        return jsonify({"success": False, "message": f"Server error: {e}"}), 500


@app.route("/api/professor/clear-page-violations", methods=["POST"])
def api_clear_page_violations():
    """Professor clears violation history."""
    if session.get("role") != "professor" or not session.get("user_id"):
        return jsonify({"success": False, "message": "Professor login required"}), 403

    prof_id = session.get("user_id")
    data = request.get_json(silent=True) or {}
    target_session_id = data.get("session_id")

    db = get_connection()
    if not db:
        return jsonify({"success": False, "message": "Database error"}), 503

    cursor = db.cursor()
    try:
        if target_session_id:
            cursor.execute("""
                DELETE FROM page_change_logs
                WHERE session_id = %s AND session_id IN (
                    SELECT s.session_id FROM sessions s
                    JOIN subjects subj ON s.subject_id = subj.subject_id
                    WHERE subj.professor_id = %s
                )
            """, (target_session_id, prof_id))
        else:
            cursor.execute("""
                DELETE FROM page_change_logs
                WHERE session_id IN (
                    SELECT s.session_id FROM sessions s
                    JOIN subjects subj ON s.subject_id = subj.subject_id
                    WHERE subj.professor_id = %s
                )
            """, (prof_id,))
        db.commit()
        cursor.close()
        db.close()
        return jsonify({"success": True, "message": "Violation logs cleared successfully."})
    except Exception as e:
        db.rollback()
        cursor.close()
        db.close()
        return jsonify({"success": False, "message": f"Failed to clear logs: {e}"}), 500



if __name__ == "__main__":
    if not init_db():
        raise SystemExit("Database initialization failed.")
    app.run(host=Config.FLASK_HOST, port=Config.FLASK_PORT, debug=Config.DEBUG)
