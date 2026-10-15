import React, { useState, useEffect, useRef } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Title, Eyebrow } from '@/components/ui/Typography';
import { Button } from '@/components/ui/Button';
import { MetricCard } from '@/components/ui/MetricCard';
import { Icon } from '@/components/ui/Icon';
import { api } from '@/api/client';
import { useAuth } from '@/context/AuthContext';

interface ViolationLog {
  log_id: number;
  session_id: number;
  session_code: string;
  subject_code: string;
  subject_name: string;
  student_id: number;
  student_name: string;
  scholar_number: string;
  roll_number: string;
  student_department: string;
  student_email: string;
  event_type: string;
  details: string;
  detected_at: string;
  detected_at_formatted: string;
  detected_time: string;
}

interface ActiveSessionData {
  session_id: number;
  session_code: string;
  subject_code: string;
  subject_name: string;
  remaining_seconds: number;
  expires_at: string;
}

export function PageViolationsPage() {
  const { user } = useAuth();
  const navigate = useNavigate();

  const [loading, setLoading] = useState(true);
  const [violations, setViolations] = useState<ViolationLog[]>([]);
  const [activeSession, setActiveSession] = useState<ActiveSessionData | null>(null);
  const [totalCount, setTotalCount] = useState(0);
  const [flaggedCount, setFlaggedCount] = useState(0);
  const [connectionError, setConnectionError] = useState<string | null>(null);
  const [autoRefresh, setAutoRefresh] = useState(true);
  const [searchQuery, setSearchQuery] = useState('');
  const [filterType, setFilterType] = useState<'all' | 'tab_switched' | 'window_blurred' | 'navigated_away'>('all');
  const [actionMessage, setActionMessage] = useState<string | null>(null);
  const [clearing, setClearing] = useState(false);
  const [viewMode, setViewMode] = useState<'incidents' | 'students'>('students');

  const pollingRef = useRef<NodeJS.Timeout | null>(null);

  const fetchViolations = async (silent = false) => {
    try {
      if (!silent) setLoading(true);
      const res = await api.get('/api/professor/page-violations');
      if (res.success) {
        setViolations(res.violations || []);
        setActiveSession(res.active_session || null);
        setTotalCount(res.total_violations || 0);
        setFlaggedCount(res.flagged_students_count || 0);
        setConnectionError(null);
      } else {
        setConnectionError(res.message || 'The page-monitor service returned an unsuccessful response.');
      }
    } catch (err: any) {
      if (err?.status === 401 || err?.status === 403) {
        navigate('/professor/login');
      } else {
        setConnectionError(err?.message || 'Could not connect to the page-monitor service.');
      }
    } finally {
      if (!silent) setLoading(false);
    }
  };

  useEffect(() => {
    fetchViolations(false);
  }, []);

  useEffect(() => {
    if (autoRefresh) {
      pollingRef.current = setInterval(() => {
        fetchViolations(true);
      }, 3000);
    } else if (pollingRef.current) {
      clearInterval(pollingRef.current);
    }
    return () => {
      if (pollingRef.current) clearInterval(pollingRef.current);
    };
  }, [autoRefresh]);

  const handleClearLogs = async () => {
    if (!window.confirm('Are you sure you want to clear all page-change violation records?')) {
      return;
    }
    try {
      setClearing(true);
      const res = await api.post('/api/professor/clear-page-violations', {});
      if (res.success) {
        setActionMessage('Violation history cleared successfully.');
        await fetchViolations(false);
        setTimeout(() => setActionMessage(null), 3000);
      }
    } catch (err: any) {
      alert(err.message || 'Failed to clear violations.');
    } finally {
      setClearing(false);
    }
  };

  // Filtered list
  const filteredViolations = violations.filter((v) => {
    const matchesSearch =
      v.student_name.toLowerCase().includes(searchQuery.toLowerCase()) ||
      v.scholar_number.toLowerCase().includes(searchQuery.toLowerCase()) ||
      v.roll_number.toLowerCase().includes(searchQuery.toLowerCase()) ||
      v.session_code.toLowerCase().includes(searchQuery.toLowerCase()) ||
      v.subject_code.toLowerCase().includes(searchQuery.toLowerCase());

    const matchesType =
      filterType === 'all' ||
      v.event_type.toLowerCase().includes(filterType.toLowerCase());

    return matchesSearch && matchesType;
  });

  // Group violations by student to show per-student tab-switch counts
  const studentSummary = React.useMemo(() => {
    const map = new Map<number, {
      student_id: number;
      student_name: string;
      scholar_number: string;
      roll_number: string;
      student_department: string;
      student_email: string;
      total_switches: number;
      tab_switches: number;
      window_blurs: number;
      navigations: number;
      first_detected: string;
      last_detected: string;
      sessions: Set<string>;
    }>();

    for (const v of filteredViolations) {
      let entry = map.get(v.student_id);
      if (!entry) {
        entry = {
          student_id: v.student_id,
          student_name: v.student_name,
          scholar_number: v.scholar_number,
          roll_number: v.roll_number,
          student_department: v.student_department,
          student_email: v.student_email,
          total_switches: 0,
          tab_switches: 0,
          window_blurs: 0,
          navigations: 0,
          first_detected: v.detected_at,
          last_detected: v.detected_at,
          sessions: new Set<string>(),
        };
        map.set(v.student_id, entry);
      }
      entry.total_switches++;
      entry.last_detected = v.detected_at;
      entry.sessions.add(v.session_code);
      const t = v.event_type.toLowerCase();
      if (t.includes('tab') || t.includes('switch') || t.includes('hidden')) {
        entry.tab_switches++;
      } else if (t.includes('blur')) {
        entry.window_blurs++;
      } else if (t.includes('navigat') || t.includes('away')) {
        entry.navigations++;
      } else {
        entry.tab_switches++;
      }
    }

    return Array.from(map.values()).sort((a, b) => b.total_switches - a.total_switches);
  }, [filteredViolations]);

  const getEventBadge = (type: string) => {
    const t = type.toLowerCase();
    if (t.includes('tab') || t.includes('switch') || t.includes('hidden')) {
      return {
        label: 'Tab Switched',
        color: 'bg-rose-500/15 text-rose-600 dark:text-rose-400 border border-rose-500/30',
      };
    }
    if (t.includes('blur') || t.includes('focus')) {
      return {
        label: 'Window Blurred',
        color: 'bg-amber-500/15 text-amber-600 dark:text-amber-400 border border-amber-500/30',
      };
    }
    if (t.includes('navigat') || t.includes('away') || t.includes('leave')) {
      return {
        label: 'Navigated Away',
        color: 'bg-purple-500/15 text-purple-600 dark:text-purple-400 border border-purple-500/30',
      };
    }
    return {
      label: type,
      color: 'bg-slate-500/15 text-slate-600 dark:text-slate-400 border border-slate-500/30',
    };
  };

  return (
    <main className="min-h-content">
      {/* Header & Breadcrumb */}
      <section className="border-b border-line bg-surface">
        <div className="mx-auto flex max-w-layout flex-col gap-4 px-5 py-6 sm:flex-row sm:items-center sm:justify-between lg:px-8">
          <div>
            <div className="mb-1 flex items-center gap-2 text-xs font-semibold text-muted">
              <Link to="/professor" className="hover:text-brand transition">Faculty Portal</Link>
              <span>/</span>
              <span className="text-ink">Integrity Monitoring</span>
              <span>/</span>
              <span className="text-brand font-bold">Page-Change Violations</span>
            </div>
            <div className="flex items-center gap-3">
              <Title size="page">Page-Change Alerts</Title>
              {activeSession ? (
                <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-500/15 border border-emerald-500/30 px-3 py-1 text-xs font-bold text-emerald-600 dark:text-emerald-400 animate-pulse">
                  <span className="size-2 rounded-full bg-emerald-500" />
                  QR Active: {activeSession.session_code} ({activeSession.remaining_seconds}s)
                </span>
              ) : (
                <span className="inline-flex items-center gap-1.5 rounded-full bg-muted/15 border border-line px-3 py-1 text-xs font-semibold text-muted">
                  <span className="size-2 rounded-full bg-muted" />
                  No Active QR Running
                </span>
              )}
            </div>
            <div className="mt-1 text-sm text-muted">
              Real-time monitoring of students who switch browser tabs or leave the attendance screen while the lecture QR is active.
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            <Link to="/professor">
              <Button variant="secondary" className="gap-2">
                <Icon name="arrow" className="size-4 rotate-180" /> Back to Live Class
              </Button>
            </Link>
            <Button
              variant="secondary"
              onClick={() => fetchViolations(false)}
              className="gap-2"
              title="Refresh violation list"
            >
              <Icon name="history" className="size-4" /> Refresh
            </Button>
            <Button
              variant={autoRefresh ? 'primary' : 'ghost'}
              onClick={() => setAutoRefresh(!autoRefresh)}
              className="gap-2 text-xs py-2 px-3"
            >
              <span className={`size-2 rounded-full ${autoRefresh ? 'bg-white animate-ping' : 'bg-muted'}`} />
              {autoRefresh ? 'Live Poll (3s)' : 'Polling Paused'}
            </Button>
            {violations.length > 0 && (
              <Button
                variant="ghost"
                onClick={handleClearLogs}
                disabled={clearing}
                className="gap-2 text-rose-500 hover:bg-rose-500/10"
              >
                <Icon name="trash" className="size-4" /> Clear Logs
              </Button>
            )}
          </div>
        </div>
      </section>

      {/* Main Content Area */}
      <div className="mx-auto max-w-layout px-5 py-8 lg:px-8">
        {actionMessage && (
          <div className="mb-6 rounded-xl border border-emerald-500/30 bg-emerald-500/10 p-3.5 text-xs font-semibold text-emerald-600 dark:text-emerald-400">
            {actionMessage}
          </div>
        )}

        {connectionError && (
          <div role="alert" className="mb-6 flex flex-col gap-3 rounded-xl border border-rose-500/30 bg-rose-500/10 p-4 text-sm text-rose-700 dark:text-rose-300 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <div className="font-bold">Page-monitor connection problem</div>
              <div className="mt-1">{connectionError}. Incident totals may be out of date.</div>
            </div>
            <Button variant="secondary" onClick={() => fetchViolations(false)} className="shrink-0">Try again</Button>
          </div>
        )}

        {/* Live Active Session Banner */}
        {activeSession && (
          <div className="mb-6 rounded-2xl border border-emerald-500/30 bg-emerald-500/10 p-5 shadow-card">
            <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
              <div className="flex items-center gap-3">
                <div className="grid size-11 place-items-center rounded-xl bg-emerald-500 text-white font-bold">
                  <Icon name="alert" className="size-6 text-white" />
                </div>
                <div>
                  <div className="text-xs font-bold uppercase tracking-wider text-emerald-700 dark:text-emerald-400">
                    Active Classroom QR Session in Progress
                  </div>
                  <div className="text-base font-bold text-ink">
                    {activeSession.subject_code} - {activeSession.subject_name} &bull; Code: {activeSession.session_code}
                  </div>
                </div>
              </div>
              <div className="flex items-center gap-3">
                <div className="text-right">
                  <div className="text-xs text-muted">Expires In</div>
                  <div className="font-mono text-xl font-extrabold text-emerald-600 dark:text-emerald-400">
                    {activeSession.remaining_seconds}s
                  </div>
                </div>
                <Link to="/professor">
                  <Button className="bg-emerald-600 hover:bg-emerald-700 text-white font-bold text-xs py-2 px-3">
                    View Live Session QR
                  </Button>
                </Link>
              </div>
            </div>
          </div>
        )}

        {/* Metric Cards */}
        <div className="grid grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-4">
          <MetricCard
            label="Total Incident Logs"
            value={totalCount}
            detail="Recorded while QR was active"
            icon="file"
            tone="brand"
          />
          <MetricCard
            label="Unique Flagged Students"
            value={flaggedCount}
            detail="Students who left attendance tab"
            icon="users"
            tone={flaggedCount > 0 ? 'danger' : 'success'}
          />
          <MetricCard
            label="Active Monitoring"
            value={activeSession ? 'Live' : 'Waiting'}
            detail={activeSession ? `Session ${activeSession.session_code}` : 'Starts when a QR session is active'}
            icon="eye"
            tone={activeSession ? 'success' : 'gold'}
          />
          <MetricCard
            label="Latest Incident"
            value={violations.length > 0 ? violations[0].detected_time : 'No incidents'}
            detail={violations.length > 0 ? violations[0].student_name : 'No page changes have been recorded'}
            icon="clock"
            tone="brand"
          />
        </div>

        {/* Filter & Search Bar */}
        <div className="mt-8 flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between rounded-2xl border border-line bg-surface p-4 shadow-sm">
          <div className="relative flex-1 max-w-md">
            <Icon name="search" className="absolute left-3.5 top-1/2 size-4 -translate-y-1/2 text-muted" />
            <input
              type="text"
              placeholder="Search by student name, scholar number, roll no..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              className="w-full rounded-xl border border-line bg-canvas pl-10 pr-4 py-2.5 text-sm text-ink outline-none placeholder:text-muted focus:border-brand"
            />
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <span className="text-xs font-semibold text-muted">Filter:</span>
            {(
              [
                { id: 'all', label: 'All Events' },
                { id: 'tab_switched', label: 'Tab Switched' },
                { id: 'window_blurred', label: 'Window Blurred' },
                { id: 'navigated_away', label: 'Navigated Away' },
              ] as const
            ).map((f) => (
              <button
                key={f.id}
                onClick={() => setFilterType(f.id)}
                className={`rounded-xl px-3 py-1.5 text-xs font-semibold transition ${
                  filterType === f.id
                    ? 'bg-brand text-white shadow-sm'
                    : 'bg-canvas text-muted hover:text-ink hover:bg-surface border border-line'
                }`}
              >
                {f.label}
              </button>
            ))}
          </div>
        </div>

        {/* View Toggle */}
        <div className="mt-6 flex items-center gap-2">
          <button
            onClick={() => setViewMode('students')}
            className={`rounded-xl px-4 py-2 text-sm font-bold transition ${
              viewMode === 'students'
                ? 'bg-brand text-white shadow-sm'
                : 'bg-surface text-muted hover:text-ink border border-line'
            }`}
          >
            <Icon name="users" className="mr-1.5 inline size-4" />
            Per-Student Summary ({studentSummary.length})
          </button>
          <button
            onClick={() => setViewMode('incidents')}
            className={`rounded-xl px-4 py-2 text-sm font-bold transition ${
              viewMode === 'incidents'
                ? 'bg-brand text-white shadow-sm'
                : 'bg-surface text-muted hover:text-ink border border-line'
            }`}
          >
            <Icon name="file" className="mr-1.5 inline size-4" />
            All Incidents ({filteredViolations.length})
          </button>
        </div>

        {/* ===== Student Summary View ===== */}
        {viewMode === 'students' && (
          <div className="mt-4 rounded-2xl border border-line bg-surface shadow-card overflow-hidden">
            <div className="flex items-center justify-between border-b border-line px-6 py-4">
              <div>
                <Title size="card">Student Tab-Switch Summary</Title>
                <div className="text-xs text-muted mt-0.5">
                  Per-student breakdown of how many times they changed tabs or left the attendance page
                </div>
              </div>
              <span className="rounded-full bg-brand-pale px-3 py-1 text-xs font-bold text-brand">
                {studentSummary.length} students
              </span>
            </div>

            {loading ? (
              <div className="p-12 text-center text-sm text-muted">
                <div className="mx-auto size-8 animate-spin rounded-full border-2 border-brand border-t-transparent mb-3" />
                Loading...
              </div>
            ) : studentSummary.length === 0 ? (
              <div className="p-16 text-center">
                <div className="mx-auto grid size-16 place-items-center rounded-2xl bg-success-soft text-success mb-3">
                  <Icon name="check" className="size-8" />
                </div>
                <h3 className="text-base font-bold text-ink">No Students Flagged</h3>
                <p className="mt-1 text-xs text-muted max-w-md mx-auto">
                  All students maintained active focus on the attendance page.
                </p>
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-sm">
                  <thead>
                    <tr className="border-b border-line bg-canvas text-xs font-bold uppercase tracking-wider text-muted">
                      <th className="px-6 py-3.5">Student</th>
                      <th className="px-6 py-3.5">Scholar No</th>
                      <th className="px-6 py-3.5 text-center">Total Switches</th>
                      <th className="px-6 py-3.5 text-center">Tab Switches</th>
                      <th className="px-6 py-3.5 text-center">Window Blurs</th>
                      <th className="px-6 py-3.5 text-center">Navigated Away</th>
                      <th className="px-6 py-3.5 text-center">Sessions</th>
                      <th className="px-6 py-3.5 text-right">Threat Level</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-line">
                    {studentSummary.map((s) => {
                      const threat =
                        s.total_switches >= 10
                          ? { label: 'High Risk', color: 'bg-rose-500/15 text-rose-600 dark:text-rose-400 border-rose-500/30' }
                          : s.total_switches >= 5
                          ? { label: 'Moderate', color: 'bg-amber-500/15 text-amber-600 dark:text-amber-400 border-amber-500/30' }
                          : { label: 'Low', color: 'bg-slate-500/15 text-slate-600 dark:text-slate-400 border-slate-500/30' };

                      return (
                        <tr key={s.student_id} className="transition hover:bg-canvas/60">
                          <td className="px-6 py-4">
                            <div className="flex items-center gap-3">
                              <div className="grid size-9 shrink-0 place-items-center rounded-xl bg-rose-500/10 border border-rose-500/25 font-bold text-rose-500 text-xs">
                                {s.student_name
                                  .split(' ')
                                  .map((n) => n[0])
                                  .slice(0, 2)
                                  .join('')}
                              </div>
                              <div className="min-w-0">
                                <div className="font-bold text-ink truncate">{s.student_name}</div>
                                <div className="text-xs text-muted truncate">{s.student_department} &bull; Roll: {s.roll_number}</div>
                              </div>
                            </div>
                          </td>
                          <td className="px-6 py-4 font-mono text-xs font-semibold text-ink">
                            {s.scholar_number}
                          </td>
                          <td className="px-6 py-4 text-center">
                            <span className="inline-grid size-9 place-items-center rounded-xl bg-rose-500/15 border border-rose-500/30 font-mono text-base font-extrabold text-rose-600 dark:text-rose-400">
                              {s.total_switches}
                            </span>
                          </td>
                          <td className="px-6 py-4 text-center">
                            {s.tab_switches > 0 ? (
                              <span className="inline-flex items-center gap-1 rounded-full bg-rose-500/10 border border-rose-500/25 px-2 py-0.5 text-xs font-bold text-rose-600 dark:text-rose-400">
                                {s.tab_switches}×
                              </span>
                            ) : (
                              <span className="text-xs text-muted">0</span>
                            )}
                          </td>
                          <td className="px-6 py-4 text-center">
                            {s.window_blurs > 0 ? (
                              <span className="inline-flex items-center gap-1 rounded-full bg-amber-500/10 border border-amber-500/25 px-2 py-0.5 text-xs font-bold text-amber-600 dark:text-amber-400">
                                {s.window_blurs}×
                              </span>
                            ) : (
                              <span className="text-xs text-muted">0</span>
                            )}
                          </td>
                          <td className="px-6 py-4 text-center">
                            {s.navigations > 0 ? (
                              <span className="inline-flex items-center gap-1 rounded-full bg-purple-500/10 border border-purple-500/25 px-2 py-0.5 text-xs font-bold text-purple-600 dark:text-purple-400">
                                {s.navigations}×
                              </span>
                            ) : (
                              <span className="text-xs text-muted">0</span>
                            )}
                          </td>
                          <td className="px-6 py-4 text-center text-xs font-semibold text-muted">
                            {s.sessions.size}
                          </td>
                          <td className="px-6 py-4 text-right">
                            <span className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-1 text-[11px] font-bold ${threat.color}`}>
                              ⚠️ {threat.label}
                            </span>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        )}

        {/* ===== All Incidents View ===== */}
        {viewMode === 'incidents' && (
          <div className="mt-4 rounded-2xl border border-line bg-surface shadow-card overflow-hidden">
            <div className="flex items-center justify-between border-b border-line px-6 py-4">
              <div>
                <Title size="card">Flagged Page-Change Incidents</Title>
                <div className="text-xs text-muted mt-0.5">
                  Individual event log of each detected tab switch, window blur, or navigation away
                </div>
              </div>
              <span className="rounded-full bg-brand-pale px-3 py-1 text-xs font-bold text-brand">
                {filteredViolations.length} records
              </span>
            </div>

            {loading ? (
              <div className="p-12 text-center text-sm text-muted">
                <div className="mx-auto size-8 animate-spin rounded-full border-2 border-brand border-t-transparent mb-3" />
                Loading integrity violation records...
              </div>
            ) : filteredViolations.length === 0 ? (
              <div className="p-16 text-center">
                <div className="mx-auto grid size-16 place-items-center rounded-2xl bg-success-soft text-success mb-3">
                  <Icon name="check" className="size-8" />
                </div>
                <h3 className="text-base font-bold text-ink">No Page-Change Violations Recorded</h3>
                <p className="mt-1 text-xs text-muted max-w-md mx-auto">
                  {searchQuery || filterType !== 'all'
                    ? 'No records match your search/filter criteria. Try resetting filters.'
                    : 'All students maintained active focus on the attendance page while lecture QR sessions were running.'}
                </p>
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-sm">
                  <thead>
                    <tr className="border-b border-line bg-canvas text-xs font-bold uppercase tracking-wider text-muted">
                      <th className="px-6 py-3.5">Student</th>
                      <th className="px-6 py-3.5">Scholar & Roll No</th>
                      <th className="px-6 py-3.5">Lecture / Session</th>
                      <th className="px-6 py-3.5">Incident Type</th>
                      <th className="px-6 py-3.5">Detected At</th>
                      <th className="px-6 py-3.5 text-right">Integrity Status</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-line">
                    {filteredViolations.map((item) => {
                      const badge = getEventBadge(item.event_type);
                      return (
                        <tr key={item.log_id} className="transition hover:bg-canvas/60">
                          <td className="px-6 py-4">
                            <div className="flex items-center gap-3">
                              <div className="grid size-9 shrink-0 place-items-center rounded-xl bg-brand-pale font-bold text-brand text-xs">
                                {item.student_name
                                  .split(' ')
                                  .map((n) => n[0])
                                  .slice(0, 2)
                                  .join('')}
                              </div>
                              <div className="min-w-0">
                                <div className="font-bold text-ink truncate">{item.student_name}</div>
                                <div className="text-xs text-muted truncate">{item.student_department}</div>
                              </div>
                            </div>
                          </td>
                          <td className="px-6 py-4">
                            <div className="font-mono text-xs font-semibold text-ink">{item.scholar_number}</div>
                            <div className="text-xs text-muted font-mono">Roll: {item.roll_number}</div>
                          </td>
                          <td className="px-6 py-4">
                            <div className="font-semibold text-ink text-xs">{item.subject_code}</div>
                            <div className="font-mono text-xs text-muted">{item.session_code}</div>
                          </td>
                          <td className="px-6 py-4">
                            <span className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-semibold ${badge.color}`}>
                              <Icon name="alert" className="size-3" />
                              {badge.label}
                            </span>
                            {item.details && (
                              <div className="text-[11px] text-muted mt-1 truncate max-w-xs" title={item.details}>
                                {item.details}
                              </div>
                            )}
                          </td>
                          <td className="px-6 py-4 whitespace-nowrap">
                            <div className="font-mono text-xs text-ink">{item.detected_time}</div>
                            <div className="text-[11px] text-muted">{item.detected_at_formatted.split(',')[0]}</div>
                          </td>
                          <td className="px-6 py-4 text-right whitespace-nowrap">
                            <span className="inline-flex items-center gap-1 rounded-full bg-rose-500/10 border border-rose-500/20 px-2.5 py-1 text-[11px] font-bold text-rose-600 dark:text-rose-400">
                              Flagged
                            </span>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        )}
      </div>
    </main>
  );
}

export default PageViolationsPage;

