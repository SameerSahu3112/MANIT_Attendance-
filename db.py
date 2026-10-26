import os
import pymysql
from datetime import datetime

from config import Config


class MySQLCursor:
    """Expose dictionary rows and the placeholder style used across the app."""

    def __init__(self, cursor, dictionary=False):
        self._cursor = cursor
        self._dictionary = dictionary

    def execute(self, sql, params=None):
        # PyMySQL uses %s by default, which matches our app's style
        return self._cursor.execute(sql, params or ())

    def executemany(self, sql, params):
        return self._cursor.executemany(sql, params)

    def _row(self, row):
        if row is None or not self._dictionary:
            return row
        if isinstance(row, dict):
            return row
        # PyMySQL cursor.description is the same as mysql-connector
        if self._cursor.description:
            return dict(zip((column[0] for column in self._cursor.description), row))
        return row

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


class MySQLConnection:
    def __init__(self, connection):
        self._connection = connection

    def cursor(self, dictionary=False):
        # PyMySQL has a built-in DictCursor, but we keep the wrapper for consistency
        return MySQLCursor(self._connection.cursor(), dictionary=dictionary)

    def commit(self):
        self._connection.commit()

    def rollback(self):
        self._connection.rollback()

    def close(self):
        self._connection.close()


def get_connection():
    """Open the application's MySQL database using PyMySQL with SSL."""
    try:
        ca_cert = os.environ.get('DB_SSL_CA')
        ssl_config = None
        if ca_cert and os.path.exists(ca_cert):
            ssl_config = {'ca': ca_cert}

        connection = pymysql.connect(
            host=Config.DB_HOST,
            port=Config.DB_PORT,
            user=Config.DB_USER,
            password=Config.DB_PASSWORD,
            database=Config.DB_NAME,
            connect_timeout=10,
            ssl=ssl_config,
            cursorclass=pymysql.cursors.Cursor
        )
        return MySQLConnection(connection)
    except Exception as e:
        print(f"[DATABASE] Error connecting to MySQL: {e}")
        raise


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
    """Create the MySQL schema."""
    statements = [
        """CREATE TABLE IF NOT EXISTS users (
            user_id INT AUTO_INCREMENT PRIMARY KEY,
            name VARCHAR(100) NOT NULL,
            email VARCHAR(100) UNIQUE NOT NULL,
            scholar_number VARCHAR(20) UNIQUE DEFAULT NULL,
            password VARCHAR(255) NOT NULL,
            role VARCHAR(20) NOT NULL CHECK (role IN ('professor', 'student')),
            roll_number VARCHAR(20) UNIQUE DEFAULT NULL,
            department VARCHAR(50) DEFAULT 'Computer Science & Engineering',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )""",
        """CREATE TABLE IF NOT EXISTS subjects (
            subject_id INT AUTO_INCREMENT PRIMARY KEY,
            subject_code VARCHAR(20) NOT NULL,
            subject_name VARCHAR(100) NOT NULL,
            professor_id INT NOT NULL,
            semester INT DEFAULT 5,
            FOREIGN KEY (professor_id) REFERENCES users(user_id) ON DELETE CASCADE,
            UNIQUE (professor_id, subject_code)
        )""",
        """CREATE TABLE IF NOT EXISTS sessions (
            session_id INT AUTO_INCREMENT PRIMARY KEY,
            subject_id INT NOT NULL,
            session_code VARCHAR(20) NOT NULL,
            token VARCHAR(64) UNIQUE NOT NULL,
            created_at DATETIME NOT NULL,
            expires_at DATETIME NOT NULL,
            status VARCHAR(20) DEFAULT 'active',
            FOREIGN KEY (subject_id) REFERENCES subjects(subject_id) ON DELETE CASCADE
        )""",
        """CREATE TABLE IF NOT EXISTS attendance_logs (
            log_id INT AUTO_INCREMENT PRIMARY KEY,
            session_id INT NOT NULL,
            student_id INT NOT NULL,
            scanned_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            status VARCHAR(20) DEFAULT 'Present',
            UNIQUE (session_id, student_id),
            FOREIGN KEY (session_id) REFERENCES sessions(session_id) ON DELETE CASCADE,
            FOREIGN KEY (student_id) REFERENCES users(user_id) ON DELETE CASCADE
        )""",
        """CREATE TABLE IF NOT EXISTS browser_login_locks (
            user_id INT PRIMARY KEY,
            browser_id VARCHAR(64) NOT NULL,
            signed_in_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
        )""",
        """CREATE TABLE IF NOT EXISTS page_change_logs (
            log_id INT AUTO_INCREMENT PRIMARY KEY,
            session_id INT,
            student_id INT NOT NULL,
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
        print(f"[DATABASE] MySQL ready: {Config.DB_NAME} on {Config.DB_HOST}")
        return True
    except Exception as e:
        connection.rollback()
        print(f"[DATABASE] Error initializing MySQL: {e}")
        raise
    finally:
        cursor.close()
        connection.close()


if __name__ == "__main__":
    init_db()
