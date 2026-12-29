"""Tests for seed-roster registration validation and the live-session logout lock.

Hermetic: the database is an in-memory SQLite mock and the authorized roster is
patched, so no real database or data/students.json is required.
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


class RegistrationValidationTests(unittest.TestCase):
    """Unit tests for validate_student_registration (format + roster match)."""

    def setUp(self):
        self.roster = {
            "2611A0001": {"roll_number": "26A001", "section": "A"},
            "2611A0002": {"roll_number": "26A002", "section": "A"},
            "2611J0101": {"roll_number": "26J001", "section": "J"},
        }
        patcher = mock.patch.object(app_module, "load_authorized_roster", return_value=self.roster)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_valid_registration_passes(self):
        ok, msg = app_module.validate_student_registration("26A001", "2611A0001", "A")
        self.assertTrue(ok, msg)

    def test_case_and_whitespace_normalized(self):
        ok, msg = app_module.validate_student_registration(" 26a001 ", "2611a0001", " a ")
        self.assertTrue(ok, msg)

    def test_invalid_roll_format_rejected(self):
        # Structurally invalid roll numbers (no section letter, trailing junk, etc.)
        # must be rejected by the format layer — "115" included.
        for bad in ("115", "261A001", "A26001", "26A00A", "", "26A0011X", "26 001"):
            ok, msg = app_module.validate_student_registration(bad, "2611A0001", "A")
            self.assertFalse(ok, f"{bad!r} should be rejected")
            self.assertIn("format", msg.lower())

    def test_well_formed_but_unofficial_roll_rejected_by_roster(self):
        # "26A1" passes the format layer but is not an official roll number,
        # so the roster-match layer rejects it.
        ok, msg = app_module.validate_student_registration("26A1", "2611A0001", "A")
        self.assertFalse(ok)
        self.assertNotIn("format", msg.lower())

    def test_unknown_scholar_rejected(self):
        ok, msg = app_module.validate_student_registration("26A001", "99999999999", "A")
        self.assertFalse(ok)
        self.assertNotIn("format", msg.lower())

    def test_section_letter_mismatch_rejected(self):
        ok, _ = app_module.validate_student_registration("26J001", "2611J0101", "A")
        self.assertFalse(ok)

    def test_roll_not_matching_record_rejected(self):
        # Scholar 2611A0001 officially has roll 26A001, not 26A002.
        ok, _ = app_module.validate_student_registration("26A002", "2611A0001", "A")
        self.assertFalse(ok)

    def test_record_section_mismatch_rejected(self):
        ok, _ = app_module.validate_student_registration("26A001", "2611A0001", "B")
        self.assertFalse(ok)


class RegisterEndpointTests(unittest.TestCase):
    """The /api/auth/student/register endpoint enforces the validation."""

    def setUp(self):
        self.db = SQLiteConnection()
        self._start(mock.patch.object(app_module, "get_connection", return_value=self.db))
        self._start(mock.patch.object(app_module.wifi_manager, "is_client_allowed", return_value=(True, "test")))
        self._start(mock.patch.object(
            app_module, "load_authorized_roster",
            return_value={"2611A0001": {"roll_number": "26A001", "section": "A"}},
        ))
        self._saved = {k: app_module.app.config.get(k) for k in ("TESTING", "ALLOW_JSON_FALLBACK", "ENABLE_DEBUG_ENDPOINTS")}
        app_module.app.config.update(TESTING=True, ALLOW_JSON_FALLBACK=False, ENABLE_DEBUG_ENDPOINTS=False)
        self.client = app_module.app.test_client()

    def _start(self, patcher):
        patcher.start()
        self.addCleanup(patcher.stop)

    def tearDown(self):
        app_module.app.config.update(self._saved)
        self.db.raw.close()

    def _register(self, payload):
        return self.client.post("/api/auth/student/register", json=payload)

    def test_invalid_roll_rejected_with_400(self):
        res = self._register({
            "name": "Fake", "roll_number": "115", "scholar_number": "2611A0001",
            "email": "fake@stu.manit.ac.in", "section": "A", "password": "secret123",
        })
        self.assertEqual(res.status_code, 400)
        self.assertIn("format", res.get_json()["message"].lower())

    def test_unknown_scholar_rejected_with_400(self):
        res = self._register({
            "name": "Intruder", "roll_number": "26A001", "scholar_number": "00000000000",
            "email": "intruder@stu.manit.ac.in", "section": "A", "password": "secret123",
        })
        self.assertEqual(res.status_code, 400)
        self.assertFalse(res.get_json()["success"])

    def test_valid_registration_creates_student_in_db(self):
        res = self._register({
            "name": "Real Student", "roll_number": "26A001", "scholar_number": "2611A0001",
            "email": "real@stu.manit.ac.in", "section": "A", "password": "secret123",
        })
        self.assertEqual(res.status_code, 200, res.get_data(as_text=True))
        self.assertTrue(res.get_json()["success"])
        cur = self.db.raw.execute(
            "SELECT COUNT(*) FROM users WHERE scholar_number='2611A0001' AND role='student'"
        )
        self.assertEqual(cur.fetchone()[0], 1)

    def test_short_password_rejected_with_400(self):
        # OWASP A07: minimum password length is 8 characters.
        res = self._register({
            "name": "Weak Pass", "roll_number": "26A001", "scholar_number": "2611A0001",
            "email": "weak@stu.manit.ac.in", "section": "A", "password": "abc123",
        })
        self.assertEqual(res.status_code, 400)
        self.assertIn("8 characters", res.get_json()["message"])

    def test_student_registration_skips_email_verification(self):
        # Students register without OTP: the account is active immediately.
        res = self._register({
            "name": "No OTP", "roll_number": "26A001", "scholar_number": "2611A0001",
            "email": "nootp@stu.manit.ac.in", "section": "A", "password": "secret123",
        })
        self.assertEqual(res.status_code, 200, res.get_data(as_text=True))
        body = res.get_json()
        self.assertTrue(body["success"])
        self.assertNotIn("email_verification_required", body)
        cur = self.db.raw.execute(
            "SELECT verified FROM users WHERE scholar_number='2611A0001'"
        )
        self.assertEqual(cur.fetchone()[0], 1)


class EmailDomainRestrictionTests(unittest.TestCase):
    """Only official MANIT email domains may register (@stu.manit.ac.in students,
    @manit.ac.in professors)."""

    def setUp(self):
        self.db = SQLiteConnection()
        self._start(mock.patch.object(app_module, "get_connection", return_value=self.db))
        self._start(mock.patch.object(app_module.wifi_manager, "is_client_allowed", return_value=(True, "test")))
        self._start(mock.patch.object(
            app_module, "load_authorized_roster",
            return_value={"2611A0001": {"roll_number": "26A001", "section": "A"}},
        ))
        self._saved = dict(app_module.app.config)
        app_module.app.config.update(
            TESTING=True,
            ALLOW_JSON_FALLBACK=False,
            ENABLE_DEBUG_ENDPOINTS=False,
            PROFESSOR_REGISTRATION_CODE="FAC-INVITE-TEST",
        )
        self.client = app_module.app.test_client()
        # validate_email_domain reads current_app.config, so unit-level calls
        # need an application context.
        ctx = app_module.app.app_context()
        ctx.push()
        self.addCleanup(ctx.pop)

    def _start(self, patcher):
        patcher.start()
        self.addCleanup(patcher.stop)

    def tearDown(self):
        app_module.app.config.clear()
        app_module.app.config.update(self._saved)
        self.db.raw.close()

    # --- unit level ---

    def test_student_domain_accepted(self):
        ok, _ = app_module.validate_email_domain("someone@stu.manit.ac.in", "student")
        self.assertTrue(ok)

    def test_student_gmail_rejected(self):
        ok, msg = app_module.validate_email_domain("someone@gmail.com", "student")
        self.assertFalse(ok)
        self.assertIn("stu.manit.ac.in", msg)

    def test_professor_domain_accepted(self):
        ok, _ = app_module.validate_email_domain("prof@manit.ac.in", "professor")
        self.assertTrue(ok)

    def test_professor_gmail_rejected(self):
        ok, msg = app_module.validate_email_domain("prof@gmail.com", "professor")
        self.assertFalse(ok)
        self.assertIn("manit.ac.in", msg)

    def test_lookalike_domain_rejected(self):
        # Substring tricks must not sneak past the check.
        ok, _ = app_module.validate_email_domain("x@evil-stu.manit.ac.in", "student")
        self.assertFalse(ok)
        ok, _ = app_module.validate_email_domain("x@stu.manit.ac.in.evil.com", "student")
        self.assertFalse(ok)

    # --- endpoint level ---

    def test_student_register_gmail_rejected_400(self):
        res = self.client.post("/api/auth/student/register", json={
            "name": "Fake", "roll_number": "26A001", "scholar_number": "2611A0001",
            "email": "fake@gmail.com", "section": "A", "password": "secret123",
        })
        self.assertEqual(res.status_code, 400)
        self.assertIn("stu.manit.ac.in", res.get_json()["message"])

    def test_professor_register_gmail_rejected_400(self):
        res = self.client.post("/api/auth/professor/register", json={
            "name": "Fake Prof", "email": "fake@gmail.com",
            "password": "secret123", "registration_code": "FAC-INVITE-TEST",
        })
        self.assertEqual(res.status_code, 400)
        self.assertIn("manit.ac.in", res.get_json()["message"])


class LogoutLockTests(unittest.TestCase):
    """Professors cannot log out while a class QR session timer is running."""

    def setUp(self):
        self.db = SQLiteConnection()
        self._start(mock.patch.object(app_module, "get_connection", return_value=self.db))
        self._start(mock.patch.object(app_module.wifi_manager, "is_client_allowed", return_value=(True, "test")))
        self._saved = {k: app_module.app.config.get(k) for k in ("TESTING", "ALLOW_JSON_FALLBACK")}
        app_module.app.config.update(TESTING=True, ALLOW_JSON_FALLBACK=False)
        self.client = app_module.app.test_client()
        self._seed()

    def _start(self, patcher):
        patcher.start()
        self.addCleanup(patcher.stop)

    def tearDown(self):
        app_module.app.config.update(self._saved)
        self.db.raw.close()

    def _seed(self):
        self.db.raw.execute("""
            INSERT INTO users (user_id, name, email, password, role, professor_id_code)
            VALUES (1, 'Prof', 'prof@test.invalid', 'hash', 'professor', 'PROF-MANIT-1')
        """)
        self.db.raw.execute("""
            INSERT INTO users (user_id, name, email, scholar_number, password, role, roll_number, section)
            VALUES (2, 'Stu', 'stu@test.invalid', '2611A0009', 'hash', 'student', '009', 'A')
        """)
        self.db.raw.execute("""
            INSERT INTO subjects (subject_id, subject_code, subject_name, professor_id, section)
            VALUES (10, 'CS-X', 'X', 1, 'A')
        """)
        self.db.raw.commit()
        self._session_counter = 0

    def _add_session(self, expires_at, status="active"):
        self._session_counter += 1
        self.db.raw.execute("""
            INSERT INTO sessions (subject_id, professor_id, section, session_code, token, created_at, expires_at, status)
            VALUES (10, 1, 'A', ?, ?, '2026-01-01 10:00:00', ?, ?)
        """, (f"CODE{self._session_counter}", f"tok{self._session_counter}",
              expires_at.strftime("%Y-%m-%d %H:%M:%S"), status))
        self.db.raw.commit()

    def _sign_in(self, role, user_id):
        with self.client.session_transaction() as sess:
            sess.clear()
            sess["role"] = role
            sess["user_id"] = user_id
            if role == "professor":
                sess["professor_id_code"] = "PROF-MANIT-1"

    def test_professor_blocked_from_logout_during_live_session(self):
        self._add_session(datetime.utcnow() + timedelta(minutes=1))
        self._sign_in("professor", 1)
        res = self.client.post("/api/auth/logout")
        self.assertEqual(res.status_code, 409)
        self.assertEqual(res.get_json().get("code"), "CLASS_SESSION_ACTIVE")

    def test_professor_can_logout_when_no_session(self):
        self._sign_in("professor", 1)
        res = self.client.post("/api/auth/logout")
        self.assertEqual(res.status_code, 200)
        self.assertTrue(res.get_json()["success"])

    def test_professor_can_logout_after_session_expires(self):
        self._add_session(datetime.utcnow() - timedelta(minutes=1))
        self._sign_in("professor", 1)
        res = self.client.post("/api/auth/logout")
        self.assertEqual(res.status_code, 200)
        self.assertTrue(res.get_json()["success"])

    def test_expired_status_session_does_not_block_logout(self):
        self._add_session(datetime.utcnow() + timedelta(minutes=1), status="expired")
        self._sign_in("professor", 1)
        res = self.client.post("/api/auth/logout")
        self.assertEqual(res.status_code, 200)

    def test_student_can_always_logout(self):
        self._sign_in("student", 2)
        res = self.client.post("/api/auth/logout")
        self.assertEqual(res.status_code, 200)
        self.assertTrue(res.get_json()["success"])


if __name__ == "__main__":
    unittest.main()