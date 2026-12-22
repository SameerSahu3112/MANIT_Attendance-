import importlib
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import cache
import rate_limiter
from tests.test_live_session_storage import SQLiteConnection

app_module = importlib.import_module("app")


class ProductionAndRosterTests(unittest.TestCase):
    def setUp(self):
        self.db = SQLiteConnection()
        self.connection_patcher = mock.patch.object(app_module, "get_connection", return_value=self.db)
        self.connection_patcher.start()
        cache.cache_delete_prefix("prof_dash:")
        cache.cache_delete_prefix("history:")
        cache.cache_delete_prefix("students_list:")
        cache.cache_delete_prefix("subjects:")
        # Snapshot config so changes do not leak into other test modules.
        self._saved_config = {
            key: app_module.app.config.get(key)
            for key in ("TESTING", "ENABLE_DEBUG_ENDPOINTS", "ALLOW_JSON_FALLBACK")
        }
        app_module.app.config.update(TESTING=True, ENABLE_DEBUG_ENDPOINTS=False, ALLOW_JSON_FALLBACK=False)
        self.client = app_module.app.test_client()

        self.db.raw.executemany("""
            INSERT INTO users (user_id, name, email, scholar_number, password, role, roll_number, section, professor_id_code)
            VALUES (?, ?, ?, ?, 'hash', ?, ?, ?, ?)
        """, [
            (1, "Prof One", "prof1@test.invalid", None, "professor", None, "A", "PROF-MANIT-1"),
            (2, "Prof Two", "prof2@test.invalid", None, "professor", None, "B", "PROF-MANIT-2"),
            (10, "Alice Sec A", "alice@test.invalid", "2611A001", "student", "26A001", "A", None),
            (11, "Bob Sec B", "bob@test.invalid", "2611B001", "student", "26B001", "B", None),
            (12, "Cara Sec A", "cara@test.invalid", "2611A002", "student", "26A002", " a ", None),
        ])
        self.db.raw.execute("""
            INSERT INTO subjects (subject_id, subject_code, subject_name, professor_id, section)
            VALUES (100, 'CS301', 'Operating Systems', 1, 'A')
        """)
        self.db.raw.commit()

    def tearDown(self):
        app_module.app.config.update(self._saved_config)
        self.connection_patcher.stop()
        self.db.raw.close()

    def set_role(self, role, user_id=1):
        with self.client.session_transaction() as sess:
            sess.clear()
            sess["role"] = role
            sess["user_id"] = user_id
            if role == "professor":
                sess["professor_id_code"] = f"PROF-MANIT-{user_id}"

    def test_dashboard_and_live_roster_filter_strictly_by_section(self):
        self.set_role("professor", 1)
        dash = self.client.get("/api/professor/dashboard?section=A")
        self.assertEqual(dash.status_code, 200)
        names = {s["name"] for s in dash.get_json()["students_list"]}
        self.assertEqual(names, {"Alice Sec A", "Cara Sec A"})
        self.assertNotIn("Bob Sec B", names)

        with mock.patch.object(app_module, "create_qr_code_data_url", return_value="data:image/png;base64,ok"):
            gen = self.client.post("/api/generate-session", json={"subject_id": 100, "section": "A"})
        self.assertEqual(gen.status_code, 200)
        gen_data = gen.get_json()
        sid = gen_data["session_id"]

        # Section B student cannot mark Section A session
        self.set_role("student", 11)
        denied = self.client.post("/api/mark-attendance", json={
            "session_id": sid,
            "token": gen_data["token"],
            "sig": gen_data["payload"]["sig"],
        })
        self.assertEqual(denied.status_code, 403)

        # Tampered QR signature is rejected
        self.set_role("student", 10)
        tampered = self.client.post("/api/mark-attendance", json={
            "session_id": sid,
            "token": gen_data["token"],
            "sig": "0" * 32,
        })
        self.assertEqual(tampered.status_code, 403)

        # Valid Section A student checks in and immediately appears in live roster (no-store)
        ok = self.client.post("/api/mark-attendance", json={
            "session_id": sid,
            "token": gen_data["token"],
            "sig": gen_data["payload"]["sig"],
        })
        self.assertEqual(ok.status_code, 200, ok.get_data(as_text=True))
        self.assertEqual(ok.get_json()["subject_code"], "CS301")

        self.set_role("professor", 1)
        roster = self.client.get(f"/api/session-attendees/{sid}")
        self.assertEqual(roster.status_code, 200)
        self.assertIn("no-store", roster.headers.get("Cache-Control", ""))
        rdata = roster.get_json()
        self.assertEqual(rdata["section"], "A")
        self.assertEqual(rdata["total_registered"], 2)
        self.assertEqual(rdata["present_count"], 1)
        self.assertEqual({s["name"] for s in rdata["students"]}, {"Alice Sec A", "Cara Sec A"})

        # Other professor cannot view another professor's session roster
        self.set_role("professor", 2)
        other_prof = self.client.get(f"/api/session-attendees/{sid}")
        self.assertEqual(other_prof.status_code, 403)

    def test_saved_session_persists_in_history_and_active_session_restore(self):
        self.set_role("professor", 1)
        with mock.patch.object(app_module, "create_qr_code_data_url", return_value="data:image/png;base64,ok"):
            gen = self.client.post("/api/generate-session", json={"subject_id": 100, "section": "A"})
        sid = gen.get_json()["session_id"]

        # Active session restores after reload
        with mock.patch.object(app_module, "create_qr_code_data_url", return_value="data:image/png;base64,ok"):
            active = self.client.get("/api/professor/active-session")
        self.assertEqual(active.status_code, 200)
        self.assertEqual(active.get_json()["active_session"]["session_id"], sid)

        # Saved session appears in history
        hist = self.client.get("/api/history")
        self.assertEqual(hist.status_code, 200)
        hdata = hist.get_json()
        self.assertEqual(hdata["total_sessions"], 1)
        self.assertEqual(hdata["sessions"][0]["session_id"], sid)
        self.assertEqual(hdata["sessions"][0]["section"], "A")

    def test_debug_endpoints_disabled_and_security_headers_present(self):
        for path in ("/debug", "/debug-dist", "/debug-db", "/debug-students", "/debug-users", "/debug-subjects"):
            res = self.client.get(path)
            self.assertEqual(res.status_code, 404, path)
        health = self.client.get("/health")
        self.assertEqual(health.status_code, 200)
        self.assertEqual(health.headers.get("X-Content-Type-Options"), "nosniff")
        self.assertEqual(health.headers.get("X-Frame-Options"), "DENY")

    def test_health_ready_endpoint(self):
        with mock.patch.object(app_module, "ping_db", return_value=(True, "ok")), \
                mock.patch.object(app_module.cache, "cache_ping", return_value=(True, "memory")):
            res = self.client.get("/health/ready")
            self.assertEqual(res.status_code, 200)
            self.assertEqual(res.get_json()["status"], "ready")

    def test_fallback_rate_limiter_enforces_limit(self):
        test_app = app_module.Flask(__name__)
        test_app.config["RATELIMIT_ENABLED"] = True
        limiter = rate_limiter._FallbackLimiter(
            key_func=lambda: "127.0.0.1",
            app=test_app,
            storage_uri="memory://",
        )

        @test_app.route("/ping")
        @limiter.limit("2/minute")
        def ping():
            return {"ok": True}

        tc = test_app.test_client()
        self.assertEqual(tc.get("/ping").status_code, 200)
        self.assertEqual(tc.get("/ping").status_code, 200)
        blocked = tc.get("/ping")
        self.assertEqual(blocked.status_code, 429)
        self.assertIn("Retry-After", blocked.headers)

    def test_cache_prefix_invalidation(self):
        cache.cache_set("history:1", {"sessions": [1]}, ttl=60)
        cache.cache_set("history:2", {"sessions": [2]}, ttl=60)
        cache.cache_set("other:1", {"ok": True}, ttl=60)
        cache.cache_delete_prefix("history:")
        self.assertIsNone(cache.cache_get("history:1"))
        self.assertIsNone(cache.cache_get("history:2"))
        self.assertEqual(cache.cache_get("other:1"), {"ok": True})

    def test_parse_datetime_converts_timezone_aware_to_utc(self):
        ist = timezone(timedelta(hours=5, minutes=30))
        dt_ist = datetime(2026, 12, 21, 17, 30, 0, tzinfo=ist)
        parsed = app_module.parse_datetime(dt_ist)
        self.assertIsNone(parsed.tzinfo)
        self.assertEqual(parsed, datetime(2026, 12, 21, 12, 0, 0))


if __name__ == "__main__":
    unittest.main()
