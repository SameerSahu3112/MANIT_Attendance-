"""A student's dashboard must never count or show sessions from other sections.

Regression test for: a Section J class appearing on a Section D student's
dashboard. Hermetic — in-memory SQLite mock, no real database required.
"""
import importlib
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tests.test_live_session_storage import SQLiteConnection

app_module = importlib.import_module("app")


class DashboardSectionIsolationTests(unittest.TestCase):

    def setUp(self):
        self.db = SQLiteConnection()
        self._start(mock.patch.object(app_module, "get_connection", return_value=self.db))
        self._start(mock.patch.object(app_module.wifi_manager, "is_client_allowed", return_value=(True, "test")))
        self._start(mock.patch.object(app_module.wifi_manager, "get_network_summary", return_value={}))
        self._saved = {k: app_module.app.config.get(k) for k in ("TESTING", "ALLOW_JSON_FALLBACK")}
        app_module.app.config.update(TESTING=True, ALLOW_JSON_FALLBACK=False)
        self.client = app_module.app.test_client()
        self._seed()

    def _start(self, patcher):
        patcher.start()
        self.addCleanup(patcher.stop)

    def tearDown(self):
        app_module.app.config.update(self._saved)
        self.db.raw.close()

    def _seed(self):
        # Professor + a Section D student + one subject.
        self.db.raw.execute("INSERT INTO users (user_id, name, email, password, role, professor_id_code) VALUES (1, 'Prof', 'p@manit.ac.in', 'h', 'professor', 'PROF-MANIT-1')")
        self.db.raw.execute("INSERT INTO users (user_id, name, email, scholar_number, password, role, roll_number, section) VALUES (2, 'StuD', 'd@stu.manit.ac.in', '2611D0001', 'h', 'student', '26D001', 'D')")
        self.db.raw.execute("INSERT INTO subjects (subject_id, subject_code, subject_name, professor_id, section) VALUES (10, 'CS-Y', 'Y', 1, 'D')")
        # One session for Section D and one for Section J on the SAME subject.
        self.db.raw.execute("INSERT INTO sessions (session_id, subject_id, professor_id, section, session_code, token, created_at, expires_at, status) VALUES (100, 10, 1, 'D', 'CODED', 'tokD', '2026-01-01 10:00:00', '2026-01-01 11:00:00', 'active')")
        self.db.raw.execute("INSERT INTO sessions (session_id, subject_id, professor_id, section, session_code, token, created_at, expires_at, status) VALUES (101, 10, 1, 'J', 'CODEJ', 'tokJ', '2026-01-01 10:00:00', '2026-01-01 11:00:00', 'active')")
        # The Section D student attended only the Section D session.
        self.db.raw.execute("INSERT INTO attendance_logs (session_id, student_id, section, status) VALUES (100, 2, 'D', 'Present')")
        self.db.raw.commit()

    def _dashboard(self):
        with self.client.session_transaction() as sess:
            sess.clear()
            sess["role"] = "student"
            sess["user_id"] = 2
            sess["name"] = "StuD"
            sess["section"] = "D"
        return self.client.get("/api/student/dashboard")

    def test_dashboard_counts_only_own_section_sessions(self):
        res = self._dashboard()
        self.assertEqual(res.status_code, 200, res.get_data(as_text=True))
        body = res.get_json()
        self.assertTrue(body["success"])
        stats = body["stats"]
        self.assertEqual(len(stats), 1)
        # Only the Section D session (100) counts — the Section J session (101)
        # must be invisible to this student.
        self.assertEqual(stats[0]["total_sessions"], 1)
        self.assertEqual(stats[0]["attended_sessions"], 1)
        self.assertEqual(body["overall"]["total_sessions"], 1)
        self.assertEqual(body["overall"]["attended_sessions"], 1)


if __name__ == "__main__":
    unittest.main()