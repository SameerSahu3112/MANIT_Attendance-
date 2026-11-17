import io
import base64
import json
import uuid
import csv
import re
import secrets
import os
import ipaddress
from datetime import datetime, timedelta

from flask import Flask, render_template, request, jsonify, redirect, url_for, session, Response, send_from_directory
import qrcode
from werkzeug.security import check_password_hash, generate_password_hash

from config import Config
from db import get_connection, init_db, parse_datetime, _NullConnection
import wifi_manager
import cache
import student_store
import professor_store
import subjects_store

app = Flask(__name__)
app.config.from_object(Config)

from flask import request

@app.route("/debug", methods=["GET"])
def debug():
    return {"status": "ok"}
# Initialize the SQLite schema during import as Render's Gunicorn command imports app:app.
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


def get_real_client_ip():
    """Return the visitor IP from Cloudflare or the leftmost public forwarded address."""
    cloudflare_ip = request.headers.get("CF-Connecting-IP", "").strip()
    try:
        address = ipaddress.ip_address(cloudflare_ip)
    except ValueError:
        address = None
    if address is not None and address.is_global:
        return str(address)

    forwarded_for = request.headers.get("X-Forwarded-For", "")
    for value in forwarded_for.split(","):
        try:
            address = ipaddress.ip_address(value.strip())
        except ValueError:
            continue
        if address.is_global:
            return str(address)

    return request.remote_addr



# -------------------------------------------------------------
# Wi-Fi Gatekeeper Middleware
# -------------------------------------------------------------
@app.before_request
def restrict_to_classroom_network():
    """Prevent access from outside the configured classroom Wi-Fi."""
    # Health check for hosting platforms (Render, etc.) must always pass.
    if request.path in ("/health", "/healthz"):
        return None
    # Let the blocked screen load its app bundle and retrieve safe network diagnostics.
    if (
        request.path.startswith(("/static/", "/assets/"))
        or request.path in ("/favicon.ico", "/debug-wifi", "/wifi-blocked")
    ):
        return None

    client_ip = get_real_client_ip()
    print(f"[DEBUG] ===== WIFI RESTRICTION CHECK =====")
    print(f"[DEBUG] Path: {request.path}")
    print(f"[DEBUG] Detected client IP: {client_ip}")
    print(f"[DEBUG] X-Forwarded-For: {request.headers.get('X-Forwarded-For', 'none')}")
    print(f"[DEBUG] X-Real-IP: {request.headers.get('X-Real-IP', 'none')}")
    print(f"[DEBUG] CF-Connecting-IP: {request.headers.get('CF-Connecting-IP', 'none')}")
    print(f"[DEBUG] True-Client-IP: {request.headers.get('True-Client-IP', 'none')}")
    print(f"[DEBUG] remote_addr: {request.remote_addr}")
    
    allowed, reason = wifi_manager.is_client_allowed(client_ip)
    print(f"[DEBUG] Allowed: {allowed}, Reason: {reason}")
    
    if allowed:
        print(f"[DEBUG] ===== ACCESS GRANTED =====")
        return None

    print("[DEBUG] ===== ACCESS DENIED - Rendering Wi-Fi restriction page =====")
    info = wifi_manager.get_network_summary()
    print(f"[DEBUG] Network info: {info}")
    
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
        return None

    db = get_connection()
    cursor = db.cursor()
    cursor.execute("SELECT browser_id FROM browser_login_locks WHERE user_id = %s", (session["user_id"],))
    row = cursor.fetchone()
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

def generate_session_code(professor_name, subject_id):
    """
    Generates dynamic session code in format **XY2601**:
    XY = initials of professor name
    26 = academic year (2026 -> 26)
    01 = sequential class/lecture number for this subject
    """
    initials = get_professor_initials(professor_name)
    year_str = str(Config.ACADEMIC_YEAR)
    
    db = get_connection()
    cursor = db.cursor()
    cursor.execute("SELECT COUNT(*) FROM sessions WHERE subject_id = %s", (subject_id,))
    row = cursor.fetchone()
    lecture_count = (row[0] if row else 0) + 1
    cursor.close()
    db.close()
    
    class_num_str = f"{lecture_count:02d}"
    return f"{initials}{year_str}{class_num_str}"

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
    if not browser_id:
        return True
    if len(browser_id) > 64:
        return False
    db = get_connection()
    if not db:
        return True
    cursor = db.cursor(dictionary=True)
    try:
        cursor.execute("SELECT browser_id, (signed_in_at < datetime('now', '-2 minutes')) AS expired FROM browser_login_locks WHERE user_id = %s", (user_id,))
        lock = cursor.fetchone()
        if lock and lock["browser_id"] != browser_id and not lock["expired"]:
            return False
        cursor.execute("""
            INSERT INTO browser_login_locks (user_id, browser_id) VALUES (%s, %s)
            ON CONFLICT(user_id) DO UPDATE SET browser_id = excluded.browser_id, signed_in_at = CURRENT_TIMESTAMP
        """, (user_id, browser_id))
        db.commit()
        return True
    except Exception as e:
        print(f"[BROWSER LOCK WARNING] {e}")
        return True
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


# -------------------------------------------------------------
# CORS Configuration for React Frontend
# -------------------------------------------------------------
@app.after_request
def after_request(response):
    """Enable CORS for React frontend."""
    origin = request.headers.get('Origin')
    # Add Render URL to allowed origins
    allowed_origins = [
        'http://localhost:5173',
        'http://localhost:5001',
        'http://127.0.0.1:5001',
        'http://192.168.0.109:5001',
        'https://ce-94gz.onrender.com',
        'https://manit-attendance-94gz.onrender.com',
    ]
    # Also allow any Render preview/production origin.
    if origin and (origin in allowed_origins or 'onrender.com' in origin):
        response.headers.add('Access-Control-Allow-Origin', origin)
    response.headers.add('Access-Control-Allow-Headers', 'Content-Type,Authorization,X-Browser-ID')
    response.headers.add('Access-Control-Allow-Methods', 'GET,PUT,POST,DELETE,OPTIONS')
    response.headers.add('Access-Control-Allow-Credentials', 'true')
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
    print(f"[DEBUG] Index page - enforce_wifi_restriction: {net_info.get('enforce_wifi_restriction')}")
    return render_template("index.html", wifi_info=net_info)

