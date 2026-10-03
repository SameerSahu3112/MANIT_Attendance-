import unittest
from unittest.mock import patch

from app import app


class WifiBlockedPageTests(unittest.TestCase):
    def test_denied_browser_gets_standalone_restriction_page(self):
        client = app.test_client()
        with patch("app.wifi_manager.is_client_allowed", return_value=(False, "outside range")):
            response = client.get("/")

        self.assertEqual(response.status_code, 403)
        self.assertIn(b"Classroom Wi-Fi required", response.data)
        self.assertIn(b"202.89.79.0-202.89.79.254", response.data)
        self.assertNotIn(b"/assets/index-", response.data)
        response.close()

    def test_denied_page_displays_public_ip_from_render_forwarded_chain(self):
        with patch("app.wifi_manager.is_client_allowed", return_value=(False, "outside range")):
            response = app.test_client().get(
                "/",
                headers={"X-Forwarded-For": "202.89.79.43, 10.0.0.12"},
                environ_overrides={"REMOTE_ADDR": "10.0.0.8"},
            )
        try:
            self.assertEqual(response.status_code, 403)
            self.assertIn(b"202.89.79.43", response.data)
            self.assertIn(b"10.0.0.12", response.data)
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

    def test_client_ip_ignores_changing_private_render_proxy_hops(self):
        for private_proxy in ("10.0.0.8", "10.0.0.12", "10.1.3.5"):
            with self.subTest(private_proxy=private_proxy):
                response = app.test_client().get(
                    "/debug-wifi",
                    headers={
                        "X-Forwarded-For": f"202.89.79.43, 10.0.0.8, {private_proxy}"
                    },
                    environ_overrides={"REMOTE_ADDR": private_proxy},
                )
                try:
                    self.assertEqual(response.status_code, 200)
                    self.assertEqual(response.get_json()["detected_ip"], "202.89.79.43")
                    self.assertEqual(
                        response.get_json()["forwarded_for"],
                        f"202.89.79.43, 10.0.0.8, {private_proxy}",
                    )
                finally:
                    response.close()

    def test_client_ip_uses_rightmost_public_forwarded_address(self):
        response = app.test_client().get(
            "/debug-wifi",
            headers={"X-Forwarded-For": "8.8.8.8, 202.89.79.43, 10.0.0.12"},
            environ_overrides={"REMOTE_ADDR": "10.0.0.8"},
        )
        try:
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.get_json()["detected_ip"], "202.89.79.43")
        finally:
            response.close()


if __name__ == "__main__":
    unittest.main()
