#!/usr/bin/env python3
"""Live slow-network integration test.

Boots the real Flask app, places the throttling proxy in front of it, and
drives the attendance flow over the degraded link — measuring per-request
latency and verifying correctness end to end. Uses isolated, clearly-marked
test data (@dbtest.invalid) and removes it on exit.

Usage:
    .venv/bin/python scripts/slow_network_test.py [--latency-ms 600] [--rate-kbytes 512]
"""
from __future__ import annotations

import argparse
import json
import os
import re
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE))
from dotenv import load_dotenv
load_dotenv(BASE / ".env")

import psycopg2
from werkzeug.security import generate_password_hash

APP_PORT = int(os.environ.get("SLOWNET_APP_PORT", "5055"))
PROXY_PORT = int(os.environ.get("SLOWNET_PROXY_PORT", "5056"))
BACKEND = f"http://127.0.0.1:{APP_PORT}"
PROXY = f"http://127.0.0.1:{PROXY_PORT}"

SUFFIX = uuid.uuid4().hex[:8]
PROF_EMAIL = f"slowtest-prof-{SUFFIX}@dbtest.invalid"
STU_EMAIL = f"slowtest-stu-{SUFFIX}@dbtest.invalid"
STU_SCHOLAR = f"TESTS{SUFFIX.upper()}"
SUBJECT_CODE = f"TEST-{SUFFIX.upper()}"
PASSWORD = "slowtest-pass-123"
BROWSER_ID = f"slowtest-browser-{SUFFIX}"

results = []
app_proc = None
proxy_proc = None


def record(label, method, url, status, elapsed, ok):
    results.append((label, method, url, status, elapsed, ok))
    flag = "PASS" if ok else "FAIL"
    print(f"  [{flag}] {label:<34} {method:<4} {status}  {elapsed*1000:7.0f} ms")


def http(method, url, *, data=None, headers=None, timeout=120):
    body = json.dumps(data).encode() if data is not None else None
    req = urllib.request.Request(url, data=body, method=method)
    req.add_header("Accept", "application/json")
    if data is not None:
        req.add_header("Content-Type", "application/json")
    if headers:
        for k, v in headers.items():
            req.add_header(k, v)
    started = time.monotonic()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            payload = resp.read()
            return resp.status, payload, dict(resp.headers), time.monotonic() - started
    except urllib.error.HTTPError as e:
        payload = e.read()
        return e.code, payload, dict(e.headers), time.monotonic() - started


def session_from(set_cookie_header):
    """Extract the Flask 'session=' cookie value from a Set-Cookie header."""
    if not set_cookie_header:
        return None
    match = re.search(r"session=([^;]+)", set_cookie_header)
    return f"session={match.group(1)}" if match else None


def wait_for_health(proc, timeout=60):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            raise RuntimeError("app process exited early")
        try:
            status, _, _, _ = http("GET", f"{BACKEND}/health", timeout=3)
            if status == 200:
                return
        except Exception:
            pass
        time.sleep(0.5)
    raise RuntimeError("app did not become healthy in time")


