import csv
import importlib
import io
import sqlite3
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from werkzeug.security import generate_password_hash

app_module = importlib.import_module("app")


class SQLiteCursor:
    """Small DB-API wrapper; lastrowid deliberately mimics the PostgreSQL wrapper."""

    def __init__(self, cursor, dictionary=False):
        self._cursor = cursor
        self._dictionary = dictionary

    @property
    def lastrowid(self):
        return None

    @property
    def rowcount(self):
        return self._cursor.rowcount

    def execute(self, sql, params=None):
        self._cursor.execute(sql.replace("%s", "?"), params or ())
        return self

    def _row(self, row):
        if row is None or not self._dictionary:
            return row
        columns = [column[0] for column in self._cursor.description]
        return dict(zip(columns, row))

    def fetchone(self):
        return self._row(self._cursor.fetchone())

    def fetchall(self):
        return [self._row(row) for row in self._cursor.fetchall()]

    def close(self):
        self._cursor.close()


class SQLiteConnection:
    def __init__(self):
        self.raw = sqlite3.connect(":memory:", check_same_thread=False)
        self.raw.execute("PRAGMA foreign_keys = ON")
        self._create_schema()

    def _create_schema(self):
        self.raw.executescript("""
            CREATE TABLE users (
                user_id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT UNIQUE NOT NULL,
                scholar_number TEXT UNIQUE,
                professor_id_code TEXT UNIQUE,
                password TEXT NOT NULL,
                role TEXT NOT NULL,
                roll_number TEXT,
                department TEXT,
                section TEXT DEFAULT 'A',
                verified BOOLEAN NOT NULL DEFAULT 1
            );
            CREATE TABLE subjects (
                subject_id INTEGER PRIMARY KEY AUTOINCREMENT,
                subject_code TEXT NOT NULL,
                subject_name TEXT NOT NULL,
                professor_id INTEGER NOT NULL,
                semester INTEGER DEFAULT 5,
                section TEXT DEFAULT 'A',
                UNIQUE (professor_id, subject_code, section),
                FOREIGN KEY (professor_id) REFERENCES users(user_id) ON DELETE CASCADE
            );
            CREATE TABLE sessions (
                session_id INTEGER PRIMARY KEY AUTOINCREMENT,
                subject_id INTEGER NOT NULL,
                professor_id INTEGER NOT NULL,
                section TEXT DEFAULT 'A',
                session_code TEXT NOT NULL,
                token TEXT UNIQUE NOT NULL,
                created_at TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                status TEXT DEFAULT 'active',
                FOREIGN KEY (subject_id) REFERENCES subjects(subject_id) ON DELETE CASCADE,
                FOREIGN KEY (professor_id) REFERENCES users(user_id) ON DELETE CASCADE
            );
            CREATE TABLE attendance_logs (
                log_id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id INTEGER NOT NULL,
                student_id INTEGER NOT NULL,
                section TEXT DEFAULT 'A',
                scanned_at TEXT,
                status TEXT DEFAULT 'Present',
                UNIQUE (session_id, student_id),
                FOREIGN KEY (session_id) REFERENCES sessions(session_id) ON DELETE CASCADE,
                FOREIGN KEY (student_id) REFERENCES users(user_id) ON DELETE CASCADE
            );
            CREATE TABLE browser_login_locks (
                user_id INTEGER PRIMARY KEY,
                browser_id TEXT NOT NULL,
                signed_in_at TEXT
            );
            CREATE TABLE page_change_logs (
                log_id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id INTEGER,
                student_id INTEGER NOT NULL,
                event_type TEXT,
                detected_at TEXT,
                details TEXT
            );
        """)
        self.raw.commit()

    def cursor(self, dictionary=False):
        return SQLiteCursor(self.raw.cursor(), dictionary=dictionary)

    def commit(self):
        self.raw.commit()

    def rollback(self):
        self.raw.rollback()

    def close(self):
        # Requests share this in-memory connection; tearDown closes the raw connection.
        pass


