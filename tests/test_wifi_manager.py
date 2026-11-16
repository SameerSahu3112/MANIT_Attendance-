import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import json
import os
import tempfile
import unittest
from unittest.mock import patch

import wifi_manager


class WifiManagerTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.config_path = os.path.join(self.temp_dir.name, "wifi_config.json")
        self.config_patch = patch.object(wifi_manager, "CONFIG_FILE", self.config_path)
        self.config_patch.start()

    def tearDown(self):
        self.config_patch.stop()
        self.temp_dir.cleanup()

    def write_config(self, **overrides):
        config = wifi_manager.get_default_config()
        config.update(overrides)
        with open(self.config_path, "w", encoding="utf-8") as config_file:
            json.dump(config, config_file)

    def test_configured_subnet_is_the_only_allowlist(self):
        self.write_config(
            allowed_ip_or_subnet="192.168.10.0/24",
            enforce_wifi_restriction=True,
            ip_range={"start": "10.0.0.1", "end": "10.0.0.254"},
        )

        self.assertTrue(wifi_manager.is_client_allowed("192.168.10.24")[0])
        self.assertFalse(wifi_manager.is_client_allowed("10.0.0.24")[0])

    def test_bare_ip_allows_only_that_exact_address(self):
        self.write_config(
            allowed_ip_or_subnet="202.89.79.24",
            enforce_wifi_restriction=True,
        )

        self.assertTrue(wifi_manager.is_client_allowed("202.89.79.24")[0])
        self.assertFalse(wifi_manager.is_client_allowed("202.89.79.25")[0])

    def test_invalid_configured_network_fails_closed(self):
        self.write_config(
            allowed_ip_or_subnet="not-an-ip",
            enforce_wifi_restriction=True,
        )
        with patch.object(wifi_manager, "get_local_ip", return_value="202.89.79.1"):
            self.assertFalse(wifi_manager.is_client_allowed("202.89.79.24")[0])

    def test_normalize_allowed_network(self):
        self.assertEqual(
            wifi_manager.normalize_allowed_network(" 202.89.79.24 "),
            "202.89.79.24/32",
        )
        self.assertEqual(
            wifi_manager.normalize_allowed_network("202.89.79.9/24"),
            "202.89.79.0/24",
        )
        with self.assertRaises(ValueError):
            wifi_manager.normalize_allowed_network("invalid")

    def test_inclusive_ip_range_allowlist(self):
        self.write_config(
            allowed_ip_or_subnet="202.89.79.0-202.89.79.254",
            enforce_wifi_restriction=True,
        )

        for address in ("202.89.79.0", "202.89.79.1", "202.89.79.254"):
            self.assertTrue(wifi_manager.is_client_allowed(address)[0], address)
        for address in ("202.89.78.254", "202.89.79.255", "202.89.80.0"):
            self.assertFalse(wifi_manager.is_client_allowed(address)[0], address)

    def test_ip_range_must_be_valid_ordered_and_same_version(self):
        for value in (
            "202.89.79.255-202.89.79.0",
            "202.89.79.0-2001:db8::1",
            "202.89.79.0-invalid",
        ):
            with self.subTest(value=value), self.assertRaises(ValueError):
                wifi_manager.normalize_allowed_network(value)


if __name__ == "__main__":
    unittest.main()
