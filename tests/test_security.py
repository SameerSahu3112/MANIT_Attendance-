"""
Comprehensive Security and Database Integrity Tests (hermetic).

All tests run against an isolated in-memory SQLite database that mimics the
PostgreSQL schema and wrapper API. They never touch a real database.
"""

import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import importlib
import sqlite3
import unittest
from datetime import datetime, timedelta
from unittest import mock

from tests.test_live_session_storage import SQLiteConnection

app_module = importlib.import_module("app")


class _SecurityTestCase(unittest.TestCase):
    """Shared hermetic setup: mocked DB connection, cache cleanup, config snapshot."""

    def setUp(self):
        self.db = SQLiteConnection()
        self.connection_patcher = mock.patch.object(app_module, "get_connection", return_value=self.db)
        self.connection_patcher.start()
        self.wifi_patcher = mock.patch.object(
            app_module.wifi_manager, "is_client_allowed", return_value=(True, "test")
        )
        self.wifi_patcher.start()
        self._saved_config = {
            key: app_module.app.config.get(key)
            for key in ("TESTING", "ENABLE_DEBUG_ENDPOINTS", "ALLOW_JSON_FALLBACK")
        }
        app_module.app.config.update(TESTING=True, ENABLE_DEBUG_ENDPOINTS=False, ALLOW_JSON_FALLBACK=False)
        self.client = app_module.app.test_client()
        self._seed_base_users()

    def tearDown(self):
        app_module.app.config.update(self._saved_config)
        self.wifi_patcher.stop()
        self.connection_patcher.stop()
        self.db.raw.close()

    def _seed_base_users(self):
        self.db.raw.executemany("""
            INSERT INTO users (user_id, name, email, scholar_number, password, role, roll_number, section, professor_id_code)
            VALUES (?, ?, ?, ?, 'hash', ?, ?, ?, ?)
        """, [
            (1, "Sec Professor", "sec-prof@test.invalid", None, "professor", None, "A", "PROF-MANIT-1"),
            (2, "Sec A Student", "sec-a@test.invalid", "2611A0045", "student", "045", "A", None),
        ])
        self.db.raw.execute("""
            INSERT INTO subjects (subject_id, subject_code, subject_name, professor_id, section)
            VALUES (1, 'CS-SEC', 'Security Testing', 1, 'A')
        """)
        self.db.raw.commit()

    def set_role(self, role, user_id):
        with self.client.session_transaction() as sess:
            sess.clear()
            sess["role"] = role
            sess["user_id"] = user_id
            if role == "professor":
                sess["professor_id_code"] = "PROF-MANIT-1"

    def create_session_row(self, code, token, expires_at, status="active", section="A"):
        cursor = self.db.cursor()
        cursor.execute("""
            INSERT INTO sessions (subject_id, professor_id, section, session_code, token, created_at, expires_at, status)
            VALUES (1, 1, %s, %s, %s, %s, %s, %s)
        """, (section, code, token, "2026-01-01 10:00:00", expires_at, status))
        self.db.commit()
        cursor.close()


class TestDatabaseIntegrity(_SecurityTestCase):
    """Test database constraints and integrity."""

    def test_unique_constraint_duplicate_attendance(self):
        """REQUIREMENT 6: Ensure student cannot be marked present multiple times in same session."""
        self.create_session_row("TEST-001", "test-token-123", "2026-12-31 23:59:59")
        session_id = self.db.raw.execute("SELECT session_id FROM sessions LIMIT 1").fetchone()[0]

        cursor = self.db.cursor()
        cursor.execute("""
            INSERT INTO attendance_logs (session_id, student_id, section, scanned_at, status)
            VALUES (%s, 2, 'A', '2026-01-01 10:05:00', 'Present')
        """, (session_id,))
        self.db.commit()

        # Try to mark attendance again - must fail due to UNIQUE (session_id, student_id)
        with self.assertRaises(sqlite3.IntegrityError):
            cursor.execute("""
                INSERT INTO attendance_logs (session_id, student_id, section, scanned_at, status)
                VALUES (%s, 2, 'A', '2026-01-01 10:06:00', 'Present')
            """, (session_id,))
            self.db.commit()
        cursor.close()

    def test_foreign_key_constraint_user_deletion(self):
        """REQUIREMENT 6: Ensure foreign key constraints cascade and prevent orphaned records."""
        self.create_session_row("TEST-002", "test-token-456", "2026-12-31 23:59:59")
        session_id = self.db.raw.execute("SELECT session_id FROM sessions LIMIT 1").fetchone()[0]

        cursor = self.db.cursor()
        cursor.execute("""
            INSERT INTO attendance_logs (session_id, student_id, section, scanned_at, status)
            VALUES (%s, 2, 'A', '2026-01-01 10:05:00', 'Present')
        """, (session_id,))
        self.db.commit()

        # Deleting the session must cascade to attendance logs
        cursor.execute("DELETE FROM sessions WHERE session_id = %s", (session_id,))
        self.db.commit()

        cursor.execute("SELECT COUNT(*) FROM attendance_logs WHERE session_id = %s", (session_id,))
        self.assertEqual(cursor.fetchone()[0], 0)
        cursor.close()

    def test_cross_section_data_leakage_prevention(self):
        """REQUIREMENT 6: Prevent cross-section data leakage."""
        self.create_session_row("TEST-SEC-A", "token-a", "2026-12-31 23:59:59", section="A")
        session_a_id = self.db.raw.execute(
            "SELECT session_id FROM sessions WHERE session_code = 'TEST-SEC-A'"
        ).fetchone()[0]

        cursor = self.db.cursor(dictionary=True)
        cursor.execute("""
            INSERT INTO attendance_logs (session_id, student_id, section, scanned_at, status)
            VALUES (%s, 2, 'A', '2026-01-01 10:05:00', 'Present')
        """, (session_a_id,))
        self.db.commit()

        cursor.execute(
            "SELECT COUNT(*) as count FROM attendance_logs WHERE session_id = %s AND section = 'A'",
            (session_a_id,),
        )
        count_a = cursor.fetchone()["count"]

        cursor.execute(
            "SELECT COUNT(*) as count FROM attendance_logs WHERE session_id = %s AND section = 'B'",
            (session_a_id,),
        )
        count_b_in_a = cursor.fetchone()["count"]

        self.assertEqual(count_a, 1)
        self.assertEqual(count_b_in_a, 0, "Section B rows must never appear in a Section A session")
        cursor.close()


