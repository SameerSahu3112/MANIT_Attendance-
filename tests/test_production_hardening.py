"""Tests for production hardening: health-detail gating, debug-endpoint auth,
security headers, CSP, and request-ID correlation.

These are hermetic: the database and cache are mocked, and the Wi-Fi gate is
stubbed, so no network or real database is touched.
"""
import importlib
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

app_module = importlib.import_module("app")


class ProductionHardeningTests(unittest.TestCase):
    def setUp(self):
        self._saved_config = {
            key: app_module.app.config.get(key)
            for key in ("TESTING", "ENABLE_DEBUG_ENDPOINTS", "HEALTH_CHECK_TOKEN")
        }
        app_module.app.config.update(TESTING=True, ENABLE_DEBUG_ENDPOINTS=False, HEALTH_CHECK_TOKEN="")
        self._wifi = mock.patch.object(
            app_module.wifi_manager, "is_client_allowed", return_value=(True, "test")
        )
        self._wifi.start()
        self.client = app_module.app.test_client()

    def tearDown(self):
        self._wifi.stop()
        app_module.app.config.update(self._saved_config)

    def _sign_in_professor(self):
        with self.client.session_transaction() as sess:
            sess.clear()
            sess["role"] = "professor"
            sess["user_id"] = 1
            sess["professor_id_code"] = "PROF-MANIT-1"

    # ---- /health/ready detail gating ----

    def test_health_ready_hides_internals_from_anonymous(self):
        with mock.patch.object(app_module, "ping_db", return_value=(True, "ok")), \
                mock.patch.object(app_module.cache, "cache_ping", return_value=(True, "redis")):
            res = self.client.get("/health/ready")
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertEqual(data["status"], "ready")
        self.assertNotIn("database", data)
        self.assertNotIn("cache", data)

    def test_health_ready_reveals_internals_to_professor(self):
        self._sign_in_professor()
        with mock.patch.object(app_module, "ping_db", return_value=(True, "ok")), \
                mock.patch.object(app_module.cache, "cache_ping", return_value=(True, "redis")):
            res = self.client.get("/health/ready")
        data = res.get_json()
        self.assertEqual(data.get("database"), "ok")
        self.assertEqual(data.get("cache"), "redis")

    def test_health_ready_reveals_internals_with_valid_token(self):
        app_module.app.config["HEALTH_CHECK_TOKEN"] = "secret-token"
        with mock.patch.object(app_module, "ping_db", return_value=(True, "ok")), \
                mock.patch.object(app_module.cache, "cache_ping", return_value=(True, "redis")):
            good = self.client.get("/health/ready", headers={"X-Health-Token": "secret-token"})
            bad = self.client.get("/health/ready", headers={"X-Health-Token": "wrong-token"})
        self.assertIn("database", good.get_json())
        self.assertNotIn("database", bad.get_json())

    def test_health_ready_reports_degraded_status_code(self):
        with mock.patch.object(app_module, "ping_db", return_value=(False, "error")), \
                mock.patch.object(app_module.cache, "cache_ping", return_value=(True, "redis")):
            res = self.client.get("/health/ready")
        self.assertEqual(res.status_code, 503)
        self.assertEqual(res.get_json()["status"], "degraded")

    # ---- Debug endpoint access control ----

    def test_debug_endpoints_require_professor_when_enabled(self):
        app_module.app.config["ENABLE_DEBUG_ENDPOINTS"] = True
        with mock.patch.object(app_module, "ping_db", return_value=(True, "ok")):
            anon = self.client.get("/debug-db")
            self.assertEqual(anon.status_code, 403)
            self._sign_in_professor()
            prof = self.client.get("/debug-db")
            self.assertEqual(prof.status_code, 200)

    def test_debug_endpoints_404_when_disabled_even_for_professor(self):
        app_module.app.config["ENABLE_DEBUG_ENDPOINTS"] = False
        self._sign_in_professor()
        for path in ("/debug", "/debug-db", "/debug-students", "/debug-users", "/debug-subjects", "/debug-dist"):
            self.assertEqual(self.client.get(path).status_code, 404, path)

    # ---- Security headers, CSP, and request correlation ----

    def test_security_headers_and_csp_present(self):
        res = self.client.get("/health")
        self.assertEqual(res.headers.get("X-Content-Type-Options"), "nosniff")
        self.assertEqual(res.headers.get("X-Frame-Options"), "DENY")
        self.assertEqual(res.headers.get("Cross-Origin-Opener-Policy"), "same-origin")
        self.assertEqual(res.headers.get("Cross-Origin-Resource-Policy"), "same-origin")
        csp = res.headers.get("Content-Security-Policy", "")
        self.assertIn("default-src 'self'", csp)
        self.assertIn("script-src 'self'", csp)
        self.assertIn("frame-ancestors 'none'", csp)

    def test_request_id_generated_and_echoed(self):
        res = self.client.get("/health")
        rid = res.headers.get("X-Request-ID", "")
        self.assertGreaterEqual(len(rid), 16)

    def test_inbound_request_id_is_honored_and_echoed(self):
        res = self.client.get("/health", headers={"X-Request-ID": "trace-me-123"})
        self.assertEqual(res.headers.get("X-Request-ID"), "trace-me-123")

    def test_unsafe_inbound_request_id_is_replaced(self):
        res = self.client.get("/health", headers={"X-Request-ID": "<script>alert(1)</script>"})
        echoed = res.headers.get("X-Request-ID", "")
        self.assertNotEqual(echoed, "<script>alert(1)</script>")
        self.assertGreaterEqual(len(echoed), 16)


if __name__ == "__main__":
    unittest.main()