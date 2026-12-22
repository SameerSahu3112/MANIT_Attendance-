"""One-off, idempotent seed of PostgreSQL from the JSON fallback stores.

Copies data/professors.json, data/students.json and data/subjects.json into
the database so that sessions, attendance and the live roster work against
PostgreSQL instead of the JSON fallback. Safe to run repeatedly: existing rows
are skipped via ON CONFLICT DO NOTHING and SERIAL sequences are resynced.

Usage:
    .venv/bin/python scripts/seed_from_json.py
"""
import json
import os
import sys

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)
from dotenv import load_dotenv
load_dotenv(os.path.join(BASE, ".env"))

from db import get_connection, _NullConnection

DATA_DIR = os.path.join(BASE, "data")


def load_json(name):
    path = os.path.join(DATA_DIR, name)
    if not os.path.exists(path):
        return []
    with open(path) as f:
        return json.load(f)


def main():
    db = get_connection()
    if isinstance(db, _NullConnection):
        print("DATABASE_URL is not configured or the database is unreachable.")
        sys.exit(1)

    cursor = db.cursor()

    # 1. Professors
    professors = load_json("professors.json")
    prof_id_by_email = {}
    for prof in professors:
        email = (prof.get("email") or "").strip().lower()
        if not email:
            continue
        cursor.execute("""
            INSERT INTO users (name, email, password, role, department, section, professor_id_code)
            VALUES (%s, %s, %s, 'professor', %s, 'A', %s)
            ON CONFLICT (email) DO NOTHING
        """, (
            prof.get("name") or "Professor",
            email,
            prof.get("password") or "",
            prof.get("department") or "Computer Science & Engineering",
            prof.get("professor_id_code"),
        ))
        cursor.execute("SELECT user_id FROM users WHERE LOWER(email) = %s", (email,))
        row = cursor.fetchone()
        if row:
            prof_id_by_email[email] = row[0]
    print(f"professors synced: {len(prof_id_by_email)}")

    # 2. Students (batched inserts)
    students = load_json("students.json")
    inserted_students = 0
    batch = []
    for student in students:
        scholar = (student.get("scholar_number") or "").strip().upper()
        email = (student.get("email") or "").strip().lower()
        if not scholar or not email or not student.get("password"):
            continue
        batch.append((
            student.get("name") or "Student",
            email,
            student["password"],
            student.get("roll_number") or scholar[-3:],
            scholar,
            student.get("department") or "Computer Science & Engineering",
            (student.get("section") or "A").strip().upper(),
        ))
        if len(batch) >= 100:
            cursor.executemany("""
                INSERT INTO users (name, email, password, role, roll_number, scholar_number, department, section)
                VALUES (%s, %s, %s, 'student', %s, %s, %s, %s)
                ON CONFLICT DO NOTHING
            """, batch)
            inserted_students += len(batch)
            batch = []
    if batch:
        cursor.executemany("""
            INSERT INTO users (name, email, password, role, roll_number, scholar_number, department, section)
            VALUES (%s, %s, %s, 'student', %s, %s, %s, %s)
            ON CONFLICT DO NOTHING
        """, batch)
        inserted_students += len(batch)
    print(f"student rows processed: {inserted_students}")

    # 3. Subjects (mapped to the real DB professor id)
    subjects = load_json("subjects.json")
    for subject in subjects:
        legacy_prof_id = subject.get("professor_id")
        email = None
        for prof in professors:
            if prof.get("user_id") == legacy_prof_id:
                email = (prof.get("email") or "").strip().lower()
                break
        db_prof_id = prof_id_by_email.get(email) if email else None
        if db_prof_id is None:
            # Fall back to the only professor if the mapping is ambiguous
            if len(prof_id_by_email) == 1:
                db_prof_id = next(iter(prof_id_by_email.values()))
        if db_prof_id is None:
            print(f"skipping subject {subject.get('subject_code')}: no matching professor")
            continue
        cursor.execute("""
            INSERT INTO subjects (subject_code, subject_name, professor_id, semester, section)
            VALUES (%s, %s, %s, %s, %s)
            ON CONFLICT (professor_id, subject_code, section) DO NOTHING
        """, (
            subject.get("subject_code"),
            subject.get("subject_name"),
            db_prof_id,
            subject.get("semester") or 5,
            (subject.get("section") or "A").strip().upper(),
        ))
    print(f"subjects processed: {len(subjects)}")

    db.commit()

    # 4. Resync SERIAL sequences so future inserts never collide with seeded ids
    for table, column in (
        ("users", "user_id"),
        ("subjects", "subject_id"),
        ("sessions", "session_id"),
        ("attendance_logs", "log_id"),
        ("page_change_logs", "log_id"),
    ):
        cursor.execute(f"SELECT setval(pg_get_serial_sequence('{table}', '{column}'), COALESCE((SELECT MAX({column}) FROM {table}), 1))")

    db.commit()

    # 5. Report
    for table in ("users", "subjects", "sessions", "attendance_logs"):
        cursor.execute(f"SELECT COUNT(*) FROM {table}")
        print(f"{table}: {cursor.fetchone()[0]} rows")
    cursor.execute("SELECT UPPER(TRIM(section)) AS section, COUNT(*) FROM users WHERE role='student' GROUP BY 1 ORDER BY 1")
    print("students per section:", cursor.fetchall())

    cursor.close()
    db.close()
    print("Seed complete.")


if __name__ == "__main__":
    main()