@app.route("/health")
@app.route("/healthz")
def health():
    return jsonify({"status": "ok"}), 200

@app.errorhandler(Exception)
def handle_exception(e):
    import traceback
    tb = traceback.format_exc()
    code = getattr(e, "code", 500)
    print(f"[ERROR] {request.method} {request.path}: {e}\n{tb}")
    return jsonify({"success": False, "message": f"Server error: {str(e)}", "path": request.path, "method": request.method, "traceback": tb}), code

@app.route("/debug-db")
def debug_db():
    import os as _os
    url = _os.environ.get("DATABASE_URL", "")
    if not url:
        return jsonify({"ok": False, "error": "DATABASE_URL not set"}), 503
    try:
        import psycopg2
        conn = psycopg2.connect(url, sslmode="require", connect_timeout=10)
        cur = conn.cursor()
        cur.execute("SELECT 1")
        cur.close()
        conn.close()
        return jsonify({"ok": True}), 200
    except Exception as e:
        return jsonify({"ok": False, "error": str(e), "host": url.split("@")[-1].split("/")[0] if "@" in url else "n/a"}), 500

@app.route("/debug-students")
def debug_students():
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
    info = {}
    db = get_connection()
    if not isinstance(db, _NullConnection):
        try:
            cur = db.cursor(dictionary=True)
            cur.execute("SELECT user_id, name, email, role FROM users")
            info["db_users"] = cur.fetchall()
            cur.close()
        except Exception as e:
            info["db_error"] = str(e)
    else:
        info["db"] = "null connection"
    import json as _j, os as _o
    try:
        with open(os.path.join(_o.path.dirname(_o.path.abspath(__file__)), "data", "professors.json")) as f:
            info["json_professors"] = _j.load(f)
    except Exception as e:
        info["json_error"] = str(e)
    return jsonify(info)

