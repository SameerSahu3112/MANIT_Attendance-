import os
import threading
import logging
from datetime import datetime, timezone
from urllib.parse import urlsplit

import psycopg2
from psycopg2 import extras, pool

from config import Config

logger = logging.getLogger(__name__)


class _NullCursor:
    def execute(self, *a, **k): return None
    def executemany(self, *a, **k): return None
    def fetchone(self): return None
    def fetchall(self): return []
    @property
    def lastrowid(self): return None
    @property
    def rowcount(self): return 0
    @property
    def description(self): return None
    def close(self): pass


class _NullConnection:
    def __bool__(self):
        return False
    def cursor(self, dictionary=False): return _NullCursor()
    def commit(self): pass
    def rollback(self): pass
    def close(self): pass


class PostgreSQLCursor:
    """Cursor that exposes dictionary rows and supports %s placeholders."""

    def __init__(self, cursor, dictionary=False):
        self._cursor = cursor
        self._dictionary = dictionary

    def execute(self, sql, params=None):
        return self._cursor.execute(sql, params or ())

    def executemany(self, sql, params):
        return self._cursor.executemany(sql, params)

    def _row(self, row):
        if row is None:
            return None
        if not self._dictionary:
            return row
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
        return None

    @property
    def rowcount(self):
        return self._cursor.rowcount

    @property
    def description(self):
        return self._cursor.description

    def close(self):
        self._cursor.close()


class PostgreSQLConnection:
    """Wrapper that returns pooled connections cleanly on close()."""

    def __init__(self, connection, connection_pool=None):
        self._connection = connection
        self._pool = connection_pool
        self._released = False

    def cursor(self, dictionary=False):
        if dictionary:
            return PostgreSQLCursor(
                self._connection.cursor(cursor_factory=extras.DictCursor),
                dictionary=True,
            )
        return PostgreSQLCursor(self._connection.cursor(), dictionary=False)

    def commit(self):
        self._connection.commit()

    def rollback(self):
        if not self._connection.closed:
            self._connection.rollback()

    def close(self):
        if self._released:
            return
        self._released = True
        if self._pool is not None:
            try:
                is_closed = self._connection.closed != 0
                if not is_closed:
                    try:
                        self._connection.rollback()
                    except Exception:
                        is_closed = True
                self._pool.putconn(self._connection, close=is_closed)
                return
            except Exception as exc:
                logger.warning("Failed returning DB connection to pool: %s", exc)
        try:
            if not self._connection.closed:
                self._connection.close()
        except Exception:
            pass


_pool = None
_pool_dsn = None
_pool_lock = threading.Lock()


def _resolve_sslmode(db_url):
    configured = os.environ.get("DATABASE_SSLMODE")
    if configured:
        return configured.strip()
    try:
        host = (urlsplit(db_url).hostname or "").lower()
    except Exception:
        host = ""
    if host in ("localhost", "127.0.0.1", "postgres", "db"):
        return "prefer"
    return Config.DATABASE_SSLMODE or "require"


def _get_pool(db_url):
    global _pool, _pool_dsn
    if _pool is not None and _pool_dsn == db_url and not _pool.closed:
        return _pool
    with _pool_lock:
        if _pool is not None and _pool_dsn == db_url and not _pool.closed:
            return _pool
        if _pool is not None and not _pool.closed:
            try:
                _pool.closeall()
            except Exception:
                pass
        sslmode = _resolve_sslmode(db_url)
        min_conn = max(1, int(getattr(Config, "DB_POOL_MIN", 1)))
        max_conn = max(min_conn, int(getattr(Config, "DB_POOL_MAX", 15)))
        timeout = max(3, int(getattr(Config, "DATABASE_CONNECT_TIMEOUT", 10)))
        _pool = pool.ThreadedConnectionPool(
            minconn=min_conn,
            maxconn=max_conn,
            dsn=db_url,
            sslmode=sslmode,
            connect_timeout=timeout,
            options="-c timezone=UTC",
        )
        _pool_dsn = db_url
        logger.info("PostgreSQL connection pool initialized (min=%d, max=%d, sslmode=%s)", min_conn, max_conn, sslmode)
        return _pool


def close_pool():
    global _pool, _pool_dsn
    with _pool_lock:
        if _pool is not None and not _pool.closed:
            _pool.closeall()
        _pool = None
        _pool_dsn = None


