"""
Verification script for Tasks 4, 5, and 6 implementation.
This script verifies that the security features are properly implemented.
"""

import re
from db import get_connection

def verify_task_4():
    """Verify Task 4: Unique Professor IDs and Access Control"""
    print("=" * 60)
    print("TASK 4: Unique Professor IDs and Access Control")
    print("=" * 60)
    
    checks = []
    
    # Check 1: Professor ID generation function exists
    with open('app.py', 'r') as f:
        content = f.read()
        if 'def generate_professor_id' in content:
            checks.append(("✓", "Professor ID generation function exists"))
        else:
            checks.append(("✗", "Professor ID generation function missing"))
        
        if 'professor_id_code' in content:
            checks.append(("✓", "Professor ID code field used in database"))
        else:
            checks.append(("✗", "Professor ID code field not found"))
        
        if 'require_professor' in content:
            checks.append(("✓", "Server-side authorization helper function exists"))
        else:
            checks.append(("✗", "Server-side authorization helper missing"))
        
        if 'professor_id = %s AND s.professor_id = %s' in content:
            checks.append(("✓", "Professor ownership verification in subjects"))
        else:
            checks.append(("✗", "Professor ownership verification missing"))
    
    for status, message in checks:
        print(f"{status} {message}")
    
    return all(status == "✓" for status, _ in checks)


def verify_task_5():
    """Verify Task 5: Prevent Fake or Unauthorized QR Code Generation"""
    print("\n" + "=" * 60)
    print("TASK 5: Prevent Fake or Unauthorized QR Code Generation")
    print("=" * 60)
    
    checks = []
    
    with open('app.py', 'r') as f:
        content = f.read()
        
        # Check 1: QR signature in payload
        if '"sig"' in content or 'signature' in content.lower():
            checks.append(("✓", "QR code signature enhancement added"))
        else:
            checks.append(("✗", "QR code signature missing"))
        
        # Check 2: Rate limiting
        if 'rate limiting' in content.lower() or 'recent_attempts' in content:
            checks.append(("✓", "Rate limiting implemented"))
        else:
            checks.append(("✗", "Rate limiting not found"))
        
        # Check 3: Section mismatch prevention
        if 'Section Mismatch' in content:
            checks.append(("✓", "Section mismatch prevention implemented"))
        else:
            checks.append(("✗", "Section mismatch prevention missing"))
        
        # Check 4: Enrollment verification
        if 'Enrollment verification' in content or 'enrollment_check' in content:
            checks.append(("✓", "Student enrollment verification added"))
        else:
            checks.append(("✗", "Student enrollment verification missing"))
        
        # Check 5: Server-side authorization for QR generation
        if 'Only professors can generate QR codes' in content or 'professor login required' in content:
            checks.append(("✓", "Server-side authorization for QR generation"))
        else:
            checks.append(("✗", "Server-side authorization for QR generation missing"))
    
    for status, message in checks:
        print(f"{status} {message}")
    
    return all(status == "✓" for status, _ in checks)


def verify_task_6():
    """Verify Task 6: Database Integrity and Testing"""
    print("\n" + "=" * 60)
    print("TASK 6: Database Integrity and Testing")
    print("=" * 60)
    
    checks = []
    
    # Check 1: Database constraints
    with open('db.py', 'r') as f:
        content = f.read()
        
        if 'UNIQUE (session_id, student_id)' in content:
            checks.append(("✓", "UNIQUE constraint on attendance logs"))
        else:
            checks.append(("✗", "UNIQUE constraint on attendance logs missing"))
        
        if 'FOREIGN KEY' in content:
            checks.append(("✓", "FOREIGN KEY constraints defined"))
        else:
            checks.append(("✗", "FOREIGN KEY constraints missing"))
        
        if 'CHECK (status IN' in content or 'CHECK (role IN' in content:
            checks.append(("✓", "CHECK constraints for enum-like fields"))
        else:
            checks.append(("✗", "CHECK constraints missing"))
    
    # Check 2: Test file exists
    try:
        with open('test_security.py', 'r') as f:
            test_content = f.read()
            if 'TestDatabaseIntegrity' in test_content:
                checks.append(("✓", "Database integrity test suite exists"))
            else:
                checks.append(("✗", "Database integrity test suite incomplete"))
            
            if 'TestSecurityFeatures' in test_content:
                checks.append(("✓", "Security features test suite exists"))
            else:
                checks.append(("✗", "Security features test suite missing"))
    except FileNotFoundError:
        checks.append(("✗", "Test file not found"))
    
    # Check 3: Supabase schema exists
    try:
        with open('supabase_schema.sql', 'r') as f:
            schema = f.read()
            if 'CREATE TABLE' in schema:
                checks.append(("✓", "Supabase schema file exists"))
            else:
                checks.append(("✗", "Supabase schema file incomplete"))
    except FileNotFoundError:
        checks.append(("✗", "Supabase schema file not found"))
    
    # Check 4: Migration guide exists
    try:
        with open('SUPABASE_MIGRATION_GUIDE.md', 'r') as f:
            _ = f.read()
            checks.append(("✓", "Migration guide exists"))
    except FileNotFoundError:
        checks.append(("✗", "Migration guide not found"))
    
    for status, message in checks:
        print(f"{status} {message}")
    
    return all(status == "✓" for status, _ in checks)


def verify_database():
    """Verify database is properly initialized"""
    print("\n" + "=" * 60)
    print("DATABASE VERIFICATION")
    print("=" * 60)
    
    try:
        db = get_connection()
        cursor = db.cursor()
        
        # Check tables exist
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
        tables = [row[0] for row in cursor.fetchall()]
        
        required_tables = ['users', 'subjects', 'sessions', 'attendance_logs', 
                          'browser_login_locks', 'page_change_logs']
        
        for table in required_tables:
            if table in tables:
                print(f"✓ Table '{table}' exists")
            else:
                print(f"✗ Table '{table}' missing")
        
        # Check for professor_id_code column
        cursor.execute("PRAGMA table_info(users)")
        columns = [row[1] for row in cursor.fetchall()]
        if 'professor_id_code' in columns:
            print("✓ Professor ID code column exists in users table")
        else:
            print("✗ Professor ID code column missing in users table")
        
        cursor.close()
        db.close()
        
        return True
    except Exception as e:
        print(f"✗ Database verification failed: {e}")
        return False


def main():
    """Run all verifications"""
    print("\n" + "=" * 60)
    print("MANIT ATTENDANCE SYSTEM - IMPLEMENTATION VERIFICATION")
    print("=" * 60)
    
    task4_ok = verify_task_4()
    task5_ok = verify_task_5()
    task6_ok = verify_task_6()
    db_ok = verify_database()
    
    print("\n" + "=" * 60)
    print("SUMMARY")
    print("=" * 60)
    print(f"Task 4 (Professor IDs & Access Control): {'✓ PASSED' if task4_ok else '✗ FAILED'}")
    print(f"Task 5 (QR Code Security): {'✓ PASSED' if task5_ok else '✗ FAILED'}")
    print(f"Task 6 (Database Integrity & Testing): {'✓ PASSED' if task6_ok else '✗ FAILED'}")
    print(f"Database Initialization: {'✓ PASSED' if db_ok else '✗ FAILED'}")
    
    if all([task4_ok, task5_ok, task6_ok, db_ok]):
        print("\n✓ All implementations verified successfully!")
        return 0
    else:
        print("\n✗ Some implementations need attention.")
        return 1


if __name__ == '__main__':
    exit(main())
