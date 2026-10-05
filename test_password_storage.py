import os
import tempfile
import unittest
from unittest.mock import patch

from app import app, password_matches
from config import Config
import db


class PasswordStorageTests(unittest.TestCase):
    def test_registration_stores_hash_and_verifies_exact_password(self):
        original_sqlite_path = Config.SQLITE_PATH
        original_backend = Config.DB_BACKEND
        original_sqlite_state = db._USE_SQLITE

        with tempfile.TemporaryDirectory() as temp_dir:
            Config.SQLITE_PATH = os.path.join(temp_dir, "nested", "attendance.db")
            Config.DB_BACKEND = "sqlite"
            db._USE_SQLITE = None
            try:
                self.assertTrue(db.init_db())
                exact_password = "  student pass  "
                client = app.test_client()

                with patch("app.wifi_manager.is_client_allowed", return_value=(True, "test")):
                    register_response = client.post(
                        "/api/auth/student/register",
                        json={
                            "name": "Test Student",
                            "scholar_number": "2611C019876",
                            "email": "exact-password@example.com",
                            "password": exact_password,
                            "confirm_password": exact_password,
                        },
                    )
                    self.assertEqual(register_response.status_code, 200)

                    login_response = client.post(
                        "/api/auth/student/login",
                        json={
                            "identifier": "2611C019876",
                            "password": exact_password,
                        },
                    )
                    self.assertEqual(login_response.status_code, 200)
                    self.assertTrue(login_response.get_json()["success"])

                    wrong_password_response = client.post(
                        "/api/auth/student/login",
                        json={
                            "identifier": "2611C019876",
                            "password": exact_password.strip(),
                        },
                    )
                    self.assertEqual(wrong_password_response.status_code, 401)

                connection = db.get_connection()
                cursor = connection.cursor(dictionary=True)
                cursor.execute(
                    "SELECT password FROM users WHERE email = %s",
                    ("exact-password@example.com",),
                )
                stored_password = cursor.fetchone()["password"]
                cursor.close()
                connection.close()

                self.assertNotEqual(stored_password, exact_password)
                self.assertTrue(password_matches(stored_password, exact_password))
            finally:
                Config.SQLITE_PATH = original_sqlite_path
                Config.DB_BACKEND = original_backend
                db._USE_SQLITE = original_sqlite_state


if __name__ == "__main__":
    unittest.main()