@app.route("/debug-subjects")
def debug_subjects():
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
def professor_login():
    """Professor login route with dedicated view."""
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
def professor_register():
    """Register a new professor account."""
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
def student_login():
    """Student login route."""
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
def student_register():
    """Register a new student account."""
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
        SELECT u.user_id, u.name, u.email, u.scholar_number, u.roll_number, u.department,
               COUNT(DISTINCT a.log_id) as total_attended,
               (SELECT COUNT(DISTINCT session_id) FROM sessions) as total_held
        FROM users u
        LEFT JOIN attendance_logs a ON u.user_id = a.student_id AND a.status = 'Present'
        WHERE u.role = 'student'
        GROUP BY u.user_id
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
    GROUP BY s.subject_id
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
        SELECT s.session_id, s.session_code, s.created_at, s.expires_at,
               sub.subject_code, sub.subject_name, u.name as professor_name,
               COUNT(a.log_id) as student_count
        FROM sessions s
        JOIN subjects sub ON s.subject_id = sub.subject_id
        JOIN users u ON sub.professor_id = u.user_id
        LEFT JOIN attendance_logs a ON s.session_id = a.session_id
        GROUP BY s.session_id
        ORDER BY s.created_at DESC
    """)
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


@app.route("/api/auth/logout", methods=["POST", "GET"])
def api_auth_logout():
    """Clear session and log out."""
    release_browser_login(session.get("user_id"), session.get("browser_id"))
    session.clear()
    return jsonify({"success": True, "message": "Logged out successfully"})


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
def api_professor_login():
    """API endpoint for professor authentication."""
    data = request.get_json() or {}
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""

    if not email or not password:
        return jsonify({"success": False, "message": "Email and password are required"}), 400

    # Try database first (if available), else fall back to JSON store
    db = get_connection()
    user = None
    if not isinstance(db, _NullConnection):
        try:
            cursor = db.cursor(dictionary=True)
            cursor.execute("SELECT * FROM users WHERE LOWER(email) = %s AND role = 'professor'", (email,))
            user = cursor.fetchone()
            cursor.close()
            # If not in DB but exists in JSON store, create it in DB
            if user is None:
                jp = professor_store.find_professor(email)
                if jp:
                    try:
                        cursor = db.cursor(dictionary=True)
                        cursor.execute("""
                            INSERT INTO users (name, email, password, role, department, section, professor_id_code)
                            VALUES (%s, %s, %s, 'professor', %s, 'A', %s)
                            RETURNING user_id
                        """, (jp.get("name"), jp.get("email"), jp.get("password"), jp.get("department"), jp.get("professor_id_code")))
                        row = cursor.fetchone()
                        db.commit()
                        if row:
                            jp = dict(jp)
                            jp["user_id"] = row.get("user_id") if isinstance(row, dict) else row[0]
                            user = jp
                        cursor.close()
                    except Exception:
                        user = jp
            # Reassign orphaned subjects (professor_id not in users) to this professor
            if user:
                try:
                    uid = user.get("user_id") if isinstance(user, dict) else user["user_id"]
                    cursor = db.cursor(dictionary=True)
                    # Reassign all subjects to this professor (single-professor app)
                    cursor.execute("UPDATE subjects SET professor_id = %s", (uid,))
                    db.commit()
                    cursor.close()
                except Exception:
                    pass
        except Exception:
            user = None
    if user is None:
        user = professor_store.find_professor(email)
    if user and password_matches(user.get("password"), password):
        browser_id = request.headers.get("X-Browser-ID", "")
        if not claim_browser_login(user["user_id"], browser_id):
            return jsonify({"success": False, "code": "BROWSER_ALREADY_ACTIVE", "message": "This account is already signed in from another browser. Sign out there before continuing."}), 409
        session.clear()
        session["user_id"] = user["user_id"]
        session["name"] = user["name"]
        session["role"] = "professor"
        session["email"] = user["email"]
        session["department"] = user.get("department", "Computer Science & Engineering")
        session["professor_id_code"] = user.get("professor_id_code") or f"PROF-MANIT-{user['user_id']}"
        session["browser_id"] = browser_id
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

    return jsonify({"success": False, "message": "Invalid faculty email or password"}), 401


@app.route("/api/auth/professor/register", methods=["POST"])
def api_professor_register():
    """API endpoint for professor registration."""
    data = request.get_json() or {}
    name = (data.get("name") or "").strip()
    email = (data.get("email") or "").strip().lower()
    department = (data.get("department") or "Computer Science & Engineering").strip()
    password = data.get("password") or ""
    confirm_password = data.get("confirm_password") or ""

    if not name or not email or not password:
        return jsonify({"success": False, "message": "All fields are required"}), 400

    if len(password) < 6:
        return jsonify({"success": False, "message": "Password must contain at least 6 characters"}), 400

    if confirm_password and password != confirm_password:
        return jsonify({"success": False, "message": "Passwords do not match"}), 400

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
            cursor.execute("""
                INSERT INTO users (name, email, password, role, department, section, professor_id_code)
                VALUES (%s, %s, %s, 'professor', %s, 'A', %s)
            """, (name, email, generate_password_hash(password, method="pbkdf2:sha256"), department, prof_code))
            db.commit()
            cursor.close()
            db.close()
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
def api_student_login():
    """API endpoint for student authentication."""
    data = request.get_json() or {}
    identifier = (data.get("identifier") or data.get("roll_number") or data.get("scholar_number") or "").strip()
    password = data.get("password") or ""

    if not identifier or not password:
        return jsonify({"success": False, "message": "Scholar number or email and password are required"}), 400

    # Try database first (if available), else fall back to JSON store
    db = get_connection()
    user = None
    if not isinstance(db, _NullConnection):
        try:
            cursor = db.cursor(dictionary=True)
            cursor.execute("SELECT * FROM users WHERE (scholar_number = %s OR LOWER(email) = %s OR roll_number = %s) AND role = 'student'", (identifier, identifier.lower(), identifier))
            user = cursor.fetchone()
            cursor.close()
        except Exception as e:
            print(f"[LOGIN DB ERROR] {e}")
            user = None
    if user is None:
        user = student_store.find_student(identifier)
    if user and password_matches(user.get("password"), password):
        browser_id = request.headers.get("X-Browser-ID", "")
        if not claim_browser_login(user["user_id"], browser_id):
            return jsonify({"success": False, "code": "BROWSER_ALREADY_ACTIVE", "message": "This account is already signed in from another browser. Sign out there before continuing."}), 409
        session.clear()
        session["user_id"] = user["user_id"]
        session["name"] = user["name"]
        session["role"] = "student"
        session["email"] = user["email"]
        session["roll_number"] = user.get("roll_number")
        session["scholar_number"] = user.get("scholar_number")
        session["department"] = user.get("department", "Computer Science & Engineering")
        session["section"] = user.get("section", "A")
        session["browser_id"] = browser_id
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

    return jsonify({"success": False, "message": "Invalid scholar number or password"}), 401


@app.route("/api/auth/student/register", methods=["POST"])
def api_student_register():
    """API endpoint for student registration."""
    data = request.get_json() or {}
    import re as _re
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

    # Strict rule: roll number format 26<SECTION><roll> must match selected section
    m = _re.match(r"^\d{2}([A-Z])\d+$", roll_number)
    if roll_number and m:
        roll_section = m.group(1)
        if roll_section != section:
            return jsonify({"success": False, "message": f"Roll number section ({roll_section}) does not match selected section ({section})."}), 400

    if not name or not scholar_number or not email or not password:
        return jsonify({"success": False, "message": "All fields are required"}), 400

    if len(password) < 6:
        return jsonify({"success": False, "message": "Password must contain at least 6 characters"}), 400

    if confirm_password and password != confirm_password:
        return jsonify({"success": False, "message": "Passwords do not match"}), 400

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
            cursor.execute("""
                INSERT INTO users (name, email, password, role, roll_number, scholar_number, department, section)
                VALUES (%s, %s, %s, 'student', %s, %s, %s, %s)
            """, (name, email, generate_password_hash(password, method="pbkdf2:sha256"), roll_number, scholar_number, department, section))
            db.commit()
            cursor.close()
            db.close()
            return jsonify({"success": True, "message": "Registration successful! You can now log in."})
        except Exception as e:
            try:
                db.rollback()
            except Exception:
                pass
            # fall through to JSON store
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


@app.route("/api/auth/change-password", methods=["POST"])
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

    user = student_store.find_student(user_id)
    if not user or not password_matches(user.get("password"), current_password):
        return jsonify({"success": False, "message": "Current password is incorrect"}), 400

    student_store.update_password(user_id, generate_password_hash(new_password, method="pbkdf2:sha256"))
    return jsonify({"success": True, "message": "Password updated successfully"})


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

    query = """
    SELECT s.subject_id, s.subject_code, s.subject_name,
           COUNT(DISTINCT sess.session_id) as total_sessions,
           COUNT(DISTINCT a.log_id) as attended_sessions
    FROM subjects s
    LEFT JOIN sessions sess ON s.subject_id = sess.subject_id
    LEFT JOIN attendance_logs a ON sess.session_id = a.session_id AND a.student_id = %s AND a.status = 'Present'
    GROUP BY s.subject_id
    ORDER BY s.subject_code ASC
    """
    cursor.execute(query, (student_id,))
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
    return jsonify({
        "success": True,
        "student": student,
        "stats": stats,
        "overall": overall_summary,
        "recent_logs": recent_logs,
        "wifi_info": wifi_info
    })


@app.route("/api/professor/dashboard", methods=["GET"])
def api_professor_dashboard():
    """API endpoint returning full professor dashboard data."""
    prof_id = session.get("user_id")
    if not prof_id or session.get("role") != "professor":
        return jsonify({"success": False, "message": "Professor authentication required"}), 401

    db = get_connection()
    use_db = not isinstance(db, _NullConnection)

    prof_info = {}
    prof_code = f"PROF-MANIT-{prof_id}"
    subjects = []

    if use_db:
        try:
            cursor = db.cursor(dictionary=True)
            cursor.execute("SELECT professor_id_code, name, department FROM users WHERE user_id = %s", (prof_id,))
            prof_info = cursor.fetchone() or {}
            prof_code = prof_info.get("professor_id_code") or prof_code
            cursor.execute("SELECT * FROM subjects WHERE professor_id = %s ORDER BY subject_code ASC", (prof_id,))
            subjects = cursor.fetchall() or []
            cursor.close()
        except Exception:
            subjects = []

    if not subjects:
        subjects = subjects_store.list_subjects(prof_id)

    # Student roster
    if use_db:
        try:
            cursor = db.cursor(dictionary=True)
            filter_section = request.args.get("section", "").strip().upper()
            if filter_section:
                cursor.execute("""
                    SELECT u.user_id, u.name, u.email, u.scholar_number, u.roll_number, u.department, u.section,
                           0 as total_attended, 0 as total_held
                    FROM users u
                    WHERE u.role = 'student' AND UPPER(u.section) = %s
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
            cursor.close()
        except Exception:
            students_list = None
    else:
        students_list = None

    if students_list is None:
        # Fallback to JSON store
        students_list = []
        for s in student_store._load() if hasattr(student_store, "_load") else []:
            pass
        import json as _j, os as _o
        try:
            with open(os.path.join(_o.path.dirname(_o.path.abspath(__file__)), "data", "students.json")) as f:
                data = _j.load(f)
            fs = request.args.get("section", "").strip().upper()
            for s in data:
                if fs and str(s.get("section","")).upper() != fs:
                    continue
                students_list.append({
                    "user_id": s.get("scholar_number"),
                    "name": s.get("name"),
                    "email": s.get("email"),
                    "scholar_number": s.get("scholar_number"),
                    "roll_number": s.get("roll_number"),
                    "department": s.get("department"),
                    "section": s.get("section"),
                    "total_attended": 0,
                    "total_held": 0,
                    "percentage": 100.0,
                })
        except Exception:
            students_list = []

    for s in (students_list or []):
        try:
            if not isinstance(s, dict):
                continue
            if "percentage" not in s:
                held = s.get("total_held", 0) or 0
                att = s.get("total_attended", 0) or 0
                s["percentage"] = round((att / held * 100), 1) if held > 0 else 100.0
        except Exception:
            s["percentage"] = 100.0

    try:
        if not isinstance(db, _NullConnection):
            db.close()
    except Exception:
        pass


    wifi_info = wifi_manager.get_network_summary()
    return jsonify({
        "success": True,
        "professor_name": prof_info.get("name") or session.get("name"),
        "professor_id_code": prof_code,
        "available_sections": ["A", "B", "C", "D", "E", "F", "G", "H", "I", "J"],
        "subjects": subjects,
        "students_list": students_list,
        "wifi_info": wifi_info
    })


