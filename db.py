import os
import sqlite3
from datetime import datetime
from werkzeug.security import generate_password_hash
from config import Config

try:
    import mysql.connector
    from mysql.connector import Error as MySQLError
    MYSQL_AVAILABLE = True
except ImportError:
    MYSQL_AVAILABLE = False
    MySQLError = Exception

_USE_SQLITE = None  # True if using SQLite, False if using MySQL


class SQLiteCursorWrapper:
    """Wraps sqlite3.Cursor to provide MySQL-connector-like interface."""
    def __init__(self, raw_cursor, dictionary=False):
        self.raw_cursor = raw_cursor
        self.dictionary = dictionary

    def execute(self, sql, params=None):
        sql_conv = sql.replace("%s", "?")
        if params is None:
            return self.raw_cursor.execute(sql_conv)
        return self.raw_cursor.execute(sql_conv, tuple(params))

    def executemany(self, sql, params_list):
        sql_conv = sql.replace("%s", "?")
        return self.raw_cursor.executemany(sql_conv, [tuple(p) for p in params_list])

    def fetchone(self):
        row = self.raw_cursor.fetchone()
        if row is None:
            return None
        if self.dictionary:
            col_names = [d[0] for d in self.raw_cursor.description]
            return dict(zip(col_names, row))
        return row

    def fetchall(self):
        rows = self.raw_cursor.fetchall()
        if self.dictionary and self.raw_cursor.description:
            col_names = [d[0] for d in self.raw_cursor.description]
            return [dict(zip(col_names, r)) for r in rows]
        return rows

    @property
    def lastrowid(self):
        return self.raw_cursor.lastrowid

    def close(self):
        try:
            self.raw_cursor.close()
        except Exception:
            pass


class SQLiteConnWrapper:
    """Wraps sqlite3.Connection to provide MySQL-connector-like interface."""
    def __init__(self, raw_conn):
        self.raw_conn = raw_conn

    def cursor(self, dictionary=False):
        return SQLiteCursorWrapper(self.raw_conn.cursor(), dictionary=dictionary)

    def commit(self):
        self.raw_conn.commit()

    def rollback(self):
        self.raw_conn.rollback()

    def close(self):
        self.raw_conn.close()


def _connect_sqlite():
    """Create a new SQLite connection wrapped for MySQL interface compatibility."""
    conn = sqlite3.connect(Config.SQLITE_PATH)
    conn.execute("PRAGMA foreign_keys = ON;")
    return SQLiteConnWrapper(conn)


def check_mysql_accessible():
    """Attempt a fast test connection to MySQL."""
    if not MYSQL_AVAILABLE:
        return False
    try:
        conn = mysql.connector.connect(
            host=Config.DB_HOST,
            user=Config.DB_USER,
            password=Config.DB_PASSWORD,
            port=Config.DB_PORT,
            connection_timeout=2
        )
        if conn.is_connected():
            conn.close()
            return True
        return False
    except Exception:
        return False


def get_connection(include_database=True):
    """
    Establishes and returns a database connection.
    Attempts MySQL first; falls back gracefully to SQLite if MySQL is unavailable.
    """
    global _USE_SQLITE
    backend = getattr(Config, "DB_BACKEND", "auto")

    # If explicitly configured for SQLite or already determined SQLite
    if backend == "sqlite" or _USE_SQLITE is True or not MYSQL_AVAILABLE:
        _USE_SQLITE = True
        return _connect_sqlite()

    # Try MySQL
    try:
        kwargs = {
            "host": Config.DB_HOST,
            "user": Config.DB_USER,
            "password": Config.DB_PASSWORD,
            "port": Config.DB_PORT,
            "connection_timeout": 3
        }
        if include_database:
            kwargs["database"] = Config.DB_NAME

        conn = mysql.connector.connect(**kwargs)
        _USE_SQLITE = False
        return conn
    except Exception as e:
        if backend == "mysql":
            # If user explicitly mandated mysql-only without fallback
            raise RuntimeError(f"MySQL connection failed: {e}")

        # Auto mode: fall back to SQLite
        _USE_SQLITE = True
        print(f"[DATABASE WARNING] MySQL offline ({e}); using SQLite at {Config.SQLITE_PATH}.")
        return _connect_sqlite()