def _borrow(db_url):
    connection_pool = _get_pool(db_url)
    connection = connection_pool.getconn()
    # Verify stale pooled connections transparently.
    if connection.closed != 0:
        connection_pool.putconn(connection, close=True)
        connection = connection_pool.getconn()
    return PostgreSQLConnection(connection, connection_pool=connection_pool)


def get_connection():
    """Borrow a pooled connection to PostgreSQL (returns _NullConnection if unreachable)."""
    db_url = os.environ.get("DATABASE_URL")
    if not db_url:
        if Config.IS_PRODUCTION:
            logger.error("DATABASE_URL is not configured in production.")
        return _NullConnection()

    try:
        return _borrow(db_url)
    except Exception as exc:
        logger.warning("[DATABASE] Connection attempt failed, retrying once: %s", exc)
        # One retry absorbs transient failures (e.g. serverless DB cold starts).
        try:
            return _borrow(db_url)
        except Exception as retry_exc:
            logger.error("[DATABASE] Error acquiring PostgreSQL connection: %s", retry_exc)
            return _NullConnection()


def ping_db():
    """Fast database readiness check for /health/ready."""
    conn = get_connection()
    if isinstance(conn, _NullConnection):
        return False, "unavailable"
    cursor = None
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT 1")
        cursor.fetchone()
        return True, "ok"
    except Exception as exc:
        logger.error("[DATABASE] Health check failed: %s", exc)
        return False, "error"
    finally:
        if cursor is not None:
            try:
                cursor.close()
            except Exception:
                pass
        conn.close()


def utc_now():
    """Return current UTC time as a naive datetime for consistent comparisons."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def parse_datetime(value):
    """Parse DB/JSON timestamps into naive UTC datetimes for safe comparisons."""
    if value is None:
        return None
    if isinstance(value, datetime):
        if value.tzinfo is not None:
            return value.astimezone(timezone.utc).replace(tzinfo=None)
        return value
    text = str(value).strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
        if parsed.tzinfo is not None:
            return parsed.astimezone(timezone.utc).replace(tzinfo=None)
        return parsed
    except (TypeError, ValueError):
        pass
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
    return None


def init_db():
    """Create the PostgreSQL schema and performance indexes."""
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
            verified BOOLEAN NOT NULL DEFAULT TRUE,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
        )""",
        # Add the verified column to databases created before email verification
        # existed. DEFAULT TRUE keeps pre-existing accounts able to sign in; new
        # registrations explicitly set verified = FALSE until OTP-confirmed.
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS verified BOOLEAN NOT NULL DEFAULT TRUE",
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
        # Performance indexes for live polling, section filtering, and history
        "CREATE INDEX IF NOT EXISTS idx_users_role_section ON users (role, UPPER(TRIM(section)))",
        "CREATE INDEX IF NOT EXISTS idx_users_roll_number ON users (roll_number)",
        "CREATE INDEX IF NOT EXISTS idx_subjects_professor ON subjects (professor_id)",
        "CREATE INDEX IF NOT EXISTS idx_sessions_professor_created ON sessions (professor_id, created_at DESC)",
        "CREATE INDEX IF NOT EXISTS idx_sessions_subject_section_status ON sessions (subject_id, UPPER(TRIM(section)), status)",
        "CREATE INDEX IF NOT EXISTS idx_sessions_code_status ON sessions (session_code, status)",
        "CREATE INDEX IF NOT EXISTS idx_attendance_logs_session ON attendance_logs (session_id)",
        "CREATE INDEX IF NOT EXISTS idx_attendance_logs_student_scanned ON attendance_logs (student_id, scanned_at DESC)",
        "CREATE INDEX IF NOT EXISTS idx_page_change_logs_session_student ON page_change_logs (session_id, student_id, detected_at DESC)",
    ]

    connection = None
    cursor = None
    try:
        connection = get_connection()
        if not connection or isinstance(connection, _NullConnection):
            logger.warning("[DATABASE] Skipping schema init: no database connection.")
            return False
        cursor = connection.cursor()
        for statement in statements:
            cursor.execute(statement)
        connection.commit()
        logger.info("[DATABASE] PostgreSQL schema and indexes initialized.")
        return True
    except Exception as exc:
        if connection is not None:
            try:
                connection.rollback()
            except Exception:
                pass
        logger.error("[DATABASE] Error initializing schema: %s", exc)
        return False
    finally:
        if cursor is not None:
            try:
                cursor.close()
            except Exception:
                pass
        if connection is not None:
            try:
                connection.close()
            except Exception:
                pass


if __name__ == "__main__":
    init_db()