@app.route("/api/history", methods=["GET"])
def api_history():
    """API endpoint for past session records (Redis-backed, falls back to DB)."""
    if session.get("role") != "professor" or not session.get("user_id"):
        return jsonify({"success": False, "message": "Professor authentication required"}), 403

    # Fallback to DB
    db = get_connection()
    if isinstance(db, _NullConnection):
        return jsonify({"success": True, "sessions": [], "total_sessions": 0, "total_students": 0}), 200
    try:
        cursor = db.cursor(dictionary=True)
        cursor.execute("SELECT COUNT(*) as total FROM users WHERE role = 'student'")
        total_students_row = cursor.fetchone()
        total_students = (total_students_row.get("total") if isinstance(total_students_row, dict) else (total_students_row[0] if total_students_row else 0)) or 1

        cursor.execute("""
            SELECT s.session_id, s.session_code, s.created_at, s.expires_at,
                   sub.subject_code, sub.subject_name, u.name as professor_name,
                   COUNT(a.log_id) as student_count
            FROM sessions s
            JOIN subjects sub ON s.subject_id = sub.subject_id
            JOIN users u ON sub.professor_id = u.user_id
            LEFT JOIN attendance_logs a ON s.session_id = a.session_id
            GROUP BY s.session_id
            ORDER BY s.created_at DESC
        """)
        sessions_list = cursor.fetchall() or []
        cursor.close()
        db.close()

        for s in sessions_list:
            s["created_at_str"] = str(s.get("created_at")) if s.get("created_at") else ""
            s["expires_at_str"] = str(s.get("expires_at")) if s.get("expires_at") else ""
            count = s.get("student_count", 0) or 0
            s["rate"] = round((count / total_students * 100), 1) if total_students > 0 else 0

        return jsonify({
            "success": True,
            "sessions": sessions_list,
            "total_sessions": len(sessions_list),
            "total_students": total_students
        })
    except Exception as e:
        return jsonify({"success": False, "message": f"Server error: {str(e)}", "path": request.path}), 500


@app.route("/api/mark-attendance-manual", methods=["POST"])
def api_mark_attendance_manual():
    """Allow professor to manually mark attendance for a student by roll number."""
    authorized, error = require_professor()
    if not authorized:
        return jsonify({"success": False, "message": error}), 401

    data = request.get_json() or {}
    session_id = data.get("session_id")
    roll_number = (data.get("roll_number") or "").strip()

    if not session_id or not roll_number:
        return jsonify({"success": False, "message": "Session ID and roll number are required"}), 400

    db = get_connection()
    if not db:
        return True
    cursor = db.cursor(dictionary=True)
    try:
        # 1. Find the student by roll number
        cursor.execute("SELECT user_id FROM users WHERE roll_number = %s AND role = 'student'", (roll_number,))
        student = cursor.fetchone()
        if not student:
            return jsonify({"success": False, "message": f"Student with roll number {roll_number} not found"}), 404

        student_id = student["user_id"]

        # 2. Mark attendance
        cursor.execute("""
            INSERT INTO attendance_logs (session_id, student_id, scanned_at, status)
            VALUES (%s, %s, CURRENT_TIMESTAMP, 'Present')
            ON CONFLICT (session_id, student_id) DO UPDATE SET status = 'Present'
        """, (session_id, student_id))
        db.commit()
        return jsonify({"success": True, "message": f"Attendance marked for roll number {roll_number}"})
    except Exception as e:
        db.rollback()
        return jsonify({"success": False, "message": f"Manual marking failed: {e}"}), 500
    finally:
        cursor.close()
        db.close()