class TestSecurityFeatures(_SecurityTestCase):
    """Test security features and access control."""

    def test_invalid_qr_code_rejection(self):
        """REQUIREMENT 6: Test invalid QR code rejection."""
        self.set_role("student", 2)
        response = self.client.post("/api/mark-attendance", json={
            "token": "invalid-token-999",
            "session_id": 99999,
        })
        self.assertEqual(response.status_code, 404)
        data = response.get_json()
        self.assertFalse(data["success"])
        self.assertIn("Invalid", data["message"])

    def test_expired_session_rejection(self):
        """REQUIREMENT 6: Test expired session rejection."""
        expired_time = (datetime.utcnow() - timedelta(hours=1)).strftime("%Y-%m-%d %H:%M:%S")
        self.create_session_row("EXPIRED-001", "expired-token", expired_time)

        self.set_role("student", 2)
        response = self.client.post("/api/mark-attendance", json={
            "token": "expired-token",
            "session_id": self.db.raw.execute("SELECT session_id FROM sessions LIMIT 1").fetchone()[0],
        })
        self.assertEqual(response.status_code, 400)
        data = response.get_json()
        self.assertTrue(data.get("expired"))
        self.assertIn("Expired", data["message"])

    def test_cross_section_mark_attendance_rejected(self):
        """REQUIREMENT 6: A student cannot mark attendance in another section's session."""
        self.db.raw.execute("""
            INSERT INTO users (user_id, name, email, scholar_number, password, role, roll_number, section)
            VALUES (3, 'Sec B Student', 'sec-b@test.invalid', '2611B0046', 'hash', 'student', '046', 'B')
        """)
        self.db.raw.commit()
        self.create_session_row("SEC-A-ONLY", "token-a-only", "2026-12-31 23:59:59", section="A")
        session_id = self.db.raw.execute("SELECT session_id FROM sessions LIMIT 1").fetchone()[0]

        self.set_role("student", 3)  # Section B student
        response = self.client.post("/api/mark-attendance", json={
            "token": "token-a-only",
            "session_id": session_id,
        })
        self.assertEqual(response.status_code, 403)
        self.assertFalse(response.get_json()["success"])
        self.assertEqual(
            self.db.raw.execute("SELECT COUNT(*) FROM attendance_logs").fetchone()[0], 0
        )

    def test_unauthorized_professor_access(self):
        """REQUIREMENT 4 & 6: Test that students cannot access professor endpoints."""
        self.set_role("student", 2)

        response = self.client.get("/api/professor/dashboard")
        self.assertIn(response.status_code, (401, 403))

        response = self.client.post("/api/generate-session", json={"subject_id": 1})
        self.assertEqual(response.status_code, 403)

    def test_unauthorized_student_qr_generation(self):
        """REQUIREMENT 4 & 5: Test that students cannot generate QR codes."""
        self.set_role("student", 2)
        response = self.client.post("/api/generate-session", json={"subject_id": 1})
        self.assertEqual(response.status_code, 403)
        data = response.get_json()
        self.assertFalse(data["success"])
        self.assertIn("Professor", data["message"])

    def test_anonymous_cannot_access_professor_endpoints(self):
        """Unauthenticated requests must be rejected."""
        response = self.client.get("/api/professor/dashboard")
        self.assertIn(response.status_code, (401, 403))
        response = self.client.get("/api/session-attendees/1")
        self.assertIn(response.status_code, (401, 403))


class TestConcurrentRequests(_SecurityTestCase):
    """Test handling of simultaneous requests."""

    def test_simultaneous_attendance_marks(self):
        """REQUIREMENT 6: Test that duplicate attendance marks are handled correctly."""
        self.create_session_row("SIMUL-001", "simul-token", "2026-12-31 23:59:59")
        session_id = self.db.raw.execute("SELECT session_id FROM sessions LIMIT 1").fetchone()[0]

        self.set_role("student", 2)
        # First request succeeds
        response1 = self.client.post("/api/mark-attendance", json={
            "token": "simul-token",
            "session_id": session_id,
        })
        # Immediate duplicate is rejected
        response2 = self.client.post("/api/mark-attendance", json={
            "token": "simul-token",
            "session_id": session_id,
        })

        self.assertEqual(response1.status_code, 200, response1.get_data(as_text=True))
        self.assertEqual(response2.status_code, 409)
        self.assertTrue(response2.get_json().get("already_marked"))
        self.assertEqual(
            self.db.raw.execute("SELECT COUNT(*) FROM attendance_logs").fetchone()[0], 1
        )


if __name__ == "__main__":
    unittest.main()