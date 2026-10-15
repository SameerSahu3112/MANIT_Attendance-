import unittest

from werkzeug.security import generate_password_hash

from auth_utils import password_matches


class PasswordStorageTests(unittest.TestCase):
    def test_hashed_password_matches_exact_input(self):
        password = "  professor pass  "
        stored = generate_password_hash(password, method="pbkdf2:sha256")

        self.assertNotEqual(stored, password)
        self.assertTrue(password_matches(stored, password))
        self.assertFalse(password_matches(stored, password.strip()))

    def test_legacy_plain_password_matches(self):
        self.assertTrue(password_matches("legacy-demo-password", "legacy-demo-password"))
        self.assertFalse(password_matches("legacy-demo-password", "wrong-password"))


if __name__ == "__main__":
    unittest.main()