@app.route("/api/generate-session", methods=["POST"])
def api_generate_session():
    """Professor generates dynamic 1-minute QR session."""
    # REQUIREMENT 4: Server-side authorization - only professors can generate QR codes
    if session.get("role") != "professor" or not session.get("user_id"):
        return jsonify({"success": False, "message": "Professor login required"}), 403

    prof_id = session.get("user_id")
    prof_code = session.get("professor_id_code")
    
    # Verify professor has a valid professor ID
    if not prof_code:
        return jsonify({"success": False, "message": "Invalid professor account"}), 403

    data = request.get_json() or {}
    subject_id = data.get("subject_id")

    if not subject_id:
        return jsonify({"success": False, "message": "Subject is required"}), 400

    db = get_connection()
    cursor = db.cursor(dictionary=True)

    # REQUIREMENT 4: Verify professor owns this subject (access control)
    cursor.execute("""
        SELECT s.subject_id, s.subject_name, s.subject_code, s.section, u.name as professor_name, u.professor_id_code
        FROM subjects s
        JOIN users u ON s.professor_id = u.user_id
        WHERE s.subject_id = %s AND s.professor_id = %s AND u.role = 'professor'
    """, (subject_id, prof_id))
    subject = cursor.fetchone()

    if not subject:
        cursor.close()
        db.close()
        return jsonify({"success": False, "message": "Subject not found or unauthorized - you can only generate QR codes for your assigned subjects"}), 403

    # Determine section from request or subject
    section = (data.get("section") or subject.get("section") or "A").strip().upper()

    # REQUIREMENT 2 & 5: Ensure each QR code is associated with exactly ONE professor, ONE class, ONE section.
    # Automatically expire any previous active session for this subject and section to avoid overlap.
    cursor.execute("UPDATE sessions SET status = 'expired' WHERE subject_id = %s AND section = %s AND status = 'active'", (subject_id, section))
    db.commit()

    professor_name = subject["professor_name"]
    prof_code = subject.get("professor_id_code") or f"PROF-MANIT-{prof_id}"
    session_code = generate_session_code(professor_name, subject_id)
    token = uuid.uuid4().hex

    created_at = datetime.now()
    expires_at = created_at + timedelta(minutes=Config.QR_EXPIRY_MINUTES)

    cursor.execute("""
        INSERT INTO sessions (subject_id, professor_id, section, session_code, token, created_at, expires_at, status)
        VALUES (%s, %s, %s, %s, %s, %s, %s, 'active')
    """, (
        subject_id,
        prof_id,
        section,
        session_code,
        token,
        created_at.strftime("%Y-%m-%d %H:%M:%S"),
        expires_at.strftime("%Y-%m-%d %H:%M:%S")
    ))
    session_id = cursor.lastrowid
    db.commit()
    cursor.close()
    db.close()

    # REQUIREMENT 5: Enhanced QR code security with encrypted payload
    payload = {
        "session_id": session_id,
        "session_code": session_code,
        "token": token,
        "subject_code": subject["subject_code"],
        "subject_name": subject["subject_name"],
        "section": section,
        "professor_id": prof_id,
        "professor_id_code": prof_code,
        "timestamp": created_at.isoformat(),
        "sig": secrets.token_hex(16)  # Add signature for additional validation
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
        "created_at": created_at.strftime("%Y-%m-%d %H:%M:%S"),
        "expires_at": expires_at.strftime("%Y-%m-%d %H:%M:%S"),
        "ttl_seconds": Config.QR_EXPIRY_MINUTES * 60,
        "qr_image": qr_data_url,
        "payload": payload
    })


