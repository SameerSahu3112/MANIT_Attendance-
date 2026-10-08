import os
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


def get_connection(include_database=True):
    """
    Establishes and returns a MySQL database connection.
    No SQLite fallback - MySQL only.
    """
    backend = Config.DB_BACKEND
    if backend != "mysql":
        raise RuntimeError(
            f"DB_BACKEND must be set to 'mysql' in .env file. Current value: {backend!r}"
        )

    if not MYSQL_AVAILABLE:
        raise RuntimeError(
            "DB_BACKEND=mysql requires mysql-connector-python, but it is not installed."
        )

    try:
        kwargs = {
            "host": Config.DB_HOST,
            "user": Config.DB_USER,
            "password": Config.DB_PASSWORD,
            "port": Config.DB_PORT,
            "connection_timeout": 5
        }
        if include_database:
            kwargs["database"] = Config.DB_NAME

        conn = mysql.connector.connect(**kwargs)
        return conn
    except Exception as e:
        raise RuntimeError(f"MySQL connection failed: {e}")


def parse_datetime(val):
    """Safely parse a datetime value from MySQL into a datetime object."""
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
    """Initializes attendance database, tables, and seed data (MySQL only)."""
    print("[INFO] Initializing Attendance Database...")

    backend = Config.DB_BACKEND
    if backend != "mysql":
        print(f"[DATABASE ERROR] DB_BACKEND must be set to 'mysql' in .env file. Current value: {backend!r}")
        return False

    if not MYSQL_AVAILABLE:
        print("[DATABASE ERROR] DB_BACKEND=mysql requires mysql-connector-python, but it is not installed.")
        return False

    print(f"[DATABASE] Using configured MySQL database: {Config.DB_HOST}:{Config.DB_PORT}/{Config.DB_NAME}")
    return _init_mysql()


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
                subject_code VARCHAR(20) UNIQUE NOT NULL,
                subject_name VARCHAR(100) NOT NULL,
                professor_id INT NOT NULL,
                semester INT DEFAULT 5,
                FOREIGN KEY (professor_id) REFERENCES users(user_id) ON DELETE CASCADE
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
            """
            ,"""
            CREATE TABLE IF NOT EXISTS browser_login_locks (
                user_id INT PRIMARY KEY,
                browser_id VARCHAR(64) NOT NULL,
                signed_in_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
            """
        ]
        for query in tables:
            cursor.execute(query)

        # Migrate scholar_number column if absent
        cursor.execute("""
            SELECT COUNT(*) FROM information_schema.columns
            WHERE table_schema = %s AND table_name = 'users' AND column_name = 'scholar_number'
        """, (Config.DB_NAME,))
        if cursor.fetchone()[0] == 0:
            cursor.execute("ALTER TABLE users ADD COLUMN scholar_number VARCHAR(20) UNIQUE DEFAULT NULL AFTER email")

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
            print("[SUCCESS] Seeded 6 demo students in MySQL.")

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