def free_port(port):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        return s.connect_ex(("127.0.0.1", port)) != 0


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--latency-ms", type=float, default=600)
    parser.add_argument("--rate-kbytes", type=float, default=512)
    args = parser.parse_args()

    global app_proc, proxy_proc
    print("=" * 72)
    print("LIVE SLOW-NETWORK INTEGRATION TEST")
    print(f"  latency={args.latency_ms:.0f}ms  bandwidth={args.rate_kbytes:.0f}KB/s")
    print("=" * 72)

    conn = psycopg2.connect(os.environ["DATABASE_URL"], connect_timeout=15, sslmode="require")
    conn.autocommit = True
    cur = conn.cursor()

    # ---- create isolated test data ----
    pw_hash = generate_password_hash(PASSWORD, method="pbkdf2:sha256")
    cur.execute("""
        INSERT INTO users (name, email, password, role, department, section, professor_id_code)
        VALUES (%s, %s, %s, 'professor', 'CSE', 'A', %s) RETURNING user_id
    """, ("SlowTest Professor", PROF_EMAIL, pw_hash, f"PROF-TEST-{SUFFIX.upper()}"))
    prof_id = cur.fetchone()[0]
    cur.execute("""
        INSERT INTO users (name, email, password, role, roll_number, scholar_number, department, section)
        VALUES (%s, %s, %s, 'student', %s, %s, 'CSE', 'A') RETURNING user_id
    """, ("SlowTest Student", STU_EMAIL, pw_hash, "999", STU_SCHOLAR))
    stu_id = cur.fetchone()[0]
    cur.execute("""
        INSERT INTO subjects (subject_code, subject_name, professor_id, semester, section)
        VALUES (%s, 'Slow Network Subject', %s, 5, 'A') RETURNING subject_id
    """, (SUBJECT_CODE, prof_id))
    subject_id = cur.fetchone()[0]
    print(f"Created test data: prof={prof_id} student={stu_id} subject={subject_id}\n")

    try:
        # ---- start app ----
        app_env = dict(os.environ, FLASK_PORT=str(APP_PORT), ALLOW_LOCALHOST_WIFI="true",
                       FLASK_DEBUG="false", ENABLE_DEBUG_ENDPOINTS="false")
        app_proc = subprocess.Popen(
            [sys.executable, "-c",
             "from app import app; app.run(host='127.0.0.1', port=%d, threaded=True, use_reloader=False, debug=False)" % APP_PORT],
            cwd=str(BASE), env=app_env,
            stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT,
        )
        print("Starting app ...")
        wait_for_health(app_proc)
        print("App healthy.\n")

        # ---- start throttling proxy ----
        proxy_proc = subprocess.Popen(
            [sys.executable, str(BASE / "scripts" / "throttle_proxy.py"),
             "--listen", str(PROXY_PORT), "--backend", BACKEND,
             "--latency-ms", str(args.latency_ms), "--rate-kbytes", str(args.rate_kbytes)],
            cwd=str(BASE), stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT,
        )
        time.sleep(1.0)
        print(f"Proxy up at {PROXY} -> {BACKEND}\n")

        auth = {"X-Browser-ID": BROWSER_ID}
        session_cookie = None
        all_ok = True

        # 1. Health (exempt from wifi gate; small response)
        status, _, _, el = http("GET", f"{PROXY}/health", timeout=30)
        ok = status == 200
        all_ok &= ok
        record("health", "GET", "/health", status, el, ok)

        # 2. SPA shell
        status, body, _, el = http("GET", f"{PROXY}/", timeout=30)
        ok = status == 200 and b"<div id=\"root\">" in body
        all_ok &= ok
        record("SPA shell", "GET", "/", status, el, ok)

        # 3. Static asset through bandwidth throttle
        m = re.search(rb'/assets/(index-[^"]+\.js)', body)
        asset = m.group(1).decode() if m else None
        if asset:
            status, body2, _, el = http("GET", f"{PROXY}/assets/{asset}", timeout=60)
            ok = status == 200 and len(body2) > 1000
            all_ok &= ok
            record(f"asset {asset[:18]}…", "GET", f"/assets/{asset}", status, el, ok)

        # 4. Unauthenticated API is rejected (proves API+gate path under latency)
        status, _, _, el = http("GET", f"{PROXY}/api/professor/dashboard",
                                headers={"X-Browser-ID": BROWSER_ID}, timeout=30)
        ok = status in (401, 403)
        all_ok &= ok
        record("API rejects anonymous", "GET", "/api/professor/dashboard", status, el, ok)

        # 5. Professor login — capture the session cookie manually
        status, body, resp_headers, el = http("POST", f"{PROXY}/api/auth/professor/login",
                                   data={"email": PROF_EMAIL, "password": PASSWORD},
                                   headers={"X-Browser-ID": BROWSER_ID}, timeout=30)
        ok = status == 200
        all_ok &= ok
        record("professor login", "POST", "/api/auth/professor/login", status, el, ok)
        session_cookie = session_from(resp_headers.get("Set-Cookie"))
        if session_cookie:
            auth["Cookie"] = session_cookie

        # 6. Dashboard (section-scoped roster)
        status, body, _, el = http("GET", f"{PROXY}/api/professor/dashboard?section=A",
                                   headers=auth, timeout=30)
        dash = json.loads(body) if body else {}
        names = {s.get("name") for s in dash.get("students_list", [])}
        ok = status == 200 and "SlowTest Student" in names
        all_ok &= ok
        record("dashboard section A", "GET", "/api/professor/dashboard", status, el, ok)

        # 7. Generate session (persisted to DB)
        status, body, _, el = http("POST", f"{PROXY}/api/generate-session",
                                   data={"subject_id": subject_id, "section": "A"},
                                   headers=auth, timeout=30)
        gen = json.loads(body) if body else {}
        session_id = gen.get("session_id")
        ok = status == 200 and isinstance(session_id, int)
        all_ok &= ok
        record("generate session", "POST", "/api/generate-session", status, el, ok)

        # 8. Live roster poll
        if session_id:
            status, body, _, el = http("GET", f"{PROXY}/api/session-attendees/{session_id}",
                                       headers=auth, timeout=30)
            roster = json.loads(body) if body else {}
            ok = status == 200 and roster.get("section") == "A"
            all_ok &= ok
            record("live roster poll", "GET", f"/api/session-attendees/{session_id}", status, el, ok)

        # ---- summary ----
        print("\n" + "=" * 72)
        passed = sum(1 for r in results if r[5])
        print(f"RESULT: {passed}/{len(results)} checks passed under simulated slow network")
        avg = sum(r[4] for r in results) / len(results) if results else 0
        print(f"Average request latency through proxy: {avg*1000:.0f} ms")
        print("=" * 72)
        success = all_ok and passed == len(results)

        # ---- logout (best effort) ----
        try:
            http("POST", f"{PROXY}/api/auth/logout", headers=auth, timeout=30)
        except Exception:
            pass

    finally:
        # ---- cleanup test data ----
        cur.execute("DELETE FROM users WHERE user_id IN (%s, %s)", (prof_id, stu_id))
        cur.execute("SELECT COUNT(*) FROM users WHERE email LIKE %s", (f"%dbtest-{SUFFIX}%",))
        leftover = cur.fetchone()[0]
        print(f"\nCleanup: leftover test users = {leftover}")
        cur.close()
        conn.close()
        for proc, name in ((proxy_proc, "proxy"), (app_proc, "app")):
            if proc and proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    proc.kill()
        print(f"Stopped {name} and proxy.")

    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()