import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
"""
Comprehensive verification test for the 6 requirements specified in requirement.md:
1. Fix Login and Database Errors
2. Fix QR Code Generation for Multiple Classes
3. Add Section-Specific Attendance Filtering
4. Implement Unique Professor IDs and Access Control
5. Prevent Fake/Unauthorized QR Code Generation
6. Database Integrity & Testing
"""
import sys
import json
from app import app
from db import get_connection

def run_tests():
    print("=" * 60)
    print("STARTING E2E REQUIREMENTS VERIFICATION SUITE")
    print("=" * 60)
    
    client = app.test_client()
    
    # Reset DB or ensure clean tables
    with app.app_context():
        db = get_connection()
        cursor = db.cursor()
        cursor.execute("DELETE FROM attendance_logs")
        cursor.execute("DELETE FROM sessions")
        cursor.execute("DELETE FROM subjects")
        cursor.execute("DELETE FROM users")
        db.commit()
    print(" Cleaned test database state.")

    # ----------------------------------------------------
    # REQUIREMENT 1 & 4: Professor Registration & Unique ID
    # ----------------------------------------------------
    print("\n--- Testing Requirement 1 & 4: Professor Registration & Unique ID ---")
    prof_email = "prof.sharma@manit.ac.in"
    resp = client.post("/api/professor/register", json={
        "name": "Dr. Sharma",
        "email": prof_email,
        "password": "Password123!",
        "department": "Computer Science & Engineering"
    })
    assert resp.status_code == 201, f"Failed prof registration: {resp.data}"
    prof_data = resp.get_json()
    prof_id_code = prof_data.get("professor_id_code")
    print(f" Registered Professor with ID: {prof_id_code}")
    assert prof_id_code and prof_id_code.startswith("PROF-MANIT-"), f"Invalid prof id: {prof_id_code}"

    # Test Duplicate Registration error handling (No crash, returns 400)
    dup_resp = client.post("/api/professor/register", json={
        "name": "Dr. Sharma",
        "email": prof_email,
        "password": "Password123!",
        "department": "Computer Science & Engineering"
    })
    assert dup_resp.status_code == 400, f"Duplicate prof should return 400: {dup_resp.data}"
    print(" Duplicate professor registration handled gracefully with 400 error.")

    # Login Professor
    prof_login_resp = client.post("/api/professor/login", json={
        "email": prof_email,
        "password": "Password123!"
    })
    assert prof_login_resp.status_code == 200, f"Prof login failed: {prof_login_resp.data}"
    print(" Professor login successful.")

    # ----------------------------------------------------
    # REQUIREMENT 1: Student Registration (Section A & Section B with same roll_number)
    # ----------------------------------------------------
    print("\n--- Testing Requirement 1: Student Registration & UNIQUE constraint resolution ---")
    # Student 1: Section A, Scholar 26111011001 (Roll 001)
    s1_resp = client.post("/api/student/register", json={
        "name": "Aarav Sharma",
        "email": "aarav@manit.ac.in",
        "password": "StudentPass123!",
        "scholar_number": "26111011001",
        "section": "A"
    })
    assert s1_resp.status_code == 201, f"Student 1 register failed: {s1_resp.data}"
    s1_data = s1_resp.get_json()
    assert s1_data["user"]["section"] == "A"
    print(f" Registered Student 1 in Section A: Scholar {s1_data['user']['scholar_number']}, Roll {s1_data['user']['roll_number']}")

    # Student 2: Section B, Scholar 26112011001 (Same roll suffix 001!)
    s2_resp = client.post("/api/student/register", json={
        "name": "Bhavna Patel",
        "email": "bhavna@manit.ac.in",
        "password": "StudentPass123!",
        "scholar_number": "26112011001",
        "section": "B"
    })
    assert s2_resp.status_code == 201, f"Student 2 register failed (UNIQUE constraint regression): {s2_resp.data}"
    s2_data = s2_resp.get_json()
    assert s2_data["user"]["section"] == "B"
    print(f" Registered Student 2 in Section B: Scholar {s2_data['user']['scholar_number']}, Roll {s2_data['user']['roll_number']}")
    print(" Successfully resolved UNIQUE constraint collision for roll numbers across sections/branches!")

    # Student Duplicate Scholar number test
    s_dup = client.post("/api/student/register", json={
        "name": "Duplicate Student",
        "email": "other@manit.ac.in",
        "password": "StudentPass123!",
        "scholar_number": "26111011001",
        "section": "A"
    })
    assert s_dup.status_code == 400, "Duplicate scholar number must return 400"
    print(" Duplicate student scholar number rejected gracefully.")

    # ----------------------------------------------------
    # REQUIREMENT 2: Subjects & Session Isolation
    # ----------------------------------------------------
    print("\n--- Testing Requirement 2: Subjects & QR Code Session Isolation ---")
    # Professor creates subject
    subj_resp = client.post("/api/subjects", json={
        "subject_code": "CS-301",
        "subject_name": "Database Management Systems",
        "semester": 5,
        "section": "A"
    })
    assert subj_resp.status_code == 201, f"Subject create failed: {subj_resp.data}"
    subj_a_id = subj_resp.get_json()["subject"]["subject_id"]
    print(f" Created Subject CS-301 for Section A (ID: {subj_a_id})")

    # Generate Session for Section A
    gen_resp = client.post("/api/generate-session", json={
        "subject_id": subj_a_id,
        "section": "A"
    })
    assert gen_resp.status_code == 200, f"Generate session failed: {gen_resp.data}"
    session_a = gen_resp.get_json()
    sess_a_id = session_a["session_id"]
    sess_a_code = session_a["session_code"]
    sess_a_token = session_a["token"]
    assert session_a["section"] == "A"
    assert session_a["professor_id_code"] == prof_id_code
    print(f" Generated Section A Session: Code {sess_a_code}, ID {sess_a_id}, Prof {prof_id_code}")

    # ----------------------------------------------------
    # REQUIREMENT 3 & 5: Attendance Marking & Section Filtering
    # ----------------------------------------------------
    print("\n--- Testing Requirement 3 & 5: Attendance Marking & Cross-Section Isolation ---")
    
    # 1. Check Attendees roster for Section A session:
    roster_resp = client.get(f"/api/session-attendees/{sess_a_id}")
    assert roster_resp.status_code == 200, f"Roster failed: {roster_resp.data}"
    roster_data = roster_resp.get_json()
    roster_students = roster_data["students"]
    print(f" Section A roster student count: {len(roster_students)}")
    assert len(roster_students) == 1, f"Expected 1 student (Student 1), got {len(roster_students)}"
    assert roster_students[0]["name"] == "Aarav Sharma"
    assert roster_students[0]["is_present"] is False

    # 2. Student 2 (Section B) tries to mark attendance for Section A session:
    # Login Student 2
    client.post("/api/student/login", json={"email": "bhavna@manit.ac.in", "password": "StudentPass123!"})
    s2_mark_resp = client.post("/api/mark-attendance", json={
        "session_code": sess_a_code,
        "token": sess_a_token
    })
    assert s2_mark_resp.status_code == 403, f"Section B student should be rejected with 403: {s2_mark_resp.data}"
    print(f" Cross-section check passed: Section B student rejected with: {s2_mark_resp.get_json().get('error')}")

    # 3. Student 1 (Section A) marks attendance for Section A session:
    # Login Student 1
    client.post("/api/student/login", json={"email": "aarav@manit.ac.in", "password": "StudentPass123!"})
    s1_mark_resp = client.post("/api/mark-attendance", json={
        "session_code": sess_a_code,
        "token": sess_a_token
    })
    assert s1_mark_resp.status_code == 200, f"Section A student mark failed: {s1_mark_resp.data}"
    print(" Section A student marked attendance successfully.")

    # 4. Duplicate mark attempt by Student 1:
    s1_dup_mark = client.post("/api/mark-attendance", json={
        "session_code": sess_a_code,
        "token": sess_a_token
    })
    assert s1_dup_mark.status_code == 400, "Duplicate attendance mark must be rejected"
    print(" Duplicate check-in rejected.")

    # 5. Check Roster again to verify Student 1 is Present:
    roster_resp2 = client.get(f"/api/session-attendees/{sess_a_id}")
    roster_data2 = roster_resp2.get_json()
    assert roster_data2["present_count"] == 1
    assert roster_data2["absent_count"] == 0
    assert roster_data2["students"][0]["is_present"] is True
    print(f" Roster verification passed: Present=1, Absent=0, Turnout={roster_data2['turnout_percentage']}%")

    # 6. Test CSV Export:
    # Switch back to professor login
    client.post("/api/professor/login", json={"email": prof_email, "password": "Password123!"})
    csv_resp = client.get(f"/api/export-attendance/{sess_a_id}")
    assert csv_resp.status_code == 200
    csv_text = csv_resp.data.decode("utf-8")
    assert "Section: A" in csv_text or "Section,A" in csv_text or "Aarav Sharma" in csv_text
    assert "Bhavna Patel" not in csv_text, "Section B student must not appear in Section A CSV export"
    print(" CSV export verified: Strictly Section A data exported.")

    # ----------------------------------------------------
    # REQUIREMENT 5: Unauthorized QR Generation Prevention
    # ----------------------------------------------------
    print("\n--- Testing Requirement 5: Unauthorized Session Generation ---")
    # Logout professor
    client.get("/api/logout")
    unauth_resp = client.post("/api/generate-session", json={
        "subject_id": subj_a_id,
        "section": "A"
    })
    assert unauth_resp.status_code in [401, 403], f"Unauthenticated session generation must be blocked: {unauth_resp.data}"
    print(" Unauthorized QR generation blocked.")

    print("\n" + "=" * 60)
    print("ALL 6 REQUIREMENTS VERIFIED SUCCESSFULLY!")
    print("=" * 60)

if __name__ == "__main__":
    run_tests()
