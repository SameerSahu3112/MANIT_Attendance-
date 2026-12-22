import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import unittest
import json
import tempfile
from unittest.mock import patch

from app import app, get_real_client_ip
import wifi_manager


class WifiBlockedPageTests(unittest.TestCase):
    def test_denied_browser_gets_standalone_restriction_page(self):
        client = app.test_client()
        with patch("app.wifi_manager.is_client_allowed", return_value=(False, "outside range")):
            response = client.get("/")

        self.assertEqual(response.status_code, 403)
        self.assertIn(b"Classroom Wi-Fi required", response.data)
        self.assertNotIn(b"/assets/index-", response.data)
        response.close()

    def test_wifi_password_is_saved_without_trimming(self):
        client = app.test_client()
        exact_password = "  LabPassword@123  "

        with tempfile.TemporaryDirectory() as temp_dir:
            config_path = os.path.join(temp_dir, "wifi_config.json")
            with patch.object(wifi_manager, "CONFIG_FILE", config_path):
                with client.session_transaction() as session:
                    session["role"] = "professor"

                with patch("app.wifi_manager.is_client_allowed", return_value=(True, "test")):
                    response = client.post(
                        "/api/wifi-config",
                        json={"wifi_password": exact_password},
                    )

                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.get_json()["config"]["wifi_password"], exact_password)
                self.assertEqual(wifi_manager.load_wifi_config()["wifi_password"], exact_password)
                response.close()

    def test_denied_page_renders_standalone_without_assets(self):
        with patch("app.wifi_manager.is_client_allowed", return_value=(False, "outside range")):
            response = app.test_client().get(
                "/",
                headers={"X-Forwarded-For": "8.8.8.8, 10.0.0.12"},
                environ_overrides={"REMOTE_ADDR": "10.0.0.8"},
            )
        try:
            self.assertEqual(response.status_code, 403)
            self.assertIn(b"Classroom Wi-Fi required", response.data)
            self.assertNotIn(b"/assets/index-", response.data)
        finally:
            response.close()

    def test_blocked_page_renders_without_assets_and_diagnostics_are_available(self):
        client = app.test_client()
        with patch("app.wifi_manager.is_client_allowed", return_value=(False, "outside range")):
            page = client.get("/wifi-blocked")
            diagnostics = client.get("/debug-wifi")

        try:
            self.assertEqual(page.status_code, 403)
            self.assertIn(b"Classroom Wi-Fi required", page.data)
        finally:
            page.close()
        try:
            self.assertEqual(diagnostics.status_code, 200)
            self.assertFalse(diagnostics.get_json()["allowed"])
        finally:
            diagnostics.close()

    def test_allowed_client_sees_verified_page(self):
        with patch("app.wifi_manager.is_client_allowed", return_value=(True, "inside range")):
            response = app.test_client().get("/wifi-blocked")
        try:
            self.assertEqual(response.status_code, 200)
            self.assertIn(b"Classroom network detected", response.data)
        finally:
            response.close()

    def test_client_ip_ignores_forwarded_headers_from_untrusted_peers(self):
        """Spoofed X-Forwarded-For from a non-proxy peer must never be trusted."""
        with patch.dict(app.config, {"TRUST_PROXY_HEADERS": False}, clear=False):
            with app.test_request_context(
                "/debug-wifi",
                headers={
                    "X-Forwarded-For": "202.89.79.43, 172.68.174.129, 10.29.222.90"
                },
                environ_base={"REMOTE_ADDR": "10.29.222.90"},
            ):
                self.assertEqual(get_real_client_ip(), "10.29.222.90")

    def test_client_ip_prefers_cloudflare_header_only_from_trusted_proxy(self):
        with patch.dict(app.config, {
            "TRUST_PROXY_HEADERS": True,
            "TRUSTED_PROXY_IPS": ("10.0.0.0/8",),
            "TRUST_CLOUDFLARE": True,
        }, clear=False):
            with app.test_request_context(
                "/debug-wifi",
                headers={
                    "CF-Connecting-IP": "202.89.79.43",
                    "X-Forwarded-For": "8.8.8.8, 172.68.174.129, 10.0.0.12",
                },
                environ_base={"REMOTE_ADDR": "10.0.0.8"},
            ):
                self.assertEqual(get_real_client_ip(), "202.89.79.43")

            # The same headers from an untrusted peer must be ignored.
            with app.test_request_context(
                "/debug-wifi",
                headers={
                    "CF-Connecting-IP": "202.89.79.43",
                    "X-Forwarded-For": "8.8.8.8, 172.68.174.129, 203.0.113.9",
                },
                environ_base={"REMOTE_ADDR": "203.0.113.9"},
            ):
                self.assertEqual(get_real_client_ip(), "203.0.113.9")

    def test_known_in_range_visitor_is_allowed_by_gate(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            config_path = os.path.join(temp_dir, "wifi_config.json")
            config = wifi_manager.get_default_config()
            config["allowed_ip_or_subnet"] = "202.89.79.0/24"
            config["enforce_wifi_restriction"] = True
            with open(config_path, "w", encoding="utf-8") as config_file:
                json.dump(config, config_file)

            with patch.object(wifi_manager, "CONFIG_FILE", config_path), \
                    patch.dict(app.config, {
                        "TRUST_PROXY_HEADERS": True,
                        "TRUSTED_PROXY_IPS": ("10.0.0.0/8",),
                        "TRUST_CLOUDFLARE": True,
                    }, clear=False):
                response = app.test_client().get(
                    "/",
                    headers={
                        "CF-Connecting-IP": "202.89.79.43",
                        "X-Forwarded-For": "202.89.79.43, 172.68.174.129, 10.29.222.90",
                    },
                    environ_overrides={"REMOTE_ADDR": "10.29.222.90"},
                )
        try:
            self.assertEqual(response.status_code, 200)
            self.assertNotIn(b"Classroom Wi-Fi required", response.data)
        finally:
            response.close()


if __name__ == "__main__":
    unittest.main()