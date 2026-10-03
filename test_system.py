from app import app
from db import init_db
import wifi_manager
import os
import tempfile


def _run_tests():
    print("--- 1. Testing Database & Schema Initialization ---")
    assert init_db(), "Database initialization failed"
    print("✓ Database initialized successfully")

    print("\n--- 2. Testing Wi-Fi Manager ---")
    info = wifi_manager.get_network_summary()
    assert "wifi_ssid" in info and "wifi_password" in info
    print(f"✓ Wi-Fi Config: SSID={info['wifi_ssid']}, Subnet={info['effective_subnet']}")

    allowed, reason = wifi_manager.is_client_allowed("127.0.0.1")
    assert allowed, f"Configured test IP should be allowed: {reason}"
    print("✓ Configured test IP allowed")

    client = app.test_client()
    spoofed = client.get(
        "/",
        headers={"X-Forwarded-For": "202.89.79.43"},
        environ_overrides={"REMOTE_ADDR": "202.89.79.43"},
    )
    assert spoofed.status_code == 403, "Client-supplied forwarding headers must not bypass the IP allowlist"

    print("\n--- 3. Testing Landing Page & Auth Routes ---")
    res = client.get("/")
    assert res.status_code == 200, f"Landing page failed: {res.status_code}"
    assert b"Faculty / Professor Portal" in res.data or b"Professor Portal" in res.data
    assert b"Student Portal" in res.data
    print("✓ Landing page rendered with separate portals")

    res = client.get("/professor/auth")
    assert res.status_code == 200
    assert b"Faculty Portal" in res.data
    print("✓ Professor auth page (Login/Register) rendered")

    res = client.get("/student/auth")
    assert res.status_code == 200
    assert b"Student Portal" in res.data
    print("✓ Student auth page (Login/Register) rendered")

    print("\n--- 4. Testing Professor Registration & Login ---")
    import time
    ts = int(time.time()) % 10000
    test_prof_email = f"testprof{ts}@manit.ac.in"
    res = client.post("/professor/register", data={
        "name": f"Dr. Test Professor {ts}",
        "email": test_prof_email,
        "department": "Computer Science & Engineering",
        "password": "password123",
        "confirm_password": "password123"
    }, follow_redirects=True)
    assert res.status_code == 200, f"Prof registration failed: {res.status_code}"
    assert b"successful" in res.data or b"Faculty" in res.data
    print("✓ Professor registration successful")

    res = client.post("/professor/login", data={
        "email": test_prof_email,
        "password": "password123"
    }, follow_redirects=True)
    assert res.status_code == 200
    assert b"Faculty Attendance Dashboard" in res.data
    print("✓ Professor login successful & dashboard accessed")

    print("\n--- 5. Testing Student Registration & Login ---")
    test_scholar = f"2611C01{str(ts).zfill(4)}"
    test_student_email = f"teststudent{ts}@gmail.com"
    res = client.post("/student/register", data={
        "name": f"Test Student {ts}",
        "scholar_number": test_scholar,
        "email": test_student_email,
        "department": "Computer Science & Engineering",
        "password": "studentpass99",
        "confirm_password": "studentpass99"
    }, follow_redirects=True)
    assert res.status_code == 200
    assert b"successful" in res.data or b"login" in res.data
    print("✓ Student registration successful")

    # Login as Student
    res = client.post("/student/login", data={
        "identifier": test_scholar,
        "password": "studentpass99"
    }, follow_redirects=True)
    assert res.status_code == 200
    assert b"Student Portfolio" in res.data
    assert b"Attendance Analytics & Pie Charts" in res.data
    print("✓ Student login successful & portfolio with Pie Charts accessed")


    gen_res = client.post("/api/generate-session", json={"subject_id": 1})
    assert gen_res.status_code == 200
    gen_data = gen_res.get_json()
    assert gen_data["success"] is True
    session_id = gen_data["session_id"]
    session_code = gen_data["session_code"]
    token = gen_data["token"]
    print(f"✓ Generated active session {session_code} (ID: {session_id})")

    # Check live roster before student marks attendance
    roster_res = client.get(f"/api/session-attendees/{session_id}")
    assert roster_res.status_code == 200
    roster_data = roster_res.get_json()
    assert roster_data["success"] is True
    assert roster_data["total_registered"] > 0
    assert roster_data["present_count"] == 0
    assert roster_data["absent_count"] == roster_data["total_registered"]
    # Verify all students are currently marked Absent (Red)
    for s in roster_data["students"]:
        assert s["is_present"] is False
        assert s["status"] == "Absent"
    print(f"✓ Initial live roster verified: 0 Present, {roster_data['absent_count']} Absent (All Red)")

    print("\n--- 7. Testing Student Attendance Scan & Live Status Flip to Green ---")
    # Login as student to mark attendance
    client.post("/student/login", data={
        "identifier": test_scholar,
        "password": "studentpass99"
    })

    mark_res = client.post("/api/mark-attendance", json={
        "session_id": session_id,
        "token": token
    })
    assert mark_res.status_code == 200
    mark_data = mark_res.get_json()
    assert mark_data["success"] is True
    print("✓ Student marked attendance successfully")

    # Re-check live roster
    roster_res2 = client.get(f"/api/session-attendees/{session_id}")
    roster_data2 = roster_res2.get_json()
    assert roster_data2["present_count"] == 1
    assert roster_data2["absent_count"] == roster_data2["total_registered"] - 1

    # Verify the student flipped to Present (Green)
    scanned_student = next(s for s in roster_data2["students"] if s["scholar_number"] == test_scholar)
    assert scanned_student["is_present"] is True
    assert scanned_student["status"] == "Present"
    print(f"✓ Live roster updated: Student {test_scholar} flipped to 🟢 PRESENT!")

    print("\n--- 8. Testing Student Details Roster API ---")
    client.post("/professor/login", data={
        "email": "bholanathroy@manit.ac.in",
        "password": "prof123"
    })
    students_res = client.get("/api/students-list")
    assert students_res.status_code == 200
    st_list = students_res.get_json()["students"]
    assert len(st_list) > 0
    print(f"✓ Professor student details API verified ({len(st_list)} students retrieved)")

    print("\n--- 9. Testing Wi-Fi Config API ---")
    wifi_res = client.post("/api/wifi-config", json={
        "wifi_ssid": "MANIT_ECE_LAB",
        "wifi_password": "LabPassword@123",
        "allowed_ip_or_subnet": "192.168.10.0/24"
    })
    assert wifi_res.status_code == 200
    w_data = wifi_res.get_json()
    assert w_data["config"]["wifi_ssid"] == "MANIT_ECE_LAB"
    assert w_data["config"]["wifi_password"] == "LabPassword@123"
    assert w_data["config"]["configured_network"] == "192.168.10.0/24"
    assert w_data["config"]["enforce_wifi_restriction"] is True
    assert wifi_manager.load_wifi_config()["allowed_ip_or_subnet"] == "202.89.79.0/24"
    assert wifi_manager.is_client_allowed("202.89.79.50")[0]
    assert not wifi_manager.is_client_allowed("202.89.79.51")[0]
    invalid_wifi_res = client.post(
        "/api/wifi-config",
        json={"allowed_ip_or_subnet": "not-an-ip"},
        environ_overrides={"REMOTE_ADDR": "202.89.79.43"},
    )
    assert invalid_wifi_res.status_code == 400
    assert wifi_manager.load_wifi_config()["allowed_ip_or_subnet"] == "202.89.79.0/24"
    print("✓ Wi-Fi configuration updated successfully")

    # Restore default Wi-Fi settings
    client.post("/api/wifi-config", json={
        "wifi_ssid": "MANIT_Classroom_WiFi",
        "wifi_password": "YourWifiPasswordHere",
        "allowed_ip_or_subnet": ""
    }, environ_overrides={"REMOTE_ADDR": "192.168.10.2"})
    print("✓ Restored default Wi-Fi config")

    print("\n🎉 ALL TESTS PASSED SUCCESSFULLY! 100% OPERATIONAL.")


def run_tests():
    original_config_file = wifi_manager.CONFIG_FILE
    with tempfile.TemporaryDirectory() as temp_dir:
        wifi_manager.CONFIG_FILE = os.path.join(temp_dir, "wifi_config.json")
        test_config = wifi_manager.get_default_config()
        test_config["allowed_ip_or_subnet"] = "202.89.79.0/24"
        test_config["enforce_wifi_restriction"] = True
        if not wifi_manager.save_wifi_config(test_config):
            raise RuntimeError("Could not create temporary Wi-Fi test configuration")
        try:
            _run_tests()
        finally:
            wifi_manager.CONFIG_FILE = original_config_file


if __name__ == "__main__":
    run_tests()
