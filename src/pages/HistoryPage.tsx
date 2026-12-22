import React, { useState, useEffect } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Title, Eyebrow } from '@/components/ui/Typography';
import { Button } from '@/components/ui/Button';
import { Icon } from '@/components/ui/Icon';
import { api } from '@/api/client';
import { useAuth } from '@/context/AuthContext';

interface SessionRecord {
  session_id: number;
  session_code: string;
  section?: string;
  status?: string;
  created_at_str: string;
  subject_code: string;
  subject_name: string;
  professor_name: string;
  student_count: number;
  section_student_count?: number;
  rate: number;
}

export function HistoryPage() {
  const { user, loading: authLoading } = useAuth();
  const navigate = useNavigate();
  const [sessions, setSessions] = useState<SessionRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [totalSessions, setTotalSessions] = useState(0);
  const [totalStudents, setTotalStudents] = useState(0);

  useEffect(() => {
    if (authLoading) return;
    if (user?.role !== 'professor') {
      navigate(user?.role === 'student' ? '/student' : '/professor/login', { replace: true });
      return;
    }

    const fetchHistory = async () => {
      try {
        setLoading(true);
        const data = await api.get('/api/history');
        if (data.success) {
          setSessions(data.sessions || []);
          setTotalSessions(data.total_sessions || 0);
          setTotalStudents(data.total_students || 0);
        }
      } catch (err) {
        console.error('Failed to load history:', err);
      } finally {
        setLoading(false);
      }
    };

    fetchHistory();
  }, [authLoading, user?.user_id, user?.role, navigate]);

  if (authLoading || user?.role !== 'professor') return null;

  const avgAttendance =
    sessions.length > 0
      ? Math.round(sessions.reduce((acc, s) => acc + (s.rate || 0), 0) / sessions.length)
      : 0;

  return (
    <main className="mx-auto min-h-content max-w-layout px-5 py-10 lg:px-8 lg:py-14">
      <div className="flex flex-col gap-6 md:flex-row md:items-end md:justify-between">
        <div>
          <Eyebrow>Faculty Workspace</Eyebrow>
          <Title size="page">Attendance History</Title>
          <div className="mt-3 max-w-2xl text-muted">
            Official archive of completed classroom sessions, student turnout, and downloadable attendance rosters.
          </div>
        </div>
        <Link to="/professor">
          <Button>
            <Icon name="qr" className="size-4" /> Create New Session
          </Button>
        </Link>
      </div>

      {/* Summary Stat Cards */}
      <div className="mt-9 grid gap-4 sm:grid-cols-3">
        <div className="rounded-2xl border border-line bg-surface p-5 shadow-card">
          <div className="flex items-start justify-between">
            <div>
              <div className="text-sm font-medium text-muted">Recorded Sessions</div>
              <div className="mt-2 text-3xl font-bold tracking-tight text-ink">{totalSessions}</div>
              <div className="mt-1 text-xs text-muted">Total lectures held</div>
            </div>
            <div className="grid size-10 place-items-center rounded-xl bg-brand-pale text-brand">
              <Icon name="calendar" className="size-5" />
            </div>
          </div>
        </div>

        <div className="rounded-2xl border border-line bg-surface p-5 shadow-card">
          <div className="flex items-start justify-between">
            <div>
              <div className="text-sm font-medium text-muted">Average Attendance</div>
              <div className="mt-2 text-3xl font-bold tracking-tight text-ink">{avgAttendance}%</div>
              <div className="mt-1 text-xs text-muted">Across all past lectures</div>
            </div>
            <div className="grid size-10 place-items-center rounded-xl bg-brand-pale text-brand">
              <Icon name="users" className="size-5" />
            </div>
          </div>
        </div>

        <div className="rounded-2xl border border-line bg-surface p-5 shadow-card">
          <div className="flex items-start justify-between">
            <div>
              <div className="text-sm font-medium text-muted">Registered Students</div>
              <div className="mt-2 text-3xl font-bold tracking-tight text-ink">{totalStudents}</div>
              <div className="mt-1 text-xs text-muted">Enrolled in database</div>
            </div>
            <div className="grid size-10 place-items-center rounded-xl bg-brand-pale text-brand">
              <Icon name="download" className="size-5" />
            </div>
          </div>
        </div>
      </div>

      {/* Sessions Master Table */}
      <div className="mt-6 overflow-hidden rounded-2xl border border-line bg-surface shadow-card">
        <div className="flex flex-col gap-3 border-b border-line p-5 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <Title size="card">Completed Session Records</Title>
            <div className="mt-1 text-sm text-muted">
              Chronological listing of past lectures and verified attendance rosters
            </div>
          </div>
        </div>

        <div className="overflow-x-auto" role="region" aria-label="Session logs table" tabIndex={0}>
          <table className="w-full min-w-table text-left">
            <thead className="bg-soft text-xs font-bold uppercase tracking-wider text-muted">
              <tr>
                <th className="px-5 py-3.5">Session Code</th>
                <th className="px-5 py-3.5">Subject</th>
                <th className="px-5 py-3.5">Faculty</th>
                <th className="px-5 py-3.5">Date & Time</th>
                <th className="px-5 py-3.5">Verified Attendance</th>
                <th className="px-5 py-3.5 text-right">Roster CSV</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {loading ? (
                <tr>
                  <td colSpan={6} className="py-12 text-center text-sm text-muted">
                    Loading attendance archives...
                  </td>
                </tr>
              ) : sessions.length > 0 ? (
                sessions.map((sess) => (
                  <tr key={sess.session_id} className="text-sm transition hover:bg-soft">
                    <td className="px-5 py-4">
                      <span className="rounded-lg bg-brand-pale px-2.5 py-1.5 font-mono text-xs font-bold text-brand">
                        {sess.session_code}
                      </span>
                    </td>
                    <td className="px-5 py-4">
                      <div className="flex items-center gap-2">
                        <span className="font-semibold text-ink">{sess.subject_code}</span>
                        {sess.section && (
                          <span className="rounded bg-soft px-1.5 py-0.5 text-[10px] font-bold text-brand">
                            Sec {sess.section}
                          </span>
                        )}
                      </div>
                      <div className="mt-0.5 text-xs text-muted">{sess.subject_name}</div>
                    </td>
                    <td className="px-5 py-4 text-muted">{sess.professor_name}</td>
                    <td className="px-5 py-4 text-ink text-xs">{sess.created_at_str}</td>
                    <td className="px-5 py-4">
                      <div className="flex items-center gap-2">
                        <span className="font-semibold text-ink">{sess.student_count}</span>
                        <span className="text-xs text-muted">checked in ({sess.rate}%)</span>
                      </div>
                      <div className="mt-2 h-1.5 w-24 overflow-hidden rounded-full bg-soft">
                        <div
                          className="h-full rounded-full bg-success"
                          style={{ width: `${Math.min(100, sess.rate)}%` }}
                        />
                      </div>
                    </td>
                    <td className="px-5 py-4 text-right">
                      <a
                        href={`/api/export-attendance/${sess.session_id}`}
                        download
                        className="inline-flex items-center gap-1 rounded-lg border border-line bg-surface px-3 py-1.5 text-xs font-semibold text-ink hover:bg-soft"
                      >
                        <Icon name="download" className="size-3.5" /> CSV
                      </a>
                    </td>
                  </tr>
                ))
              ) : (
                <tr>
                  <td colSpan={6} className="py-12 text-center text-sm text-muted">
                    No completed sessions found. Generate your first attendance QR in the faculty dashboard.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </main>
  );
}
export default HistoryPage;
