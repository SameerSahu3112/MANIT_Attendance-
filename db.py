import os
import sqlite3
from datetime import datetime

from config import Config


class SQLiteCursor:
    """Expose dictionary rows and the placeholder style used across the app."""

    def __init__(self, cursor, dictionary=False):
        self._cursor = cursor
        self._dictionary = dictionary

    def execute(self, sql, params=None):
        sql = sql.replace("%s", "?")
        return self._cursor.execute(sql, tuple(params or ()))

    def executemany(self, sql, params):
        return self._cursor.executemany(sql.replace("%s", "?"), params)

    def _row(self, row):
        if row is None or not self._dictionary:
            return row
        return dict(zip((column[0] for column in self._cursor.description), row))

    def fetchone(self):
        return self._row(self._cursor.fetchone())

    def fetchall(self):
        return [self._row(row) for row in self._cursor.fetchall()]

    @property
    def lastrowid(self):
        return self._cursor.lastrowid

    @property
    def rowcount(self):
        return self._cursor.rowcount

    def close(self):
        self._cursor.close()


class SQLiteConnection:
    def __init__(self, connection):
        self._connection = connection

    def cursor(self, dictionary=False):
        return SQLiteCursor(self._connection.cursor(), dictionary=dictionary)

    def commit(self):
        self._connection.commit()

    def rollback(self):
        self._connection.rollback()

    def close(self):
        self._connection.close()


def get_connection(include_database=True):
    """Open the application's SQLite database. MySQL is not used."""
    path = Config.SQLITE_PATH
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    connection = sqlite3.connect(path, timeout=30)
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA busy_timeout = 30000")
    return SQLiteConnection(connection)


def parse_datetime(value):
    if value is None:
        return None
    if isinstance(value, datetime):
        return value
    text = str(value).strip()
    for fmt in (
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d %H:%M:%S.%f",
        "%Y-%m-%dT%H:%M:%S",
        "%Y-%m-%dT%H:%M:%S.%f",
    ):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    try:
        return datetime.fromisoformat(text)
    except (TypeError, ValueError):
        return None


def init_db():
    """Create the SQLite schema without adding demo accounts or records."""
    statements = [
        """CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY AUTOINCREMENT,
            name VARCHAR(100) NOT NULL,
            email VARCHAR(100) UNIQUE NOT NULL,
            scholar_number VARCHAR(20) UNIQUE DEFAULT NULL,
            password VARCHAR(255) NOT NULL,
            role TEXT NOT NULL CHECK (role IN ('professor', 'student')),
            roll_number VARCHAR(20) UNIQUE DEFAULT NULL,
            department VARCHAR(50) DEFAULT 'Computer Science & Engineering',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )""",
        """CREATE TABLE IF NOT EXISTS subjects (
            subject_id INTEGER PRIMARY KEY AUTOINCREMENT,
            subject_code VARCHAR(20) NOT NULL,
            subject_name VARCHAR(100) NOT NULL,
            professor_id INTEGER NOT NULL,
            semester INTEGER DEFAULT 5,
            FOREIGN KEY (professor_id) REFERENCES users(user_id) ON DELETE CASCADE,
            UNIQUE (professor_id, subject_code)
        )""",
        """CREATE TABLE IF NOT EXISTS sessions (
            session_id INTEGER PRIMARY KEY AUTOINCREMENT,
            subject_id INTEGER NOT NULL,
            session_code VARCHAR(20) NOT NULL,
            token VARCHAR(64) UNIQUE NOT NULL,
            created_at DATETIME NOT NULL,
            expires_at DATETIME NOT NULL,
            status TEXT DEFAULT 'active',
            FOREIGN KEY (subject_id) REFERENCES subjects(subject_id) ON DELETE CASCADE
        )""",
        """CREATE TABLE IF NOT EXISTS attendance_logs (
            log_id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id INTEGER NOT NULL,
            student_id INTEGER NOT NULL,
            scanned_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            status TEXT DEFAULT 'Present',
            UNIQUE (session_id, student_id),
            FOREIGN KEY (session_id) REFERENCES sessions(session_id) ON DELETE CASCADE,
            FOREIGN KEY (student_id) REFERENCES users(user_id) ON DELETE CASCADE
        )""",
        """CREATE TABLE IF NOT EXISTS browser_login_locks (
            user_id INTEGER PRIMARY KEY,
            browser_id VARCHAR(64) NOT NULL,
            signed_in_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
        )""",
        """CREATE TABLE IF NOT EXISTS page_change_logs (
            log_id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id INTEGER,
            student_id INTEGER NOT NULL,
            event_type VARCHAR(50) DEFAULT 'tab_switched',
            detected_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            details VARCHAR(255) DEFAULT '',
            FOREIGN KEY (session_id) REFERENCES sessions(session_id) ON DELETE CASCADE,
            FOREIGN KEY (student_id) REFERENCES users(user_id) ON DELETE CASCADE
        )""",
    ]
    connection = get_connection()
    cursor = connection.cursor()
    try:
        for statement in statements:
            cursor.execute(statement)
        connection.commit()
        print(f"[DATABASE] SQLite ready: {Config.SQLITE_PATH}")
        return True
    except Exception:
        connection.rollback()
        raise
    finally:
        cursor.close()
        connection.close()


if __name__ == "__main__":
    init_db()