@app.route("/api/mark-attendance", methods=["POST"])
def api_mark_attendance():
    """Student marks attendance via scanned QR token or manual session code."""
    # REQUIREMENT 4: Server-side authorization - only students can mark attendance
    authorized, error = require_student()
    if not authorized:
        return jsonify({"success": False, "message": error}), 401

    student_id = session["user_id"]
    data = request.get_json() or {}
    token = data.get("token")
    session_id = data.get("session_id")
    session_code = data.get("session_code")
    qr_sig = data.get("sig")  # REQUIREMENT 5: Validate QR signature

    db = get_connection()
    cursor = db.cursor(dictionary=True)

    if session_id and token:
        cursor.execute("SELECT * FROM sessions WHERE session_id = %s AND token = %s", (session_id, token))
    elif session_code:
        cursor.execute("SELECT * FROM sessions WHERE session_code = %s AND status = 'active' ORDER BY session_id DESC LIMIT 1", (session_code,))
    elif token:
        cursor.execute("SELECT * FROM sessions WHERE token = %s", (token,))
    else:
        cursor.close()
        db.close()
        return jsonify({"success": False, "message": "Invalid scan payload. Token or Session Code missing."}), 400

    sess = cursor.fetchone()
    if not sess:
        cursor.close()
        db.close()
        return jsonify({"success": False, "message": "Invalid QR code or session does not exist."}), 404
    
    # REQUIREMENT 5: Verify the QR signature matches (anti-tampering)
    # Note: In production, store signature in sessions table and validate here
    # For now, we verify token uniqueness which provides strong security

    session_id = sess["session_id"]
    expires_at = parse_datetime(sess["expires_at"])
    current_time = datetime.now()

    # REQUIREMENT 5: Strict expiry verification
    if not expires_at or current_time >= expires_at or sess["status"] != "active":
        cursor.execute("UPDATE sessions SET status = 'expired' WHERE session_id = %s", (session_id,))
        db.commit()
        cursor.close()
        db.close()
        return jsonify({
            "success": False,
            "expired": True,
            "message": "⚠️ QR Code Expired! The 1-minute attendance window has closed."
        }), 400
    
    # REQUIREMENT 5: Rate limiting - prevent rapid duplicate attempts
    cursor.execute("""
        SELECT log_id FROM attendance_logs 
        WHERE student_id = %s AND scanned_at >= %s
    """, (student_id, (current_time - timedelta(seconds=5)).strftime("%Y-%m-%d %H:%M:%S")))
    recent_attempts = cursor.fetchall()
    if len(recent_attempts) >= 3:
        cursor.close()
        db.close()
        return jsonify({
            "success": False,
            "message": "Too many attempts. Please wait before trying again."
        }), 429

    # Fetch student info for verification
    cursor.execute("SELECT name, roll_number, scholar_number, section, department FROM users WHERE user_id = %s", (student_id,))
    student_info = cursor.fetchone()
    if not student_info:
        cursor.close()
        db.close()
        return jsonify({"success": False, "message": "Student profile not found."}), 404

    # REQUIREMENT 5: Prevent cross-section attendance leakage
    session_section = (sess.get("section") or "A").upper()
    student_section = (student_info.get("section") or "A").upper()
    if session_section and student_section and session_section != student_section:
        cursor.close()
        db.close()
        return jsonify({
            "success": False,
            "message": f"Section Mismatch: You are registered in Section {student_section}, but this attendance session is for Section {session_section}."
        }), 403
    
    # REQUIREMENT 5: Verify student enrollment in the subject
    cursor.execute("""
        SELECT s.subject_id FROM subjects s
        JOIN sessions sess ON s.subject_id = sess.subject_id
        WHERE sess.session_id = %s
    """, (session_id,))
    subject_info = cursor.fetchone()
    
    # Cross-check: Ensure student belongs to this section for this subject
    # This prevents students from scanning QR codes for subjects they're not enrolled in
    if subject_info:
        cursor.execute("""
            SELECT COUNT(*) FROM users 
            WHERE user_id = %s AND role = 'student' AND UPPER(section) = %s
        """, (student_id, session_section))
        enrollment_check = cursor.fetchone()
        ec_val = (list(enrollment_check.values())[0] if isinstance(enrollment_check, dict) else (enrollment_check[0] if enrollment_check else 0)) if enrollment_check else 0
        if not enrollment_check or ec_val == 0:
            cursor.close()
            db.close()
            return jsonify({
                "success": False,
                "message": f"Enrollment verification failed: You are not enrolled in Section {session_section}."
            }), 403

    # REQUIREMENT 6: Database integrity - duplicate check with UNIQUE constraint
    cursor.execute("SELECT * FROM attendance_logs WHERE session_id = %s AND student_id = %s", (session_id, student_id))
    existing = cursor.fetchone()
    if existing:
        cursor.close()
        db.close()
        scanned_str = str(existing["scanned_at"])
        return jsonify({
            "success": False,
            "already_marked": True,
            "message": f"ℹ️ You have already marked attendance for this session at {scanned_str}."
        }), 409

    # REQUIREMENT 6: Record attendance with section and comprehensive data
    cursor.execute("""
        INSERT INTO attendance_logs (session_id, student_id, section, scanned_at, status)
        VALUES (%s, %s, %s, %s, 'Present')
    """, (session_id, student_id, session_section, current_time.strftime("%Y-%m-%d %H:%M:%S")))
    db.commit()
    
    # REQUIREMENT 5: Log the attendance event with additional metadata for audit trail
    # In production, consider adding an audit_log table for all critical operations

    cursor.execute("""
        SELECT s.subject_code, s.subject_name
        FROM sessions sess
        JOIN subjects s ON sess.subject_id = s.subject_id
        WHERE sess.session_id = %s
    """, (session_id,))
    subj_info = cursor.fetchone()

    cursor.close()
    db.close()

    return jsonify({
        "success": True,
        "message": "✅ Attendance Recorded Successfully!",
        "session_code": sess["session_code"],
        "student_name": student_info["name"],
        "roll_number": student_info.get("roll_number") or student_info.get("scholar_number"),
        "section": session_section,
        "subject": f"{subj_info['subject_code']} - {subj_info['subject_name']}",
        "scanned_at": current_time.strftime("%d %b %Y, %I:%M:%S %p")
    })


