"""Tests for OTP email verification and the verified-login gate.

Hermetic: in-memory SQLite, and email_service never sends real mail under
TESTING (it logs the OTP instead).
"""
import importlib
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from werkzeug.security import generate_password_hash

from tests.test_live_session_storage import SQLiteConnection
import email_service

app_module = importlib.import_module("app")

PASSWORD = "testpass123"
STU_EMAIL = "otp-stu@stu.manit.ac.in"
STU_SCHOLAR = "2611A9099"
BROWSER = "otp-test-browser"


class EmailVerificationTests(unittest.TestCase):
    def setUp(self):
        self.db = SQLiteConnection()
        self._start(mock.patch.object(app_module, "get_connection", return_value=self.db))
        self._start(mock.patch.object(app_module.wifi_manager, "is_client_allowed", return_value=(True, "test")))
        self._saved = {
            k: app_module.app.config.get(k)
            for k in ("TESTING", "ALLOW_JSON_FALLBACK", "ENABLE_EMAIL_VERIFICATION")
        }
        app_module.app.config.update(TESTING=True, ALLOW_JSON_FALLBACK=False, ENABLE_EMAIL_VERIFICATION=True)
        self.client = app_module.app.test_client()
        self._seed_unverified_student()

    def _start(self, patcher):
        patcher.start()
        self.addCleanup(patcher.stop)

    def tearDown(self):
        app_module.app.config.update(self._saved)
        email_service.clear_otp(STU_EMAIL, "student_registration")
        self.db.raw.close()

    def _seed_unverified_student(self, verified=0):
        self.db.raw.execute("""
            INSERT INTO users (user_id, name, email, scholar_number, password, role, roll_number, section, verified)
            VALUES (50, 'OTP Student', ?, ?, ?, 'student', '999', 'A', ?)
        """, (STU_EMAIL, STU_SCHOLAR, generate_password_hash(PASSWORD, method="pbkdf2:sha256"), verified))
        self.db.raw.commit()

    def _verified(self):
        cur = self.db.raw.execute("SELECT verified FROM users WHERE email=?", (STU_EMAIL,))
        row = cur.fetchone()
        return bool(row[0]) if row else None

    def _login(self):
        return self.client.post("/api/auth/student/login", json={
            "identifier": STU_SCHOLAR, "password": PASSWORD,
        }, headers={"X-Browser-ID": BROWSER})

    # ---- login gating ----

    def test_unverified_student_is_auto_activated_on_login(self):
        # Student email verification was removed: a legacy unverified account
        # is activated on first login instead of being blocked by an OTP gate.
        res = self._login()
        self.assertEqual(res.status_code, 200, res.get_data(as_text=True))
        self.assertTrue(self._verified())

    def test_verified_student_can_log_in(self):
        self.db.raw.execute("UPDATE users SET verified=1 WHERE email=?", (STU_EMAIL,))
        self.db.raw.commit()
        res = self._login()
        self.assertEqual(res.status_code, 200, res.get_data(as_text=True))

    def test_verify_otp_then_login_succeeds(self):
        code = email_service.issue_otp(STU_EMAIL, "student_registration")
        verify = self.client.post("/api/auth/verify-otp", json={
            "email": STU_EMAIL, "code": code, "purpose": "student_registration",
        })
        self.assertEqual(verify.status_code, 200, verify.get_data(as_text=True))
        self.assertTrue(self._verified())
        res = self._login()
        self.assertEqual(res.status_code, 200, res.get_data(as_text=True))

    # ---- OTP verification edge cases ----

    def test_wrong_code_rejected(self):
        email_service.issue_otp(STU_EMAIL, "student_registration")
        res = self.client.post("/api/auth/verify-otp", json={
            "email": STU_EMAIL, "code": "000000", "purpose": "student_registration",
        })
        self.assertEqual(res.status_code, 400)
        self.assertFalse(self._verified())

    def test_invalid_purpose_rejected(self):
        res = self.client.post("/api/auth/verify-otp", json={
            "email": STU_EMAIL, "code": "123456", "purpose": "not_a_purpose",
        })
        self.assertEqual(res.status_code, 400)

    def test_otp_is_single_use(self):
        code = email_service.issue_otp(STU_EMAIL, "student_registration")
        first = self.client.post("/api/auth/verify-otp", json={
            "email": STU_EMAIL, "code": code, "purpose": "student_registration",
        })
        self.assertEqual(first.status_code, 200)
        # Re-using the same code must fail (it was cleared).
        second = self.client.post("/api/auth/verify-otp", json={
            "email": STU_EMAIL, "code": code, "purpose": "student_registration",
        })
        self.assertEqual(second.status_code, 400)

    # ---- resend ----

    def test_resend_otp_for_unverified_account(self):
        res = self.client.post("/api/auth/resend-otp", json={
            "email": STU_EMAIL, "purpose": "student_registration",
        })
        self.assertEqual(res.status_code, 200, res.get_data(as_text=True))
        self.assertTrue(res.get_json()["success"])

    def test_resend_otp_rejected_for_verified_account(self):
        self.db.raw.execute("UPDATE users SET verified=1 WHERE email=?", (STU_EMAIL,))
        self.db.raw.commit()
        res = self.client.post("/api/auth/resend-otp", json={
            "email": STU_EMAIL, "purpose": "student_registration",
        })
        self.assertEqual(res.status_code, 400)

    def test_resend_otp_unknown_email(self):
        res = self.client.post("/api/auth/resend-otp", json={
            "email": "nobody@stu.manit.ac.in", "purpose": "student_registration",
        })
        self.assertEqual(res.status_code, 404)


if __name__ == "__main__":
    unittest.main()