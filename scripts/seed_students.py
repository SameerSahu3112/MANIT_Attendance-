"""Seed students from the I Sem elective allotment PDF into the PostgreSQL DB.

Usage:
    DATABASE_URL=postgresql://... .venv/bin/python scripts/seed_students.py

Default password for every seeded student = their scholar number.
"""
import os, sys, re
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from dotenv import load_dotenv
load_dotenv()
import pdfplumber
from werkzeug.security import generate_password_hash
from db import get_connection

PDF = "/Users/manojsahu/Desktop/I Sem Allotment of Electives 2026-27 Final1.pdf"
DEFAULT_PASSWORD_MODE = "scholar"  # 'scholar' or a fixed string

def parse_rows():
    pdf = pdfplumber.open(PDF)
    rows = []
    for page in pdf.pages:
        for table in page.extract_tables():
            for r in table:
                vals = [str(x).strip() for x in r if x is not None and str(x).strip()]
                if not vals or vals[0] in ("", "S.No.") or vals[0].startswith("S.No") or "Roll No" in vals:
                    continue
                if len(vals) == 7:
                    # sno, roll, name, scholar, program, section, elective
                    _, roll, name, scholar, program, section, _ = vals
                elif len(vals) == 6:
                    # sno, name, scholar, program, section, elective (B.Arch, no roll)
                    _, name, scholar, program, section, _ = vals
                    roll = None
                else:
                    continue
                name = re.sub(r"\s+", " ", name).strip()
                scholar = scholar.strip()
                section = section.strip().upper().replace(" (ARCH)", "").strip()
                roll = (roll or "").strip() or None
                if not scholar or not name:
                    continue
                rows.append((roll, name, scholar, program.strip(), section))
    return rows

def main():
    rows = parse_rows()
    print(f"Parsed {len(rows)} students from PDF")
    if "--dry-run" in sys.argv:
        for r in rows[:10]:
            print(r)
        print("... (dry run, no DB writes)")
        return

    db = get_connection()
    if not db:
        print("ERROR: cannot connect to database. Set DATABASE_URL.")
        sys.exit(1)

    cur = db.cursor()
    inserted = 0
    skipped = 0
    for roll, name, scholar, program, section in rows:
        email = f"{roll.lower() if roll else scholar}@stu.manit.ac.in"
        password = scholar if DEFAULT_PASSWORD_MODE == "scholar" else "Manit@2026"
        pw_hash = generate_password_hash(password, method="pbkdf2:sha256:10000")
        roll_number = roll if roll else (scholar[-3:] if len(scholar) >= 3 else scholar)
        try:
            cur.execute("""
                INSERT INTO users (name, email, password, role, roll_number, scholar_number, department, section)
                VALUES (%s, %s, %s, 'student', %s, %s, %s, %s)
                ON CONFLICT (scholar_number) DO NOTHING
            """, (name, email, pw_hash, roll_number, scholar, program, section))
            if cur.rowcount and cur.rowcount > 0:
                inserted += 1
            else:
                skipped += 1
        except Exception as e:
            print(f"  skip {scholar}: {e}")
            db.rollback()
            skipped += 1
    db.commit()
    cur.close()
    db.close()
    print(f"Inserted: {inserted}, Skipped (dup): {skipped}")

if __name__ == "__main__":
    main()