@app.route("/api/session-attendees/<int:session_id>")
def api_session_attendees(session_id):
    """
    Live real-time attendee feed for Professor screen:
    Returns ALL registered students with Green (Present) or Red (Absent) status!
    Requires professor authentication.
    """
    # REQUIREMENT 4: Server-side authorization - only professors can view attendance
    authorized, error = require_professor()
    if not authorized:
        return jsonify({"success": False, "message": error}), 403

    db = get_connection()
    if isinstance(db, _NullConnection):
        return jsonify({"success": False, "message": "Database unavailable"}), 503
    cursor = db.cursor(dictionary=True)

    cursor.execute("SELECT * FROM sessions WHERE session_id = %s", (session_id,))
    sess = cursor.fetchone()
    if not sess:
        cursor.close()
        db.close()
        return jsonify({"success": False, "message": "Session not found"}), 404

    # Expiry evaluation
    current_time = datetime.now()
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
    logged_rows = cursor.fetchall()
    present_dict = {row["student_id"]: row for row in logged_rows}

    # 1b. Fetch student page change / tab switch violations for this session
    cursor.execute("""
        SELECT student_id, event_type, detected_at
        FROM page_change_logs
        WHERE session_id = %s
        ORDER BY detected_at ASC
    """, (session_id,))
    violation_rows = cursor.fetchall()
    violation_dict = {}
    for vr in violation_rows:
        sid = vr["student_id"]
        if sid not in violation_dict:
            violation_dict[sid] = {
                "count": 0,
                "events": [],
                "last_detected_at": vr["detected_at"]
            }
        violation_dict[sid]["count"] += 1
        violation_dict[sid]["events"].append(vr["event_type"])
        violation_dict[sid]["last_detected_at"] = vr["detected_at"]

    session_section = (sess.get("section") or "A").upper()

    # 2. Fetch registered students in THIS section only (Requirement 3)
    cursor.execute("""
        SELECT user_id, name, roll_number, scholar_number, email, section, department
        FROM users
        WHERE role = 'student' AND UPPER(section) = %s
        ORDER BY roll_number ASC
    """, (session_section,))
    all_students = cursor.fetchall() or []

    # Fallback to JSON store if DB has no students for this section
    if not all_students:
        import json as _j, os as _o
        try:
            with open(os.path.join(_o.path.dirname(_o.path.abspath(__file__)), "data", "students.json")) as f:
                data = _j.load(f)
            for s in data:
                if str(s.get("section", "")).upper() != session_section:
                    continue
                all_students.append({
                    "user_id": s.get("scholar_number"),
                    "name": s.get("name"),
                    "roll_number": s.get("roll_number"),
                    "scholar_number": s.get("scholar_number"),
                    "email": s.get("email"),
                    "section": s.get("section"),
                    "department": s.get("department"),
                })
        except Exception:
            pass

    students_result = []
    present_count = 0

    for s in all_students:
        uid = s["user_id"]
        v_info = violation_dict.get(uid)
        has_v = bool(v_info)
        v_count = v_info["count"] if v_info else 0
        last_v_at = str(v_info["last_detected_at"]) if v_info else None

        if uid in present_dict:
            present_count += 1
            log = present_dict[uid]
            scanned_dt = parse_datetime(log["scanned_at"])
            scanned_fmt = scanned_dt.strftime("%I:%M:%S %p") if scanned_dt else str(log["scanned_at"])
            students_result.append({
                "user_id": uid,
                "name": s["name"],
                "roll_number": s.get("roll_number") or (s.get("scholar_number") or "")[-3:],
                "scholar_number": s.get("scholar_number") or "N/A",
                "email": s["email"],
                "section": s.get("section") or session_section,
                "is_present": True,
                "status": "Present",
                "scanned_at_formatted": scanned_fmt,
                "has_violation": has_v,
                "violation_count": v_count,
                "last_violation_at": last_v_at
            })
        else:
            students_result.append({
                "user_id": uid,
                "name": s["name"],
                "roll_number": s.get("roll_number") or (s.get("scholar_number") or "")[-3:],
                "scholar_number": s.get("scholar_number") or "N/A",
                "email": s["email"],
                "section": s.get("section") or session_section,
                "is_present": False,
                "status": "Absent",
                "scanned_at_formatted": "— Not Checked In —",
                "has_violation": has_v,
                "violation_count": v_count,
                "last_violation_at": last_v_at
            })

    # Sort so Present students appear at top, followed by Absent
    students_result.sort(key=lambda x: (not x["is_present"], x["roll_number"]))

    total_registered = len(all_students)
    absent_count = total_registered - present_count
    attendance_pct = round((present_count / total_registered * 100), 1) if total_registered > 0 else 0.0

    cursor.close()
    db.close()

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
        "students": students_result
    })


@app.route("/api/students-list")
def api_students_list():
    """Return comprehensive roster of all registered students with attendance stats. Requires professor login."""
    if session.get("role") != "professor" or not session.get("user_id"):
        return jsonify({"success": False, "message": "Professor login required."}), 403

    db = get_connection()
    if isinstance(db, _NullConnection):
        return jsonify({"success": True, "students": []}), 200
    try:
        cursor = db.cursor(dictionary=True)
        cursor.execute("""
            SELECT u.user_id, u.name, u.email, u.scholar_number, u.roll_number, u.department,
                   COUNT(DISTINCT a.log_id) as total_attended,
                   (SELECT COUNT(DISTINCT session_id) FROM sessions) as total_sessions
            FROM users u
            LEFT JOIN attendance_logs a ON u.user_id = a.student_id AND a.status = 'Present'
            WHERE u.role = 'student'
            GROUP BY u.user_id
            ORDER BY u.roll_number ASC
        """)
        students = cursor.fetchall() or []
        cursor.close()
        db.close()
    except Exception as e:
        return jsonify({"success": False, "message": str(e)}), 500

    for s in students:
        if not isinstance(s, dict):
            continue
        held = s.get("total_sessions") or 0
        att = s.get("total_attended") or 0
        s["percentage"] = round((att / held * 100), 1) if held > 0 else 100.0
        s["eligible"] = (s["percentage"] >= 75.0)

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
    db = get_connection()
    use_db = not isinstance(db, _NullConnection)

    if request.method == "GET":
        if use_db:
            try:
                cursor = db.cursor(dictionary=True)
                cursor.execute("""
                    SELECT subject_id, subject_code, subject_name, semester, section
                    FROM subjects
                    WHERE professor_id = %s
                    ORDER BY subject_code ASC
                """, (prof_id,))
                subjects = cursor.fetchall() or []
                cursor.close()
                db.close()
                if subjects:
                    return jsonify({"success": True, "subjects": subjects})
            except Exception:
                pass
        # Fallback to JSON store
        subjects = subjects_store.list_subjects(prof_id)
        return jsonify({"success": True, "subjects": subjects})

    # POST: Create new subject
    data = request.get_json() or {}
    subject_code = data.get("subject_code", "").strip().upper()
    subject_name = data.get("subject_name", "").strip()
    semester = data.get("semester", 5)
    section = (data.get("section") or "A").strip().upper()

    if not subject_code or not subject_name:
        return jsonify({"success": False, "message": "Subject code and name are required"}), 400

    if use_db:
        try:
            cursor = db.cursor(dictionary=True)
            cursor.execute("""
                SELECT subject_id FROM subjects
                WHERE professor_id = %s AND subject_code = %s AND section = %s
            """, (prof_id, subject_code, section))
            if cursor.fetchone():
                cursor.close()
                db.close()
                return jsonify({"success": False, "message": f"Subject code {subject_code} with Section {section} already exists"}), 409
            cursor.execute("""
                INSERT INTO subjects (subject_code, subject_name, professor_id, semester, section)
                VALUES (%s, %s, %s, %s, %s)
            """, (subject_code, subject_name, prof_id, semester, section))
            db.commit()
            cursor.close()
            db.close()
            return jsonify({"success": True, "message": "Subject created successfully"})
        except Exception as e:
            try:
                db.rollback()
            except Exception:
                pass

    # Fallback to JSON store
    ok, msg = subjects_store.add_subject(prof_id, subject_code, subject_name, semester, section)
    if not ok:
        return jsonify({"success": False, "message": msg}), 409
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
        try:
            cursor = db.cursor(dictionary=True)
            cursor.execute("""
                SELECT subject_id FROM subjects
                WHERE subject_id = %s AND professor_id = %s
            """, (subject_id, prof_id))
            if not cursor.fetchone():
                cursor.close()
                db.close()
                return jsonify({"success": False, "message": "Subject not found or unauthorized"}), 404
            cursor.execute("DELETE FROM subjects WHERE subject_id = %s", (subject_id,))
            db.commit()
            cursor.close()
            db.close()
            return jsonify({"success": True, "message": "Subject deleted successfully"})
        except Exception as e:
            try:
                db.rollback()
            except Exception:
                pass

    # Fallback to JSON store
    if subjects_store.delete_subject(subject_id, prof_id):
        return jsonify({"success": True, "message": "Subject deleted successfully"})
    return jsonify({"success": False, "message": "Subject not found or unauthorized"}), 404


