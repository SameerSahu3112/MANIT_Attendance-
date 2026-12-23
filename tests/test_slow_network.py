"""Slow-network and database-resilience tests.

These verify the application degrades gracefully when the (remote) database or
cache is slow, intermittently failing, or unavailable — the realistic failure
modes for a serverless Postgres behind a campus Wi-Fi network. They are fully
hermetic: a mocked database and injected latency/failures, no real network.
"""
import importlib
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import db
from tests.test_live_session_storage import SQLiteConnection

app_module = importlib.import_module("app")


class DatabaseResilienceTests(unittest.TestCase):
    """get_connection retry + graceful degradation behavior."""

    def setUp(self):
        self._saved_url = db.os.environ.get("DATABASE_URL")
        db.os.environ["DATABASE_URL"] = "postgresql://user:pass@localhost:5432/testdb"

    def tearDown(self):
        if self._saved_url is None:
            db.os.environ.pop("DATABASE_URL", None)
        else:
            db.os.environ["DATABASE_URL"] = self._saved_url

    def test_get_connection_retries_a_transient_failure(self):
        sentinel = object()
        calls = {"n": 0}

        def flaky_borrow(url):
            calls["n"] += 1
            if calls["n"] == 1:
                raise OSError("connection reset by peer (transient)")
            return sentinel

        with mock.patch.object(db, "_borrow", side_effect=flaky_borrow):
            result = db.get_connection()

        self.assertIs(result, sentinel)
        self.assertEqual(calls["n"], 2, "get_connection should retry once after a transient failure")

    def test_get_connection_returns_null_after_persistent_failure(self):
        def dead_borrow(url):
            raise OSError("database unreachable")

        with mock.patch.object(db, "_borrow", side_effect=dead_borrow):
            result = db.get_connection()

        self.assertIsInstance(result, db._NullConnection)

    def test_generate_session_reports_503_when_database_unavailable(self):
        app_module.app.config["TESTING"] = True
        client = app_module.app.test_client()
        with client.session_transaction() as sess:
            sess.clear()
            sess["role"] = "professor"
            sess["user_id"] = 1
            sess["professor_id_code"] = "PROF-MANIT-1"

        started = time.monotonic()
        with mock.patch.object(app_module.wifi_manager, "is_client_allowed", return_value=(True, "test")), \
                mock.patch.object(app_module, "get_connection", return_value=db._NullConnection()):
            res = client.post("/api/generate-session", json={"subject_id": 1})
        elapsed = time.monotonic() - started

        self.assertEqual(res.status_code, 503)
        self.assertIn("Database unavailable", res.get_json()["message"])
        # Graceful degradation must be fast, not a hang.
        self.assertLess(elapsed, 5.0, "request should fail fast, not hang, when the DB is down")


class SlowDatabaseTests(unittest.TestCase):
    """Correctness is preserved when the database is slow (high latency)."""

    INJECTED_LATENCY = 0.05  # 50ms per DB acquisition, standing in for a remote DB

    def setUp(self):
        self.db = SQLiteConnection()
        self._saved_config = {
            key: app_module.app.config.get(key)
            for key in ("TESTING", "ALLOW_JSON_FALLBACK", "ENABLE_DEBUG_ENDPOINTS")
        }
        app_module.app.config.update(TESTING=True, ALLOW_JSON_FALLBACK=False, ENABLE_DEBUG_ENDPOINTS=False)
        self.client = app_module.app.test_client()
        self._seed()

    def tearDown(self):
        app_module.app.config.update(self._saved_config)
        self.db.raw.close()

    def _seed(self):
        self.db.raw.executemany("""
            INSERT INTO users (user_id, name, email, scholar_number, password, role, roll_number, section, professor_id_code)
            VALUES (?, ?, ?, ?, 'hash', ?, ?, ?, ?)
        """, [
            (1, "Slow Prof", "slow-prof@test.invalid", None, "professor", None, "A", "PROF-MANIT-1"),
            (10, "Slow Student A", "slow-a@test.invalid", "2611A9001", "student", "901", "A", None),
            (11, "Slow Student B", "slow-b@test.invalid", "2611B9002", "student", "902", "B", None),
        ])
        self.db.raw.execute("""
            INSERT INTO subjects (subject_id, subject_code, subject_name, professor_id, section)
            VALUES (100, 'CS-SLOW', 'Slow Network', 1, 'A')
        """)
        self.db.raw.commit()

    def _sign_in_professor(self):
        with self.client.session_transaction() as sess:
            sess.clear()
            sess["role"] = "professor"
            sess["user_id"] = 1
            sess["professor_id_code"] = "PROF-MANIT-1"

    def test_dashboard_is_correct_under_database_latency(self):
        def slow_get_connection():
            time.sleep(self.INJECTED_LATENCY)
            return self.db

        with mock.patch.object(app_module.wifi_manager, "is_client_allowed", return_value=(True, "test")), \
                mock.patch.object(app_module, "get_connection", side_effect=slow_get_connection), \
                mock.patch.object(app_module.cache, "cache_delete_prefix"), \
                mock.patch.object(app_module.cache, "cache_get", return_value=None), \
                mock.patch.object(app_module.cache, "cache_set"):
            self._sign_in_professor()
            started = time.monotonic()
            res = self.client.get("/api/professor/dashboard?section=A")
            elapsed = time.monotonic() - started

        self.assertEqual(res.status_code, 200)
        names = {s["name"] for s in res.get_json()["students_list"]}
        self.assertEqual(names, {"Slow Student A"}, "latency must not change correctness or leak sections")
        # The injected latency was actually applied (proves the path is exercised).
        self.assertGreaterEqual(elapsed, self.INJECTED_LATENCY)

    def test_live_roster_is_correct_under_database_latency(self):
        with mock.patch.object(app_module, "get_connection", return_value=self.db), \
                mock.patch.object(app_module.wifi_manager, "is_client_allowed", return_value=(True, "test")), \
                mock.patch.object(app_module, "create_qr_code_data_url", return_value="data:image/png;base64,x"):
            self._sign_in_professor()
            gen = self.client.post("/api/generate-session", json={"subject_id": 100, "section": "A"})
            session_id = gen.get_json()["session_id"]

            def slow_get_connection():
                time.sleep(self.INJECTED_LATENCY)
                return self.db

            with mock.patch.object(app_module, "get_connection", side_effect=slow_get_connection):
                self._sign_in_professor()
                roster = self.client.get(f"/api/session-attendees/{session_id}")

        self.assertEqual(roster.status_code, 200)
        data = roster.get_json()
        self.assertEqual(data["section"], "A")
        self.assertEqual(data["total_registered"], 1)
        self.assertEqual({s["name"] for s in data["students"]}, {"Slow Student A"})


if __name__ == "__main__":
    unittest.main()