class LiveSessionStorageTests(unittest.TestCase):
    def setUp(self):
        self.db = SQLiteConnection()
        self.connection_patcher = mock.patch.object(app_module, "get_connection", return_value=self.db)
        self.connection_patcher.start()
        # Snapshot config so other test modules cannot leak state into these tests.
        self._saved_config = {
            key: app_module.app.config.get(key)
            for key in ("TESTING", "ALLOW_JSON_FALLBACK", "ENABLE_DEBUG_ENDPOINTS")
        }
        app_module.app.config.update(TESTING=True, ALLOW_JSON_FALLBACK=True, ENABLE_DEBUG_ENDPOINTS=False)
        self.client = app_module.app.test_client()

    def tearDown(self):
        app_module.app.config.update(self._saved_config)
        self.connection_patcher.stop()
        self.db.raw.close()

    def set_role(self, role, user_id=1):
        with self.client.session_transaction() as session:
            session.clear()
            session["role"] = role
            session["user_id"] = user_id
            if role == "professor":
                session["professor_id_code"] = "PROF-MANIT-TEST"

    def test_session_attendance_live_roster_and_csv_use_real_session_id(self):
        self.db.raw.execute("""
            INSERT INTO users (user_id, name, email, password, role, professor_id_code)
            VALUES (1, 'Test Professor', 'professor@test.invalid', 'hash', 'professor', 'PROF-MANIT-TEST')
        """)
        self.db.raw.execute("""
            INSERT INTO users (user_id, name, email, scholar_number, password, role, roll_number, section)
            VALUES (2, 'Live Student', 'student@test.invalid', '2611C011001', 'hash', 'student', '001', 'A')
        """)
        self.db.raw.execute("""
            INSERT INTO subjects (subject_id, subject_code, subject_name, professor_id, section)
            VALUES (10, 'CS-TEST', 'Testing', 1, 'A')
        """)
        self.db.raw.commit()

        self.set_role("professor")
        with mock.patch.object(app_module, "create_qr_code_data_url", return_value="data:image/png;base64,test"):
            generated = self.client.post("/api/generate-session", json={"subject_id": 10, "section": "A"})

        self.assertEqual(generated.status_code, 200, generated.get_data(as_text=True))
        generated_data = generated.get_json()
        session_id = generated_data["session_id"]
        self.assertIsInstance(session_id, int)
        self.assertEqual(self.db.raw.execute("SELECT COUNT(*) FROM sessions").fetchone()[0], 1)

        self.set_role("student", user_id=2)
        marked = self.client.post("/api/mark-attendance", json={
            "session_id": session_id,
            "token": generated_data["token"],
        })
        self.assertEqual(marked.status_code, 200, marked.get_data(as_text=True))
        self.assertEqual(self.db.raw.execute("SELECT COUNT(*) FROM attendance_logs").fetchone()[0], 1)

        self.set_role("professor")
        roster = self.client.get(f"/api/session-attendees/{session_id}")
        self.assertEqual(roster.status_code, 200)
        self.assertEqual(roster.get_json()["present_count"], 1)

        exported = self.client.get(f"/api/export-attendance/{session_id}")
        self.assertEqual(exported.status_code, 200)
        rows = list(csv.reader(io.StringIO(exported.get_data(as_text=True))))
        header = next(row for row in rows if row and row[0] == "S.No.")
        student_row = next(row for row in rows if "Live Student" in row)
        record = dict(zip(header, student_row))
        self.assertEqual(record["Scholar Number"], "2611C011001")
        self.assertEqual(record["Status"], "Present")
        self.assertNotEqual(record["Verified Scan Time"], "—")

    def test_professor_login_migrates_subjects_but_never_imports_students(self):
        password_hash = generate_password_hash("secret", method="pbkdf2:sha256:1000")
        json_professor = {
            "user_id": 99,
            "name": "Fallback Professor",
            "email": "fallback@test.invalid",
            "password": password_hash,
            "department": "Computer Science & Engineering",
            "professor_id_code": "PROF-MANIT-99",
        }
        json_students = [{
            "name": "Fallback Student",
            "email": "fallback-student@test.invalid",
            "scholar_number": "2611C011002",
            "roll_number": "002",
            "password": password_hash,
            "department": "Computer Science & Engineering",
            "section": "A",
        }]
        json_subject = {
            "subject_id": 7,
            "subject_code": "CS-FALLBACK",
            "subject_name": "Fallback Subject",
            "professor_id": 99,
            "semester": 5,
            "section": "A",
        }

        with mock.patch.object(app_module.professor_store, "find_professor", return_value=json_professor), \
                mock.patch.object(app_module.student_store, "_load", return_value=json_students), \
                mock.patch.object(app_module.subjects_store, "list_subjects", return_value=[json_subject]):
            response = self.client.post("/api/auth/professor/login", json={
                "email": json_professor["email"],
                "password": "secret",
            }, headers={"X-Browser-ID": "test-browser-prof"})

        self.assertEqual(response.status_code, 200, response.get_data(as_text=True))
        professor_id = response.get_json()["user"]["user_id"]
        self.assertIsInstance(professor_id, int)
        # Students must NEVER be imported from the JSON seed roster — the live
        # roster is Neon-only and populated via registration.
        self.assertEqual(self.db.raw.execute("SELECT COUNT(*) FROM users WHERE role = 'student'").fetchone()[0], 0)
        # Legacy subjects for the professor are still migrated.
        subject = self.db.raw.execute("SELECT professor_id FROM subjects WHERE subject_code = 'CS-FALLBACK'").fetchone()
        self.assertEqual(subject[0], professor_id)

    def test_fallback_student_login_returns_database_user_id(self):
        password_hash = generate_password_hash("secret", method="pbkdf2:sha256:1000")
        json_student = {
            "name": "Fallback Student",
            "email": "student-fallback@test.invalid",
            "scholar_number": "2611C011003",
            "roll_number": "003",
            "password": password_hash,
            "department": "Computer Science & Engineering",
            "section": "A",
        }

        with mock.patch.object(app_module.student_store, "find_student", return_value=json_student):
            response = self.client.post("/api/auth/student/login", json={
                "identifier": json_student["scholar_number"],
                "password": "secret",
            }, headers={"X-Browser-ID": "test-browser-student"})

        self.assertEqual(response.status_code, 200, response.get_data(as_text=True))
        user_id = response.get_json()["user"]["user_id"]
        self.assertIsInstance(user_id, int)
        stored_id = self.db.raw.execute(
            "SELECT user_id FROM users WHERE scholar_number = '2611C011003'"
        ).fetchone()[0]
        self.assertEqual(user_id, stored_id)


if __name__ == "__main__":
    unittest.main()
