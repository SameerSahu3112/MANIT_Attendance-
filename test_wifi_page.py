import re
import unittest
from unittest.mock import patch

from app import app


class WifiBlockedPageTests(unittest.TestCase):
    def test_denied_browser_is_redirected_to_react_blocked_page(self):
        client = app.test_client()
        with patch("app.wifi_manager.is_client_allowed", return_value=(False, "outside range")):
            response = client.get("/")

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/wifi-blocked")

        page = client.get(response.headers["Location"])
        try:
            self.assertEqual(page.status_code, 200)
            self.assertIn(b"/assets/index-", page.data)
            self.assertNotIn(b"Classroom Wi-Fi Required - MANIT Attendance", page.data)
            script_path = re.search(rb'src="([^"]+\.js)"', page.data).group(1).decode()
        finally:
            page.close()

        script = client.get(script_path)
        try:
            self.assertEqual(script.status_code, 200)
        finally:
            script.close()

    def test_blocked_page_assets_and_network_diagnostics_are_available(self):
        client = app.test_client()
        with patch("app.wifi_manager.is_client_allowed", return_value=(False, "outside range")):
            page = client.get("/wifi-blocked")
            diagnostics = client.get("/debug-wifi")

        try:
            self.assertEqual(page.status_code, 200)
        finally:
            page.close()
        try:
            self.assertEqual(diagnostics.status_code, 200)
            self.assertFalse(diagnostics.get_json()["allowed"])
        finally:
            diagnostics.close()

    def test_debug_wifi_uses_client_ip_forwarded_by_render_proxy(self):
        response = app.test_client().get(
            "/debug-wifi",
            headers={"X-Forwarded-For": "203.0.113.99, 198.51.100.42"},
            environ_overrides={"REMOTE_ADDR": "10.0.0.8"},
        )
        try:
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.get_json()["detected_ip"], "198.51.100.42")
        finally:
            response.close()


if __name__ == "__main__":
    unittest.main()
