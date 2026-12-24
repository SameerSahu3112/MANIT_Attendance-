"""Tests for professor-registration access control.

Professor accounts are privileged, so self-registration must ALWAYS require the
faculty invitation code — regardless of environment — and the legacy form route
must never be an alternate path. Hermetic: in-memory SQLite, no real DB.
"""
import importlib
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tests.test_live_session_storage import SQLiteConnection

app_module = importlib.import_module("app")


class ProfessorRegistrationGateTests(unittest.TestCase):
    def setUp(self):
        self.db = SQLiteConnection()
        self._start(mock.patch.object(app_module, "get_connection", return_value=self.db))
        self._start(mock.patch.object(app_module.wifi_manager, "is_client_allowed", return_value=(True, "test")))
        self._saved = {
            k: app_module.app.config.get(k)
            for k in ("TESTING", "ALLOW_JSON_FALLBACK", "PROFESSOR_REGISTRATION_CODE", "ENABLE_DEBUG_ENDPOINTS")
        }
        app_module.app.config.update(TESTING=True, ALLOW_JSON_FALLBACK=False, ENABLE_DEBUG_ENDPOINTS=False)
        self.client = app_module.app.test_client()

    def _start(self, patcher):
        patcher.start()
        self.addCleanup(patcher.stop)

    def tearDown(self):
        app_module.app.config.update(self._saved)
        self.db.raw.close()

    def _register(self, email, code=None):
        payload = {
            "name": "Dr. Test",
            "email": email,
            "department": "Computer Science & Engineering",
            "password": "secret123",
            "confirm_password": "secret123",
        }
        if code is not None:
            payload["registration_code"] = code
        return self.client.post("/api/auth/professor/register", json=payload)

    def test_registration_disabled_when_no_code_configured(self):
        # With no invitation code set, professor self-registration is OFF entirely.
        app_module.app.config["PROFESSOR_REGISTRATION_CODE"] = ""
        res = self._register("blocked@manit.ac.in")
        self.assertEqual(res.status_code, 503)
        self.assertFalse(res.get_json()["success"])
        cur = self.db.raw.execute("SELECT COUNT(*) FROM users WHERE role='professor'")
        self.assertEqual(cur.fetchone()[0], 0)

    def test_missing_code_rejected(self):
        app_module.app.config["PROFESSOR_REGISTRATION_CODE"] = "FAC-SECRET"
        res = self._register("missing-code@manit.ac.in")  # no registration_code sent
        self.assertEqual(res.status_code, 403)

    def test_wrong_code_rejected(self):
        app_module.app.config["PROFESSOR_REGISTRATION_CODE"] = "FAC-SECRET"
        res = self._register("wrong-code@manit.ac.in", code="NOT-THE-CODE")
        self.assertEqual(res.status_code, 403)
        cur = self.db.raw.execute("SELECT COUNT(*) FROM users WHERE role='professor'")
        self.assertEqual(cur.fetchone()[0], 0)

    def test_correct_code_registers_professor(self):
        app_module.app.config["PROFESSOR_REGISTRATION_CODE"] = "FAC-SECRET"
        res = self._register("right-code@manit.ac.in", code="FAC-SECRET")
        self.assertEqual(res.status_code, 200, res.get_data(as_text=True))
        body = res.get_json()
        self.assertTrue(body["success"])
        self.assertTrue(str(body.get("professor_id_code", "")).startswith("PROF-MANIT-"))
        cur = self.db.raw.execute(
            "SELECT COUNT(*) FROM users WHERE role='professor' AND email='right-code@manit.ac.in'"
        )
        self.assertEqual(cur.fetchone()[0], 1)

    def test_legacy_form_route_post_is_disabled(self):
        # The old /professor/register form must not be an alternate bypass.
        app_module.app.config["PROFESSOR_REGISTRATION_CODE"] = "FAC-SECRET"
        res = self.client.post("/professor/register", data={
            "name": "Dr. Bypass", "email": "bypass@manit.ac.in",
            "password": "secret123", "confirm_password": "secret123",
        })
        self.assertEqual(res.status_code, 404)
        cur = self.db.raw.execute("SELECT COUNT(*) FROM users WHERE role='professor'")
        self.assertEqual(cur.fetchone()[0], 0)

    def test_gate_applies_even_when_not_production(self):
        # The whole point: enforcement must not depend on IS_PRODUCTION.
        app_module.app.config["IS_PRODUCTION"] = False
        app_module.app.config["PROFESSOR_REGISTRATION_CODE"] = "FAC-SECRET"
        res = self._register("nonprod@manit.ac.in")  # no code
        self.assertEqual(res.status_code, 403)


if __name__ == "__main__":
    unittest.main()