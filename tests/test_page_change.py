import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import unittest
from unittest.mock import patch

from app import app


class _FakeCursor:
    """Minimal cursor that replays queued fetchone() results and records SQL."""

    def __init__(self, fetchone_results):
        self._results = list(fetchone_results)
        self.executed = []
        self.description = None
        self.rowcount = 0

    def execute(self, sql, params=None):
        self.executed.append((" ".join(sql.split()), params))

    def fetchone(self):
        return self._results.pop(0) if self._results else None

    def fetchall(self):
        return []

    def close(self):
        pass


class _FakeConnection:
    def __init__(self, cursor):
        self._cursor = cursor
        self.commits = 0
        self.rollbacks = 0
        self.closed = False

    def cursor(self, dictionary=False):
        return self._cursor

    def commit(self):
        self.commits += 1

    def rollback(self):
        self.rollbacks += 1

    def close(self):
        self.closed = True


class PageChangeDetectionTests(unittest.TestCase):
    def _post(self, payload):
        return app.test_client().post(
            "/api/student/report-page-change",
            json=payload,
        )

    def _student_client(self):
        client = app.test_client()
        with client.session_transaction() as sess:
            sess["role"] = "student"
            sess["user_id"] = 42
        return client

    def test_unauthenticated_report_is_rejected(self):
        response = self._post({"event_type": "tab_switched"})
        try:
            self.assertEqual(response.status_code, 401)
            self.assertFalse(response.get_json()["success"])
        finally:
            response.close()

    def test_tab_switch_is_recorded_while_session_active(self):
        active_session = {
            "session_id": 7,
            "subject_id": 3,
            "session_code": "ABC123",
            "expires_at": "2999-01-01 00:00:00",
            "status": "active",
        }
        cursor = _FakeCursor([active_session, None])  # active session, then no recent duplicate
        db = _FakeConnection(cursor)

        client = self._student_client()
        with patch("app.get_connection", return_value=db):
            response = client.post("/api/student/report-page-change", json={"event_type": "tab_switched", "details": "left tab"})

        try:
            body = response.get_json()
            self.assertEqual(response.status_code, 200)
            self.assertTrue(body["success"])
            self.assertTrue(body["recorded"])
            self.assertEqual(body["session_id"], 7)
            self.assertEqual(body["event_type"], "tab_switched")
            self.assertEqual(db.commits, 1)
            insert = [e for e in cursor.executed if e[0].startswith("INSERT INTO page_change_logs")]
            self.assertEqual(len(insert), 1)
            self.assertEqual(insert[0][1][1], 42)  # student_id bound
        finally:
            response.close()

    def test_duplicate_within_window_is_deduplicated(self):
        active_session = {
            "session_id": 7,
            "subject_id": 3,
            "session_code": "ABC123",
            "expires_at": "2999-01-01 00:00:00",
            "status": "active",
        }
        cursor = _FakeCursor([active_session, {"log_id": 1}])  # recent duplicate exists
        db = _FakeConnection(cursor)

        client = self._student_client()
        with patch("app.get_connection", return_value=db):
            response = client.post("/api/student/report-page-change", json={"event_type": "window_blurred"})

        try:
            body = response.get_json()
            self.assertEqual(response.status_code, 200)
            self.assertTrue(body["deduplicated"])
            self.assertEqual(db.commits, 0)  # no insert committed
            self.assertFalse([e for e in cursor.executed if e[0].startswith("INSERT")])
        finally:
            response.close()

    def test_no_active_session_records_nothing(self):
        cursor = _FakeCursor([None])  # no active session
        db = _FakeConnection(cursor)

        client = self._student_client()
        with patch("app.get_connection", return_value=db):
            response = client.post("/api/student/report-page-change", json={"event_type": "tab_switched"})

        try:
            body = response.get_json()
            self.assertEqual(response.status_code, 200)
            self.assertTrue(body["success"])
            self.assertFalse(body["recorded"])
        finally:
            response.close()


if __name__ == "__main__":
    unittest.main()