def parse_datetime(val):
    """Safely parse a datetime value from either MySQL or SQLite into a datetime object."""
    if val is None:
        return None
    if isinstance(val, datetime):
        return val
    s = str(val).strip()
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M:%S.%f", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M:%S.%f"):
        try:
            return datetime.strptime(s, fmt)
        except ValueError:
            continue
    try:
        return datetime.fromisoformat(s)
    except Exception:
        return None


def init_db():
    """Initializes attendance database, tables, and seed data (MySQL with SQLite fallback)."""
    global _USE_SQLITE
    print("[INFO] Initializing Attendance Database...")

    backend = getattr(Config, "DB_BACKEND", "auto")
    if backend == "sqlite":
        _USE_SQLITE = True
        print(f"[DATABASE] Using SQLite database: {Config.SQLITE_PATH}")
        return _init_sqlite()

    if backend == "mysql":
        if not MYSQL_AVAILABLE:
            print("[DATABASE ERROR] DB_BACKEND=mysql requires mysql-connector-python.")
            return False
        _USE_SQLITE = False
        print(f"[DATABASE] Using configured MySQL database: {Config.DB_HOST}:{Config.DB_PORT}/{Config.DB_NAME}")
        return _init_mysql()

    # Auto mode: check MySQL first, fallback to SQLite
    if check_mysql_accessible():
        _USE_SQLITE = False
        print(f"[DATABASE] Connecting to MySQL server at {Config.DB_HOST}:{Config.DB_PORT}...")
        success = _init_mysql()
        if success:
            return True
        print("[DATABASE] MySQL setup encountered an error, falling back to SQLite...")

    _USE_SQLITE = True
    print(f"[DATABASE] Using SQLite database: {Config.SQLITE_PATH}")
    return _init_sqlite()


def _init_sqlite():
    """Initializes SQLite database, schema, and seed data."""
    try:
        conn = sqlite3.connect(Config.SQLITE_PATH)
        conn.execute("PRAGMA foreign_keys = ON;")
        cursor = conn.cursor()

        cursor.executescript("""
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY AUTOINCREMENT,
                name VARCHAR(100) NOT NULL,
                email VARCHAR(100) UNIQUE NOT NULL,
                scholar_number VARCHAR(20) UNIQUE DEFAULT NULL,
                password VARCHAR(255) NOT NULL,
                role VARCHAR(20) NOT NULL CHECK(role IN ('professor', 'student')),
                roll_number VARCHAR(20) UNIQUE DEFAULT NULL,
                department VARCHAR(50) DEFAULT 'Computer Science & Engineering',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS subjects (
                subject_id INTEGER PRIMARY KEY AUTOINCREMENT,
                subject_code VARCHAR(20) NOT NULL,
                subject_name VARCHAR(100) NOT NULL,
                professor_id INTEGER NOT NULL,
                semester INTEGER DEFAULT 5,
                FOREIGN KEY (professor_id) REFERENCES users(user_id) ON DELETE CASCADE,
                UNIQUE (professor_id, subject_code)
            );

            CREATE TABLE IF NOT EXISTS sessions (
                session_id INTEGER PRIMARY KEY AUTOINCREMENT,
                subject_id INTEGER NOT NULL,
                session_code VARCHAR(20) NOT NULL,
                token VARCHAR(64) UNIQUE NOT NULL,
                created_at DATETIME NOT NULL,
                expires_at DATETIME NOT NULL,
                status VARCHAR(20) DEFAULT 'active',
                FOREIGN KEY (subject_id) REFERENCES subjects(subject_id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS attendance_logs (
                log_id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id INTEGER NOT NULL,
                student_id INTEGER NOT NULL,
                scanned_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                status VARCHAR(20) DEFAULT 'Present',
                UNIQUE (session_id, student_id),
                FOREIGN KEY (session_id) REFERENCES sessions(session_id) ON DELETE CASCADE,
                FOREIGN KEY (student_id) REFERENCES users(user_id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS browser_login_locks (
                user_id INTEGER PRIMARY KEY,
                browser_id VARCHAR(64) NOT NULL,
                signed_in_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS page_change_logs (
                log_id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id INTEGER,
                student_id INTEGER NOT NULL,
                event_type VARCHAR(50) DEFAULT 'tab_switched',
                detected_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                details VARCHAR(255) DEFAULT '',
                FOREIGN KEY (session_id) REFERENCES sessions(session_id) ON DELETE CASCADE,
                FOREIGN KEY (student_id) REFERENCES users(user_id) ON DELETE CASCADE
            );
        """)
        conn.commit()

        # Seed professor
        cursor.execute("SELECT user_id FROM users WHERE role = 'professor' LIMIT 1")
        prof = cursor.fetchone()
        if not prof:
            cursor.execute("""
                INSERT INTO users (name, email, password, role, department)
                VALUES (?, ?, ?, 'professor', ?)
            """, (
                "Dr. Bholanath Roy",
                "bholanathroy@manit.ac.in",
                generate_password_hash("prof123", method="pbkdf2:sha256"),
                "Computer Science & Engineering"
            ))
            conn.commit()
            prof_id = cursor.lastrowid
            print("[INFO] Created professor login: bholanathroy@manit.ac.in / prof123")
        else:
            prof_id = prof[0]

        # Seed subjects if none exist
        cursor.execute("SELECT COUNT(*) FROM subjects WHERE professor_id = ?", (prof_id,))
        if cursor.fetchone()[0] == 0:
            cursor.executemany("""
                INSERT INTO subjects (subject_code, subject_name, professor_id, semester)
                VALUES (?, ?, ?, ?)
            """, [
                ("CS-301", "Operating Systems", prof_id, 5),
                ("CS-204", "Data Structures & Algorithms", prof_id, 3),
                ("CS-305", "Database Management Systems", prof_id, 5),
            ])
            conn.commit()
            print("[SUCCESS] Seeded default courses for professor.")

        # Seed demo students
        cursor.execute("SELECT COUNT(*) FROM users WHERE role = 'student'")
        student_count = cursor.fetchone()[0]
        if student_count == 0:
            students_data = [
                ("Sameer Sahu", "sameersahu7c@gmail.com", "2611C011045", "045"),
                ("Rajdeep Singh", "rajdeepsingh5034@gmail.com", "2611C011034", "034"),
                ("Jash Jain", "jashjain@gmail.com", "2611C011028", "028"),
                ("Shivram Patel", "shivram@gmail.com", "2611C011052", "052"),
                ("Harshit Sharma", "harshit@gmail.com", "2611C011019", "019"),
                ("Devendra Verma", "dev@gmail.com", "2611C011015", "015"),
            ]
            for name, email, scholar_number, roll_number in students_data:
                cursor.execute("""
                    INSERT INTO users (name, email, scholar_number, role, roll_number, password, department)
                    VALUES (?, ?, ?, 'student', ?, ?, 'Computer Science & Engineering')
                """, (
                    name,
                    email,
                    scholar_number,
                    roll_number,
                    generate_password_hash(scholar_number, method="pbkdf2:sha256")
                ))
            conn.commit()
            print("[SUCCESS] Seeded demo students in SQLite.")

        cursor.close()
        conn.close()
        print("[SUCCESS] SQLite database initialized successfully.\n")
        return True
    except Exception as e:
        print(f"[ERROR] Failed to initialize SQLite database: {e}")
        return False


