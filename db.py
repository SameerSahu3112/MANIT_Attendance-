from datetime import datetime

import mysql.connector
from mysql.connector import Error as MySQLError

from config import Config


def get_connection(include_database=True):
    """Return a MySQL connection; fail explicitly when MySQL is unavailable."""
    kwargs = {
        "host": Config.DB_HOST,
        "user": Config.DB_USER,
        "password": Config.DB_PASSWORD,
        "port": Config.DB_PORT,
        "connection_timeout": 5,
    }
    if include_database:
        kwargs["database"] = Config.DB_NAME
    try:
        return mysql.connector.connect(**kwargs)
    except MySQLError as exc:
        error_code = getattr(exc, "errno", "unknown")
        error_message = getattr(exc, "msg", "connection details unavailable")
        raise RuntimeError(
            f"MySQL connection failed for database '{Config.DB_NAME}'. "
            f"MySQL error {error_code}: {error_message}. Check the Render service's "
            "DB_HOST, DB_PORT, DB_USER, DB_PASSWORD, and DB_NAME settings."
        ) from exc


def parse_datetime(value):
    """Parse a datetime returned by MySQL, tolerating common string formats."""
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
    """Create the MySQL schema. The database itself must already exist."""
    statements = [
        """CREATE TABLE IF NOT EXISTS users (
            user_id INT AUTO_INCREMENT PRIMARY KEY,
            name VARCHAR(100) NOT NULL,
            email VARCHAR(100) UNIQUE NOT NULL,
            scholar_number VARCHAR(20) UNIQUE DEFAULT NULL,
            password VARCHAR(255) NOT NULL,
            role ENUM('professor', 'student') NOT NULL,
            roll_number VARCHAR(20) UNIQUE DEFAULT NULL,
            department VARCHAR(50) DEFAULT 'Computer Science & Engineering',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
        """CREATE TABLE IF NOT EXISTS subjects (
            subject_id INT AUTO_INCREMENT PRIMARY KEY,
            subject_code VARCHAR(20) NOT NULL,
            subject_name VARCHAR(100) NOT NULL,
            professor_id INT NOT NULL,
            semester INT DEFAULT 5,
            FOREIGN KEY (professor_id) REFERENCES users(user_id) ON DELETE CASCADE,
            UNIQUE (professor_id, subject_code)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
        """CREATE TABLE IF NOT EXISTS sessions (
            session_id INT AUTO_INCREMENT PRIMARY KEY,
            subject_id INT NOT NULL,
            session_code VARCHAR(20) NOT NULL,
            token VARCHAR(64) UNIQUE NOT NULL,
            created_at DATETIME NOT NULL,
            expires_at DATETIME NOT NULL,
            status ENUM('active', 'expired', 'closed') DEFAULT 'active',
            FOREIGN KEY (subject_id) REFERENCES subjects(subject_id) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
        """CREATE TABLE IF NOT EXISTS attendance_logs (
            log_id INT AUTO_INCREMENT PRIMARY KEY,
            session_id INT NOT NULL,
            student_id INT NOT NULL,
            scanned_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            status ENUM('Present', 'Late', 'Invalid') DEFAULT 'Present',
            UNIQUE KEY unique_session_student (session_id, student_id),
            FOREIGN KEY (session_id) REFERENCES sessions(session_id) ON DELETE CASCADE,
            FOREIGN KEY (student_id) REFERENCES users(user_id) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
        """CREATE TABLE IF NOT EXISTS browser_login_locks (
            user_id INT PRIMARY KEY,
            browser_id VARCHAR(64) NOT NULL,
            signed_in_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
        """CREATE TABLE IF NOT EXISTS page_change_logs (
            log_id INT AUTO_INCREMENT PRIMARY KEY,
            session_id INT,
            student_id INT NOT NULL,
            event_type VARCHAR(50) DEFAULT 'tab_switched',
            detected_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            details VARCHAR(255) DEFAULT '',
            FOREIGN KEY (session_id) REFERENCES sessions(session_id) ON DELETE CASCADE,
            FOREIGN KEY (student_id) REFERENCES users(user_id) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    ]
    conn = get_connection()
    cursor = conn.cursor()
    try:
        for statement in statements:
            cursor.execute(statement)
        conn.commit()
        print(f"[DATABASE] MySQL ready: {Config.DB_NAME}")
        return True
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close()
        conn.close()


if __name__ == "__main__":
    init_db()
