import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
"""
Comprehensive Security and Database Integrity Tests
Tests for Task 6: Database Integrity and Testing
"""

import unittest
import sqlite3
import time
from datetime import datetime, timedelta
from app import app
from db import get_connection, init_db
from werkzeug.security import generate_password_hash


class TestDatabaseIntegrity(unittest.TestCase):
    """Test database constraints and integrity."""
    
    def setUp(self):
        """Set up test database."""
        self.app = app
        self.app.config['TESTING'] = True
        self.client = self.app.test_client()
        init_db()
    
    def tearDown(self):
        """Clean up after tests."""
        db = get_connection()
        cursor = db.cursor()
        cursor.execute("DELETE FROM attendance_logs")
        cursor.execute("DELETE FROM sessions")
        cursor.execute("DELETE FROM page_change_logs")
        db.commit()
        cursor.close()
        db.close()
    
    def test_unique_constraint_duplicate_attendance(self):
        """REQUIREMENT 6: Ensure student cannot be marked present multiple times in same session."""
        db = get_connection()
        cursor = db.cursor()
        
        # Create a test session
        cursor.execute("""
            INSERT INTO sessions (subject_id, professor_id, section, session_code, token, created_at, expires_at, status)
            VALUES (1, 1, 'A', 'TEST-001', 'test-token-123', '2026-01-01 10:00:00', '2026-12-31 23:59:59', 'active')
        """)
        session_id = cursor.lastrowid
        db.commit()
        
        # Mark attendance once
        cursor.execute("""
            INSERT INTO attendance_logs (session_id, student_id, section, scanned_at, status)
            VALUES (%s, 2, 'A', '2026-01-01 10:05:00', 'Present')
        """, (session_id,))
        db.commit()
        
        # Try to mark attendance again - should fail due to UNIQUE constraint
        with self.assertRaises(Exception) as context:
            cursor.execute("""
                INSERT INTO attendance_logs (session_id, student_id, section, scanned_at, status)
                VALUES (%s, 2, 'A', '2026-01-01 10:06:00', 'Present')
            """, (session_id,))
            db.commit()
        
        self.assertTrue('UNIQUE' in str(context.exception).upper() or 'constraint' in str(context.exception).lower())
        
        cursor.close()
        db.close()
    
    def test_foreign_key_constraint_user_deletion(self):
        """REQUIREMENT 6: Ensure foreign key constraints prevent orphaned records."""
        db = get_connection()
        cursor = db.cursor()
        
        # Create a session linked to a user
        cursor.execute("""
            INSERT INTO sessions (subject_id, professor_id, section, session_code, token, created_at, expires_at, status)
            VALUES (1, 1, 'A', 'TEST-002', 'test-token-456', '2026-01-01 10:00:00', '2026-12-31 23:59:59', 'active')
        """)
        session_id = cursor.lastrowid
        db.commit()
        
        # Create attendance log
        cursor.execute("""
            INSERT INTO attendance_logs (session_id, student_id, section, scanned_at, status)
            VALUES (%s, 2, 'A', '2026-01-01 10:05:00', 'Present')
        """, (session_id,))
        db.commit()
        
        # Delete the session - should cascade to attendance logs
        cursor.execute("DELETE FROM sessions WHERE session_id = %s", (session_id,))
        db.commit()
        
        # Verify attendance log was deleted (cascade)
        cursor.execute("SELECT COUNT(*) FROM attendance_logs WHERE session_id = %s", (session_id,))
        count = cursor.fetchone()[0]
        self.assertEqual(count, 0)
        
        cursor.close()
        db.close()
    
    def test_cross_section_data_leakage_prevention(self):
        """REQUIREMENT 6: Prevent cross-section data leakage."""
        db = get_connection()
        cursor = db.cursor(dictionary=True)
        
        # Create session for Section A
        cursor.execute("""
            INSERT INTO sessions (subject_id, professor_id, section, session_code, token, created_at, expires_at, status)
            VALUES (1, 1, 'A', 'TEST-SEC-A', 'token-a', '2026-01-01 10:00:00', '2026-12-31 23:59:59', 'active')
        """)
        session_a_id = cursor.lastrowid
        
        # Create session for Section B
        cursor.execute("""
            INSERT INTO sessions (subject_id, professor_id, section, session_code, token, created_at, expires_at, status)
            VALUES (1, 1, 'B', 'TEST-SEC-B', 'token-b', '2026-01-01 10:00:00', '2026-12-31 23:59:59', 'active')
        """)
        session_b_id = cursor.lastrowid
        db.commit()
        
        # Mark attendance for Section A student in Section A session
        cursor.execute("""
            INSERT INTO attendance_logs (session_id, student_id, section, scanned_at, status)
            VALUES (%s, 2, 'A', '2026-01-01 10:05:00', 'Present')
        """, (session_a_id,))
        db.commit()
        
        # Query attendance for Section A session - should only show Section A students
        cursor.execute("""
            SELECT COUNT(*) as count FROM attendance_logs 
            WHERE session_id = %s AND section = 'A'
        """, (session_a_id,))
        count_a = cursor.fetchone()['count']
        
        # Verify no cross-section leakage
        cursor.execute("""
            SELECT COUNT(*) as count FROM attendance_logs 
            WHERE session_id = %s AND section = 'B'
        """, (session_a_id,))
        count_b_in_a = cursor.fetchone()['count']
        
        self.assertEqual(count_b_in_a, 0, "Section B students should not appear in Section A attendance")
        
        cursor.close()
        db.close()