def _init_mysql():
    """Initializes MySQL database, schema, and seed data."""
    try:
        conn = mysql.connector.connect(
            host=Config.DB_HOST,
            user=Config.DB_USER,
            password=Config.DB_PASSWORD,
            port=Config.DB_PORT
        )
        cursor = conn.cursor()
        cursor.execute(f"CREATE DATABASE IF NOT EXISTS {Config.DB_NAME} DEFAULT CHARACTER SET utf8mb4;")
        conn.commit()
        cursor.close()
        conn.close()

        db = mysql.connector.connect(
            host=Config.DB_HOST,
            user=Config.DB_USER,
            password=Config.DB_PASSWORD,
            port=Config.DB_PORT,
            database=Config.DB_NAME
        )
        cursor = db.cursor()

        tables = [
            """
            CREATE TABLE IF NOT EXISTS users (
                user_id INT AUTO_INCREMENT PRIMARY KEY,
                name VARCHAR(100) NOT NULL,
                email VARCHAR(100) UNIQUE NOT NULL,
                scholar_number VARCHAR(20) UNIQUE DEFAULT NULL,
                password VARCHAR(255) NOT NULL,
                role ENUM('professor', 'student') NOT NULL,
                roll_number VARCHAR(20) UNIQUE DEFAULT NULL,
                department VARCHAR(50) DEFAULT 'Computer Science & Engineering',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
            """,
            """
            CREATE TABLE IF NOT EXISTS subjects (
                subject_id INT AUTO_INCREMENT PRIMARY KEY,
                subject_code VARCHAR(20) NOT NULL,
                subject_name VARCHAR(100) NOT NULL,
                professor_id INT NOT NULL,
                semester INT DEFAULT 5,
                FOREIGN KEY (professor_id) REFERENCES users(user_id) ON DELETE CASCADE,
                UNIQUE (professor_id, subject_code)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
            """,
            """
            CREATE TABLE IF NOT EXISTS sessions (
                session_id INT AUTO_INCREMENT PRIMARY KEY,
                subject_id INT NOT NULL,
                session_code VARCHAR(20) NOT NULL,
                token VARCHAR(64) UNIQUE NOT NULL,
                created_at DATETIME NOT NULL,
                expires_at DATETIME NOT NULL,
                status ENUM('active', 'expired', 'closed') DEFAULT 'active',
                FOREIGN KEY (subject_id) REFERENCES subjects(subject_id) ON DELETE CASCADE
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
            """,
            """
            CREATE TABLE IF NOT EXISTS attendance_logs (
                log_id INT AUTO_INCREMENT PRIMARY KEY,
                session_id INT NOT NULL,
                student_id INT NOT NULL,
                scanned_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                status ENUM('Present', 'Late', 'Invalid') DEFAULT 'Present',
                UNIQUE KEY unique_session_student (session_id, student_id),
                FOREIGN KEY (session_id) REFERENCES sessions(session_id) ON DELETE CASCADE,
                FOREIGN KEY (student_id) REFERENCES users(user_id) ON DELETE CASCADE
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
            """,
            """
            CREATE TABLE IF NOT EXISTS browser_login_locks (
                user_id INT PRIMARY KEY,
                browser_id VARCHAR(64) NOT NULL,
                signed_in_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
            """,
            """
            CREATE TABLE IF NOT EXISTS page_change_logs (
                log_id INT AUTO_INCREMENT PRIMARY KEY,
                session_id INT,
                student_id INT NOT NULL,
                event_type VARCHAR(50) DEFAULT 'tab_switched',
                detected_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                details VARCHAR(255) DEFAULT '',
                FOREIGN KEY (session_id) REFERENCES sessions(session_id) ON DELETE CASCADE,
                FOREIGN KEY (student_id) REFERENCES users(user_id) ON DELETE CASCADE
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
            """
        ]
        for query in tables:
            cursor.execute(query)

        # Seed professor
        professor_email = "bholanathroy@manit.ac.in"
        cursor.execute("SELECT user_id FROM users WHERE email = %s AND role = 'professor'", (professor_email,))
        professor = cursor.fetchone()
        if professor:
            prof_id = professor[0]
        else:
            cursor.execute("""
                INSERT INTO users (name, email, password, role, department)
                VALUES (%s, %s, %s, 'professor', %s)
            """, (
                "Dr. Bholanath Roy",
                professor_email,
                generate_password_hash("prof123", method="pbkdf2:sha256"),
                "Computer Science & Engineering"
            ))
            prof_id = cursor.lastrowid
            print("[INFO] Created professor login: bholanathroy@manit.ac.in")

        # Seed demo students
        cursor.execute("SELECT COUNT(*) FROM users WHERE role = 'student'")
        student_count = cursor.fetchone()[0]
        if student_count == 0:
            students_data = [
                ("Sameer Sahu", "sameersahu7c@gmail.com", "2611C011045", "045"),
                ("Rajdeep Singh", "rajdeepsingh5034@gmail.com", "2611C011034", "034"),
                ("Jash Jain", "jashjain@gmail.com", "2611C011028", "028"),
                ("Shivram Patel", "shivram@gmail.com", "2611C011052", "052"),
                ("Harshit Sharma", "harshit@gmail.com", "2611C011019", "019"),
                ("Devendra Verma", "dev@gmail.com", "2611C011015", "015"),
            ]
            cursor.executemany("""
                INSERT INTO users (name, email, scholar_number, role, roll_number, password, department)
                VALUES (%s, %s, %s, 'student', %s, %s, %s)
            """, [
                (n, e, s, r, generate_password_hash(s, method="pbkdf2:sha256"), "Computer Science & Engineering")
                for n, e, s, r in students_data
            ])
            print("[SUCCESS] Seeded demo students in MySQL.")

        db.commit()
        cursor.close()
        db.close()
        print("[SUCCESS] MySQL database initialized successfully!\n")
        return True
    except Exception as e:
        print(f"[ERROR] Failed to initialize MySQL: {e}")
        return False


if __name__ == "__main__":
    init_db()
