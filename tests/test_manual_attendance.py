"""Tests for the professor's manual attendance endpoint (/api/mark-attendance-manual).

Hermetic: in-memory SQLite mock, no real database or network.
"""
import importlib
import sys
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tests.test_live_session_storage import SQLiteConnection

app_module = importlib.import_module("app")


class ManualAttendanceTests(unittest.TestCase):
    def setUp(self):
        self.db = SQLiteConnection()
        self._start(mock.patch.object(app_module, "get_connection", return_value=self.db))
        self._start(mock.patch.object(app_module.wifi_manager, "is_client_allowed", return_value=(True, "test")))
        self._saved = {
            k: app_module.app.config.get(k)
            for k in ("TESTING", "ALLOW_JSON_FALLBACK", "ENABLE_DEBUG_ENDPOINTS")
        }
        app_module.app.config.update(TESTING=True, ALLOW_JSON_FALLBACK=False, ENABLE_DEBUG_ENDPOINTS=False)
        self.client = app_module.app.test_client()
        self._seed()

    def _start(self, patcher):
        patcher.start()
        self.addCleanup(patcher.stop)

    def tearDown(self):
        app_module.app.config.update(self._saved)
        self.db.raw.close()

    def _seed(self):
        future = (datetime.utcnow() + timedelta(minutes=5)).strftime("%Y-%m-%d %H:%M:%S")
        self.db.raw.executemany("""
            INSERT INTO users (user_id, name, email, scholar_number, password, role, roll_number, section, professor_id_code)
            VALUES (?, ?, ?, ?, 'hash', ?, ?, ?, ?)
        """, [
            (1, "Prof One", "p1@test.invalid", None, "professor", None, "A", "PROF-MANIT-1"),
            (2, "Prof Two", "p2@test.invalid", None, "professor", None, "B", "PROF-MANIT-2"),
            (10, "Alice A", "a@test.invalid", "2611A0001", "student", "26A001", "A", None),
            (11, "Bob B", "b@test.invalid", "2611B002", "student", "26B002", "B", None),
        ])
        self.db.raw.execute("""
            INSERT INTO subjects (subject_id, subject_code, subject_name, professor_id, section)
            VALUES (10, 'CS-M', 'Manual', 1, 'A')
        """)
        self.db.raw.execute("""
            INSERT INTO sessions (session_id, subject_id, professor_id, section, session_code, token, created_at, expires_at, status)
            VALUES (100, 10, 1, 'A', 'CODE100', 'tok100', '2026-01-01 10:00:00', ?, 'active')
        """, (future,))
        self.db.raw.commit()

    def _sign_in(self, role, user_id, code=None):
        with self.client.session_transaction() as sess:
            sess.clear()
            sess["role"] = role
            sess["user_id"] = user_id
            if role == "professor":
                sess["professor_id_code"] = code or f"PROF-MANIT-{user_id}"

    def _mark(self, roll, session_id=100):
        return self.client.post("/api/mark-attendance-manual", json={
            "session_id": session_id, "roll_number": roll,
        })

    def _attendance_count(self, session_id=100):
        return self.db.raw.execute(
            "SELECT COUNT(*) FROM attendance_logs WHERE session_id=?", (session_id,)
        ).fetchone()[0]

    # ---- authentication & authorization ----

    def test_anonymous_is_rejected(self):
        res = self._mark("26A001")
        self.assertIn(res.status_code, (401, 403))

    def test_student_cannot_use_endpoint(self):
        self._sign_in("student", 10)
        res = self._mark("26A001")
        self.assertIn(res.status_code, (401, 403))

    def test_other_professor_cannot_mark_someone_elses_session(self):
        self._sign_in("professor", 2)
        res = self._mark("26A001", session_id=100)
        self.assertEqual(res.status_code, 403)
        self.assertEqual(self._attendance_count(), 0)

    # ---- roll-number validation ----

    def test_malformed_roll_number_rejected(self):
        self._sign_in("professor", 1)
        res = self._mark("115")
        self.assertEqual(res.status_code, 400)
        self.assertIn("not a valid roll number", res.get_json()["message"].lower())
        self.assertEqual(self._attendance_count(), 0)

    def test_unregistered_roll_number_rejected(self):
        # Well-formed but not a registered student.
        self._sign_in("professor", 1)
        res = self._mark("26A999")
        self.assertEqual(res.status_code, 404)
        self.assertIn("no registered student", res.get_json()["message"].lower())
        self.assertEqual(self._attendance_count(), 0)

    def test_wrong_section_student_rejected(self):
        # Session 100 is Section A; Bob (26B002) is Section B.
        self._sign_in("professor", 1)
        res = self._mark("26B002")
        self.assertEqual(res.status_code, 403)
        self.assertIn("section", res.get_json()["message"].lower())
        self.assertEqual(self._attendance_count(), 0)

    # ---- happy path ----

    def test_professor_marks_present_by_roll_number(self):
        self._sign_in("professor", 1)
        res = self._mark("26A001")
        self.assertEqual(res.status_code, 200, res.get_data(as_text=True))
        body = res.get_json()
        self.assertTrue(body["success"])
        self.assertEqual(body["student"]["name"], "Alice A")
        self.assertEqual(self._attendance_count(), 1)
        # The log must be Present for the right student/session.
        row = self.db.raw.execute(
            "SELECT student_id, status FROM attendance_logs WHERE session_id=100"
        ).fetchone()
        self.assertEqual(row, (10, "Present"))

    def test_marking_is_idempotent_and_reports_already_present(self):
        self._sign_in("professor", 1)
        first = self._mark("26A001")
        second = self._mark("26A001")
        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 200)
        self.assertIn("already marked", second.get_json()["message"].lower())
        # Still exactly one attendance row.
        self.assertEqual(self._attendance_count(), 1)

    def test_roll_number_is_case_insensitive_and_trimmed(self):
        self._sign_in("professor", 1)
        res = self._mark("  26a001  ")
        self.assertEqual(res.status_code, 200, res.get_data(as_text=True))
        self.assertEqual(self._attendance_count(), 1)


if __name__ == "__main__":
    unittest.main()