class TestSecurityFeatures(unittest.TestCase):
    """Test security features and access control."""
    
    def setUp(self):
        """Set up test environment."""
        self.app = app
        self.app.config['TESTING'] = True
        self.client = self.app.test_client()
        init_db()
    
    def test_invalid_qr_code_rejection(self):
        """REQUIREMENT 6: Test invalid QR code rejection."""
        with self.client as client:
            # Log in as student
            client.post('/api/auth/student/login', json={
                'identifier': '2611C011045',
                'password': 'password123'
            })
            
            # Try to mark attendance with invalid token
            response = client.post('/api/mark-attendance', json={
                'token': 'invalid-token-999',
                'session_id': 99999
            })
            
            self.assertEqual(response.status_code, 404)
            data = response.get_json()
            self.assertFalse(data['success'])
            self.assertIn('Invalid', data['message'])
    
    def test_expired_session_rejection(self):
        """REQUIREMENT 6: Test expired session rejection."""
        db = get_connection()
        cursor = db.cursor()
        
        # Create an expired session
        expired_time = (datetime.now() - timedelta(hours=1)).strftime("%Y-%m-%d %H:%M:%S")
        cursor.execute("""
            INSERT INTO sessions (subject_id, professor_id, section, session_code, token, created_at, expires_at, status)
            VALUES (1, 1, 'A', 'EXPIRED-001', 'expired-token', '2026-01-01 10:00:00', %s, 'active')
        """, (expired_time,))
        session_id = cursor.lastrowid
        db.commit()
        cursor.close()
        db.close()
        
        with self.client as client:
            # Log in as student
            client.post('/api/auth/student/login', json={
                'identifier': '2611C011045',
                'password': 'password123'
            })
            
            # Try to mark attendance with expired session
            response = client.post('/api/mark-attendance', json={
                'token': 'expired-token',
                'session_id': session_id
            })
            
            self.assertEqual(response.status_code, 400)
            data = response.get_json()
            self.assertTrue(data.get('expired'))
            self.assertIn('Expired', data['message'])
    
    def test_unauthorized_professor_access(self):
        """REQUIREMENT 4 & 6: Test that students cannot access professor endpoints."""
        with self.client as client:
            # Log in as student
            response = client.post('/api/auth/student/login', json={
                'identifier': '2611C011045',
                'password': 'password123'
            })
            
            # Try to access professor dashboard
            response = client.get('/api/professor/dashboard')
            self.assertEqual(response.status_code, 403)
            
            # Try to generate session (professor-only)
            response = client.post('/api/generate-session', json={
                'subject_id': 1
            })
            self.assertEqual(response.status_code, 403)
    
    def test_unauthorized_student_qr_generation(self):
        """REQUIREMENT 4 & 5: Test that students cannot generate QR codes."""
        with self.client as client:
            # Log in as student
            client.post('/api/auth/student/login', json={
                'identifier': '2611C011045',
                'password': 'password123'
            })
            
            # Try to generate QR session
            response = client.post('/api/generate-session', json={
                'subject_id': 1
            })
            
            self.assertEqual(response.status_code, 403)
            data = response.get_json()
            self.assertFalse(data['success'])
            self.assertIn('Professor', data['message'])


class TestConcurrentRequests(unittest.TestCase):
    """Test handling of simultaneous requests."""
    
    def setUp(self):
        """Set up test environment."""
        self.app = app
        self.app.config['TESTING'] = True
        self.client = self.app.test_client()
        init_db()
    
    def test_simultaneous_attendance_marks(self):
        """REQUIREMENT 6: Test that simultaneous attendance marks are handled correctly."""
        db = get_connection()
        cursor = db.cursor()
        
        # Create a session
        cursor.execute("""
            INSERT INTO sessions (subject_id, professor_id, section, session_code, token, created_at, expires_at, status)
            VALUES (1, 1, 'A', 'SIMUL-001', 'simul-token', '2026-01-01 10:00:00', '2026-12-31 23:59:59', 'active')
        """)
        session_id = cursor.lastrowid
        db.commit()
        cursor.close()
        db.close()
        
        # Simulate concurrent requests (simplified test)
        with self.client as client:
            client.post('/api/auth/student/login', json={
                'identifier': '2611C011045',
                'password': 'password123'
            })
            
            # First request
            response1 = client.post('/api/mark-attendance', json={
                'token': 'simul-token',
                'session_id': session_id
            })
            
            # Second immediate request (should be rejected as duplicate)
            response2 = client.post('/api/mark-attendance', json={
                'token': 'simul-token',
                'session_id': session_id
            })
            
            self.assertEqual(response1.status_code, 200)
            self.assertEqual(response2.status_code, 409)
            self.assertTrue(response2.get_json().get('already_marked'))


if __name__ == '__main__':
    unittest.main()