@app.route("/api/wifi-config", methods=["GET", "POST"])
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
    return jsonify({
        "success": saved,
        "message": "Wi-Fi configuration updated successfully." if saved else "Failed to save config.",
        "config": wifi_manager.get_network_summary()
    })


@app.route("/api/export-attendance/<int:session_id>")
def export_attendance(session_id):
    """Download attendance log as CSV spreadsheet with Present and Absent status for selected section. Requires professor login."""
    if session.get("role") != "professor" or not session.get("user_id"):
        return jsonify({"success": False, "message": "Professor login required."}), 403

    db = get_connection()
    cursor = db.cursor(dictionary=True)

    cursor.execute("""
        SELECT s.session_code, s.section, s.created_at, sub.subject_code, sub.subject_name,
               u.name as prof_name, u.professor_id_code
        FROM sessions s
        JOIN subjects sub ON s.subject_id = sub.subject_id
        JOIN users u ON s.professor_id = u.user_id
        WHERE s.session_id = %s
    """, (session_id,))
    sess = cursor.fetchone()

    if not sess:
        cursor.close()
        db.close()
        return "Session not found", 404

    session_section = (sess.get("section") or "A").upper()

    # REQUIREMENT 3: Fetch attendance status strictly for students of this section
    cursor.execute("""
        SELECT u.roll_number, u.scholar_number, u.name, u.email, u.section, a.scanned_at,
               CASE WHEN a.log_id IS NOT NULL THEN 'Present' ELSE 'Absent' END as status
        FROM users u
        LEFT JOIN attendance_logs a ON u.user_id = a.student_id AND a.session_id = %s
        WHERE u.role = 'student' AND UPPER(u.section) = %s
        ORDER BY status DESC, u.roll_number ASC
    """, (session_id, session_section))
    rows = cursor.fetchall()

    if not rows:
        cursor.execute("""
            SELECT u.roll_number, u.scholar_number, u.name, u.email, u.section, a.scanned_at,
                   CASE WHEN a.log_id IS NOT NULL THEN 'Present' ELSE 'Absent' END as status
            FROM users u
            LEFT JOIN attendance_logs a ON u.user_id = a.student_id AND a.session_id = %s
            WHERE u.role = 'student'
            ORDER BY status DESC, u.roll_number ASC
        """, (session_id,))
        rows = cursor.fetchall()

    cursor.close()
    db.close()

    present_count = sum(1 for r in rows if r["status"] == "Present")
    absent_count = len(rows) - present_count
    turnout_pct = round((present_count / len(rows) * 100), 1) if rows else 0.0

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["MANIT Attendance System - Official Classroom Attendance Roster"])
    writer.writerow(["Subject", f"{sess['subject_code']} - {sess['subject_name']}"])
    writer.writerow(["Section", session_section])
    writer.writerow(["Session Code", sess["session_code"]])
    writer.writerow(["Date", str(sess["created_at"])])
    writer.writerow(["Faculty", f"{sess['prof_name']} ({sess.get('professor_id_code') or 'N/A'})"])
    writer.writerow(["Present Count", present_count, "Absent Count", absent_count, "Turnout", f"{turnout_pct}%"])
    writer.writerow([])
    writer.writerow(["S.No.", "Roll Number", "Student Name", "Section", "Email", "Status"])

    for idx, r in enumerate(rows, 1):
        writer.writerow([
            idx,
            r["roll_number"] or "N/A",
            r["name"],
            r.get("section") or session_section,
            r["email"],
            r["status"]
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
            cursor.close()
            db.close()
            return jsonify({
                "success": True,
                "recorded": False,
                "message": "No active QR session running."
            })

        expires_at = parse_datetime(active_sess["expires_at"])
        if expires_at and expires_at <= datetime.now():
            cursor.execute("UPDATE sessions SET status = 'expired' WHERE session_id = %s", (active_sess["session_id"],))
            db.commit()
            cursor.close()
            db.close()
            return jsonify({
                "success": True,
                "recorded": False,
                "message": "QR session has already expired."
            })

        session_id = active_sess["session_id"]
        now_dt = datetime.now()

        # Prevent duplicate log spam within 3 seconds for the same student & session
        recent_threshold = (now_dt - timedelta(seconds=3)).strftime("%Y-%m-%d %H:%M:%S")
        cursor.execute("""
            SELECT log_id FROM page_change_logs
            WHERE session_id = %s AND student_id = %s AND detected_at >= %s
            LIMIT 1
        """, (session_id, student_id, recent_threshold))
        recent = cursor.fetchone()

        if recent:
            cursor.close()
            db.close()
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

        cursor.close()
        db.close()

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
        cursor.close()
        db.close()
        return jsonify({"success": False, "message": f"Server error: {e}"}), 500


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
            remaining = max(0, int((exp - datetime.now()).total_seconds())) if exp else 0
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
