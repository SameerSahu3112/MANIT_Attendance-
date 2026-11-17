import os
import psycopg2

class _NullCursor:
    def execute(self, *a, **k): return None
    def executemany(self, *a, **k): return None
    def fetchone(self): return None
    def fetchall(self): return []
    @property
    def rowcount(self): return 0
    @property
    def description(self): return None
    def close(self): pass

class _NullConnection:
    def cursor(self, dictionary=False): return _NullCursor()
    def commit(self): pass
    def rollback(self): pass
    def close(self): pass
from psycopg2 import extras
from datetime import datetime

from config import Config


class PostgreSQLCursor:
    """Cursor that exposes dictionary rows and supports %s placeholders."""

    def __init__(self, cursor, dictionary=False):
        self._cursor = cursor
        self._dictionary = dictionary

    def execute(self, sql, params=None):
        # PostgreSQL uses %s placeholders, which matches our app's style
        return self._cursor.execute(sql, params or ())

    def executemany(self, sql, params):
        return self._cursor.executemany(sql, params)

    def _row(self, row):
        if row is None:
            return None
        if not self._dictionary:
            return row
        # Always convert to a plain dict so JSON serialization is consistent
        if isinstance(row, dict):
            return dict(row)
        if self._cursor.description:
            return dict(zip((column[0] for column in self._cursor.description), row))
        return row

    def fetchone(self):
        return self._row(self._cursor.fetchone())

    def fetchall(self):
        return [self._row(row) for row in self._cursor.fetchall()]

    @property
    def lastrowid(self):
        # PostgreSQL doesn't have lastrowid in the same way.
        # The app should ideally use RETURNING id.
        return None

    @property
    def rowcount(self):
        return self._cursor.rowcount

    def close(self):
        self._cursor.close()


class PostgreSQLConnection:
    def __init__(self, connection):
        self._connection = connection

    def cursor(self, dictionary=False):
        # Use DictCursor for dictionary support
        if dictionary:
            return PostgreSQLCursor(self._connection.cursor(cursor_factory=extras.DictCursor), dictionary=True)
        return PostgreSQLCursor(self._connection.cursor(), dictionary=False)

    def commit(self):
        self._connection.commit()

    def rollback(self):
        self._connection.rollback()

    def close(self):
        self._connection.close()


def get_connection():
    """Open connection to PostgreSQL database."""
    db_url = os.environ.get('DATABASE_URL')
    if not db_url:
        raise RuntimeError("DATABASE_URL not found. Please set your PostgreSQL connection string.")

    try:
        # PostgreSQL requires sslmode='require' for hosted databases
        connection = psycopg2.connect(
            db_url,
            sslmode='require'
        )
        return PostgreSQLConnection(connection)
    except Exception as e:
        print(f"[DATABASE] Error connecting to PostgreSQL: {e}")
        return _NullConnection()


def parse_datetime(value):
    if value is None:
        return None
    if isinstance(value, datetime):
        # Strip tzinfo to keep comparisons offset-naive (matches datetime.now())
        return value.replace(tzinfo=None)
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
    """Create the PostgreSQL schema."""
    statements = [
        """CREATE TABLE IF NOT EXISTS users (
            user_id SERIAL PRIMARY KEY,
            name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            scholar_number TEXT UNIQUE DEFAULT NULL,
            professor_id_code TEXT UNIQUE DEFAULT NULL,
            password TEXT NOT NULL,
            role TEXT NOT NULL CHECK (role IN ('professor', 'student')),
            roll_number TEXT DEFAULT NULL,
            department TEXT DEFAULT 'Computer Science & Engineering',
            section TEXT DEFAULT 'A',
            created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
        )""",
        """CREATE TABLE IF NOT EXISTS subjects (
            subject_id SERIAL PRIMARY KEY,
            subject_code TEXT NOT NULL,
            subject_name TEXT NOT NULL,
            professor_id INTEGER NOT NULL,
            semester INTEGER DEFAULT 5,
            section TEXT DEFAULT 'A',
            FOREIGN KEY (professor_id) REFERENCES users(user_id) ON DELETE CASCADE,
            UNIQUE (professor_id, subject_code, section)
        )""",
        """CREATE TABLE IF NOT EXISTS sessions (
            session_id SERIAL PRIMARY KEY,
            subject_id INTEGER NOT NULL,
            professor_id INTEGER NOT NULL,
            section TEXT DEFAULT 'A',
            session_code TEXT NOT NULL,
            token TEXT UNIQUE NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE NOT NULL,
            expires_at TIMESTAMP WITH TIME ZONE NOT NULL,
            status TEXT DEFAULT 'active' CHECK (status IN ('active', 'expired', 'closed')),
            FOREIGN KEY (subject_id) REFERENCES subjects(subject_id) ON DELETE CASCADE,
            FOREIGN KEY (professor_id) REFERENCES users(user_id) ON DELETE CASCADE
        )""",
        """CREATE TABLE IF NOT EXISTS attendance_logs (
            log_id SERIAL PRIMARY KEY,
            session_id INTEGER NOT NULL,
            student_id INTEGER NOT NULL,
            section TEXT DEFAULT 'A',
            scanned_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
            status TEXT DEFAULT 'Present' CHECK (status IN ('Present', 'Late', 'Invalid')),
            UNIQUE (session_id, student_id),
            FOREIGN KEY (session_id) REFERENCES sessions(session_id) ON DELETE CASCADE,
            FOREIGN KEY (student_id) REFERENCES users(user_id) ON DELETE CASCADE
        )""",
        """CREATE TABLE IF NOT EXISTS browser_login_locks (
            user_id INTEGER PRIMARY KEY,
            browser_id TEXT NOT NULL,
            signed_in_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
        )""",
        """CREATE TABLE IF NOT EXISTS page_change_logs (
            log_id SERIAL PRIMARY KEY,
            session_id INTEGER,
            student_id INTEGER NOT NULL,
            event_type TEXT DEFAULT 'tab_switched',
            detected_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
            details TEXT DEFAULT '',
            FOREIGN KEY (session_id) REFERENCES sessions(session_id) ON DELETE CASCADE,
            FOREIGN KEY (student_id) REFERENCES users(user_id) ON DELETE CASCADE
        )""",
    ]

    try:
        connection = get_connection()
        if not connection or isinstance(connection, _NullConnection):
            print("[DATABASE] Skipping schema init: no database connection.")
            return False
        cursor = connection.cursor()
        for statement in statements:
            cursor.execute(statement)
        connection.commit()
        print("[DATABASE] PostgreSQL schema initialized.")
        return True
    except Exception as e:
        print(f"[DATABASE] Error initializing schema: {e}")
        return False
    finally:
        if 'cursor' in locals() and cursor is not None:
            try:
                cursor.close()
            except Exception:
                pass
        if 'connection' in locals() and connection is not None:
            try:
                connection.close()
            except Exception:
                pass


if __name__ == "__main__":
    init_db()
