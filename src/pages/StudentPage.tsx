import React, { useState, useEffect, useRef } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Html5Qrcode } from 'html5-qrcode';
import { Title, Eyebrow } from '@/components/ui/Typography';
import { Button } from '@/components/ui/Button';
import { Icon } from '@/components/ui/Icon';
import { api } from '@/api/client';
import { useAuth } from '@/context/AuthContext';

export function StudentPage() {
  const { user } = useAuth();
  const navigate = useNavigate();

  const [loading, setLoading] = useState(true);
  const [studentInfo, setStudentInfo] = useState<any>(null);
  const [overallStats, setOverallStats] = useState({
    total_sessions: 0,
    attended_sessions: 0,
    missed_sessions: 0,
    percentage: 100,
    eligible: true,
  });
  const [subjectStats, setSubjectStats] = useState<any[]>([]);
  const [recentLogs, setRecentLogs] = useState<any[]>([]);

  // Manual code input
  const [manualCode, setManualCode] = useState('');
  const [marking, setMarking] = useState(false);
  const [checkinMessage, setCheckinMessage] = useState<{ type: 'success' | 'error'; text: string } | null>(null);

  // Scanner state
  const [scannerActive, setScannerActive] = useState(false);
  const [scannerError, setScannerError] = useState<string | null>(null);
  const html5QrCodeRef = useRef<Html5Qrcode | null>(null);

  const fetchStudentData = async () => {
    try {
      setLoading(true);
      const res = await api.get('/api/student/dashboard');
      if (res.success) {
        setStudentInfo(res.student);
        if (res.overall) setOverallStats(res.overall);
        if (res.stats) setSubjectStats(res.stats);
        if (res.recent_logs) setRecentLogs(res.recent_logs);
      }
    } catch (err: any) {
      if (err?.status === 401) {
        navigate('/student/login');
      }
    } finally {
      setLoading(false);
    }
  };

  const lastReportedTimeRef = useRef<number>(0);

  const reportPageChange = (eventType: string, details: string) => {
    const now = Date.now();
    if (now - lastReportedTimeRef.current < 2500) {
      return;
    }
    lastReportedTimeRef.current = now;

    const payload = JSON.stringify({
      event_type: eventType,
      details: details,
    });

    if (typeof navigator !== 'undefined' && navigator.sendBeacon) {
      const blob = new Blob([payload], { type: 'application/json' });
      try {
        if (navigator.sendBeacon('/api/student/report-page-change', blob)) {
          return;
        }
      } catch {
        // Fallback to fetch
      }
    }

    api.post('/api/student/report-page-change', {
      event_type: eventType,
      details: details,
    }).catch(() => {});
  };

  useEffect(() => {
    fetchStudentData();

    const handleVisibilityChange = () => {
      if (document.hidden) {
        reportPageChange('tab_switched', 'Student switched tab or minimized browser window');
      }
    };

    const handleWindowBlur = () => {
      reportPageChange('window_blurred', 'Student switched application or clicked away from browser');
    };

    const handleBeforeUnload = () => {
      reportPageChange('navigated_away', 'Student closed tab or navigated away from portal');
    };

    document.addEventListener('visibilitychange', handleVisibilityChange);
    window.addEventListener('blur', handleWindowBlur);
    window.addEventListener('beforeunload', handleBeforeUnload);

    return () => {
      reportPageChange('page_navigated', 'Student navigated away from attendance page');
      document.removeEventListener('visibilitychange', handleVisibilityChange);
      window.removeEventListener('blur', handleWindowBlur);
      window.removeEventListener('beforeunload', handleBeforeUnload);
      stopScanner();
    };
  }, []);

  const markAttendanceRequest = async (payload: { session_code?: string; token?: string; session_id?: number; sig?: string }) => {
    setMarking(true);
    setCheckinMessage(null);
    try {
      const res = await api.post('/api/mark-attendance', payload);
      if (res.success) {
        setCheckinMessage({
          type: 'success',
          text: `Success! Attendance marked for ${res.subject_code || 'session'} at ${res.scanned_at || 'now'}.`,
        });
        setManualCode('');
        stopScanner();
        // Refresh dashboard data
        await fetchStudentData();
      } else {
        setCheckinMessage({
          type: 'error',
          text: res.message || 'Failed to mark attendance.',
        });
      }
    } catch (err: any) {
      setCheckinMessage({
        type: 'error',
        text: err.message || 'Error communicating with attendance server.',
      });
    } finally {
      setMarking(false);
    }
  };

  const handleManualCodeSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!manualCode.trim()) return;
    markAttendanceRequest({ session_code: manualCode.trim().toUpperCase() });
  };

  // Start QR Camera Scanner
  const startScanner = async () => {
    setScannerError(null);
    setScannerActive(true);

    try {
      // Delay slightly for DOM node to mount
      setTimeout(async () => {
        try {
          const scanner = new Html5Qrcode('qr-reader-container');
          html5QrCodeRef.current = scanner;

          await scanner.start(
            { facingMode: 'environment' },
            {
              fps: 10,
              qrbox: { width: 220, height: 220 },
            },
            (decodedText) => {
              // Successfully decoded QR code
              try {
                // Check if JSON payload or plain code
                if (decodedText.startsWith('{') && decodedText.endsWith('}')) {
                  const parsed = JSON.parse(decodedText);
                  markAttendanceRequest({
                    token: parsed.token,
                    session_id: parsed.session_id,
                    session_code: parsed.session_code,
                    sig: parsed.sig,
                  });
                } else {
                  markAttendanceRequest({ session_code: decodedText.trim().toUpperCase() });
                }
              } catch {
                markAttendanceRequest({ session_code: decodedText.trim().toUpperCase() });
              }
            },
            () => {
              // Frame parse failure; ignore
            }
          );
        } catch (camErr: any) {
          setScannerError(camErr.message || 'Unable to access camera. Please allow camera permissions.');
          setScannerActive(false);
        }
      }, 100);
    } catch (err: any) {
      setScannerError('Camera initialization error');
      setScannerActive(false);
    }
  };

  const stopScanner = async () => {
    if (html5QrCodeRef.current) {
      try {
        await html5QrCodeRef.current.stop();
        html5QrCodeRef.current.clear();
      } catch {
        // scanner stop error ignore
      }
      html5QrCodeRef.current = null;
    }
    setScannerActive(false);
  };

  const studentName: string = studentInfo?.name || user?.name || 'Student';
  const scholarNo = studentInfo?.scholar_number || user?.scholar_number || 'N/A';
  const rollNo = studentInfo?.roll_number || user?.roll_number || 'N/A';
  const department = studentInfo?.department || user?.department || 'Computer Science & Engineering';
  const section = studentInfo?.section || user?.section || 'A';

  // Conic gradient percentage for ring
  const ringPct = Math.min(100, Math.max(0, overallStats.percentage));

  return (
    <main className="min-h-content">
      {/* Student Profile Header */}
      <section className="border-b border-line bg-surface">
        <div className="mx-auto flex max-w-layout flex-col gap-5 px-5 py-8 sm:flex-row sm:items-center sm:justify-between lg:px-8">
          <div className="flex items-center gap-4">
            <div className="grid size-14 place-items-center rounded-2xl bg-brand-pale text-lg font-bold text-brand shadow-sm">
              {studentName
                .split(' ')
                .map((n) => n[0])
                .slice(0, 2)
                .join('')}
            </div>
            <div>
              <div className="mb-1 inline-flex items-center gap-1.5 text-xs font-bold text-success">
                <Icon name="check" className="size-3" /> Verified Student
              </div>
              <Title size="page">{studentName}</Title>
              <div className="mt-1 flex flex-wrap items-center gap-2 text-sm text-muted">
                <span>{scholarNo} &bull; {department} &bull; Roll No. {rollNo}</span>
                <span className="rounded-md bg-brand-pale px-2 py-0.5 text-xs font-bold text-brand">
                  Section {section}
                </span>
              </div>
            </div>
          </div>
          <Link to="/password">
            <Button variant="secondary">
              <Icon name="lock" className="size-4" /> Change Password
            </Button>
          </Link>
        </div>
      </section>

      <div className="mx-auto max-w-layout px-5 py-8 lg:px-8">
        <div className="grid gap-6 lg:grid-cols-student">
          {/* Overall Attendance Summary */}
          <div className="min-w-0 rounded-2xl border border-line bg-surface p-5 shadow-card sm:p-6">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <Eyebrow>Overall Attendance</Eyebrow>
                <Title size="card">Semester Overview</Title>
              </div>
              <span
                className={`rounded-full px-3 py-1 text-xs font-bold ${
                  overallStats.eligible ? 'bg-success-soft text-success' : 'bg-danger-soft text-danger'
                }`}
              >
                {overallStats.eligible ? 'Exam Eligible (≥75%)' : 'Shortage (<75%)'}
              </span>
            </div>

            <div className="mt-7 flex flex-col items-center gap-8 sm:flex-row">
              {/* Dynamic CSS Conic Gradient Ring */}
              <div
                className="grid size-40 shrink-0 place-items-center rounded-full shadow-inner transition-all duration-700"
                style={{
                  background: `conic-gradient(var(--color-success) 0% ${ringPct}%, var(--color-soft) ${ringPct}% 100%)`,
                }}
              >
                <div className="grid size-28 place-items-center rounded-full bg-surface text-center shadow-sm">
                  <div>
                    <div className="text-3xl font-bold text-ink">{overallStats.percentage}%</div>
                    <div className="text-xs text-muted">Overall</div>
                  </div>
                </div>
              </div>

              <div className="grid flex-1 grid-cols-2 gap-3">
                <div className="rounded-xl bg-soft p-4">
                  <div className="text-xs text-muted">Classes Held</div>
                  <div className="mt-1 text-xl font-bold text-ink">{overallStats.total_sessions}</div>
                </div>
                <div className="rounded-xl bg-success-soft p-4">
                  <div className="text-xs text-success">Attended</div>
                  <div className="mt-1 text-xl font-bold text-ink">{overallStats.attended_sessions}</div>
                </div>
                <div className="rounded-xl bg-danger-soft p-4">
                  <div className="text-xs text-danger">Missed</div>
                  <div className="mt-1 text-xl font-bold text-ink">{overallStats.missed_sessions}</div>
                </div>
                <div className="rounded-xl bg-gold-soft p-4">
                  <div className="text-xs text-gold-strong">Mandatory Minimum</div>
                  <div className="mt-1 text-xl font-bold text-ink">75%</div>
                </div>
              </div>
            </div>
          </div>

          {/* Quick Check-In / QR Scanner Card */}
          <div className="min-w-0 rounded-2xl border border-line bg-brand-deep p-5 text-white shadow-card sm:p-6">
            <div className="flex items-start justify-between gap-3">
              <div className="min-w-0">
                <div className="text-xs font-bold uppercase tracking-wider text-white-dim">Quick Check-in</div>
                <div className="mt-1 text-lg font-bold">Scan Attendance Code</div>
              </div>
              <div className="grid size-10 shrink-0 place-items-center rounded-xl bg-white-faint text-gold">
                <Icon name="camera" />
              </div>
            </div>

            {/* Checkin Response Feedback */}
            {checkinMessage && (
              <div
                className={`mt-4 rounded-xl p-3 text-xs font-medium ${
                  checkinMessage.type === 'success'
                    ? 'border border-emerald-500 bg-emerald-950/80 text-emerald-200'
                    : 'border border-rose-500 bg-rose-950/80 text-rose-200'
                }`}
              >
                {checkinMessage.text}
              </div>
            )}

            {/* Camera Viewfinder */}
            {scannerActive ? (
              <div className="mt-5 overflow-hidden rounded-2xl border border-white-soft bg-black p-2 text-center">
                <div id="qr-reader-container" className="size-full overflow-hidden rounded-xl" />
                <Button variant="secondary" className="mt-3 w-full text-white border-white-faint" onClick={stopScanner}>
                  Close Camera
                </Button>
              </div>
            ) : (
              <div className="mt-5 rounded-2xl border border-dashed border-white-soft p-5 text-center">
                <Icon name="qr" className="mx-auto size-8 text-gold" />
                <div className="mt-2 text-sm font-semibold">Camera QR Scanner</div>
                <div className="mt-0.5 text-xs text-white-muted">Point your camera at projected lecture QR</div>
                <Button
                  className="mt-3 bg-white-faint text-white hover:bg-white-soft py-2 px-4 text-xs font-semibold"
                  onClick={startScanner}
                >
                  <Icon name="camera" className="size-4" /> Open Camera Scanner
                </Button>
              </div>
            )}

            {scannerError && (
              <div className="mt-2 text-xs text-rose-300">{scannerError}</div>
            )}

            <div className="my-4 flex items-center gap-3 text-xs text-white-dim">
              <span className="h-px flex-1 bg-white-faint" />
              OR ENTER SESSION CODE
              <span className="h-px flex-1 bg-white-faint" />
            </div>

            {/* Manual Code Input */}
            <form onSubmit={handleManualCodeSubmit} className="flex gap-2">
              <input
                className="min-w-0 flex-1 rounded-xl border border-white-faint bg-white-faint px-4 py-3 font-mono text-sm font-bold uppercase tracking-widest text-white outline-none placeholder:text-white-dim focus:border-gold"
                placeholder="e.g. BR2601"
                maxLength={10}
                value={manualCode}
                onChange={(e) => setManualCode(e.target.value.toUpperCase())}
                required
              />
              <Button
                type="submit"
                disabled={marking}
                className="bg-gold text-brand-deep hover:bg-gold-soft font-bold px-5"
              >
                {marking ? '...' : 'Mark'}
              </Button>
            </form>

            {/* Integrity Notice */}
            <div className="mt-4 flex items-start gap-2.5 rounded-xl border border-amber-500/20 bg-amber-500/10 p-3 text-xs text-amber-200">
              <Icon name="alert" className="mt-0.5 size-4 shrink-0 text-amber-400" />
              <div>
                <span className="font-semibold text-amber-300">Integrity Check:</span> Switching tabs, minimizing the browser, or leaving this page while an attendance QR is running is logged and visible on the faculty monitor.
              </div>
            </div>
          </div>
        </div>

        {/* Enrolled Courses / Subject-wise Progress */}
        <div className="mt-8">
          <div className="mb-4 flex items-end justify-between">
            <div>
              <Title size="card">Enrolled Courses</Title>
              <div className="mt-1 text-sm text-muted">Subject-level attendance and examination eligibility</div>
            </div>
            <span className="text-xs font-semibold text-muted">{subjectStats.length} courses</span>
          </div>

          <div className="grid gap-4 md:grid-cols-3">
            {subjectStats.map((sub) => {
              const eligible = sub.percentage >= 75.0;
              const tone = eligible ? 'bg-success' : 'bg-danger';

              return (
                <div key={sub.subject_id} className="rounded-2xl border border-line bg-surface p-5 shadow-card">
                  <div className="flex items-start justify-between">
                    <span className="rounded-lg bg-brand-pale px-2.5 py-1 font-mono text-xs font-bold text-brand">
                      {sub.subject_code}
                    </span>
                    <span
                      className={`rounded-full px-2.5 py-1 text-xs font-bold ${
                        eligible ? 'bg-success-soft text-success' : 'bg-danger-soft text-danger'
                      }`}
                    >
                      {eligible ? 'Eligible' : 'Shortage'}
                    </span>
                  </div>

                  <div className="mt-4 font-semibold text-ink">{sub.subject_name}</div>
                  <div className="mt-4 flex items-end justify-between">
                    <div className="text-3xl font-bold text-ink">{sub.percentage}%</div>
                    <div className="text-xs text-muted">
                      {sub.attended_sessions || 0} / {sub.total_sessions || 0} attended
                    </div>
                  </div>

                  <div className="mt-3 h-2 overflow-hidden rounded-full bg-soft">
                    <div
                      className={`h-full rounded-full ${tone} transition-all duration-500`}
                      style={{ width: `${Math.min(100, sub.percentage)}%` }}
                    />
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        {/* Recent Attendance Scans */}
        <div className="mt-8 overflow-hidden rounded-2xl border border-line bg-surface shadow-card">
          <div className="border-b border-line p-5">
            <Title size="card">Recent Verified Check-ins</Title>
            <div className="mt-1 text-xs text-muted">Your verified attendance entries on campus Wi-Fi</div>
          </div>

          <div className="divide-y divide-line">
            {recentLogs.length > 0 ? (
              recentLogs.map((log, idx) => (
                <div
                  key={idx}
                  className="grid gap-2 px-5 py-4 text-sm sm:grid-cols-log sm:items-center hover:bg-soft"
                >
                  <div className="text-xs text-muted">{log.scanned_at_formatted || 'Recently'}</div>
                  <div className="font-medium text-ink">
                    {log.subject_code} &bull; {log.subject_name}
                  </div>
                  <div className="font-mono text-xs text-muted">{log.session_code}</div>
                  <span className="w-fit rounded-full bg-success-soft px-2.5 py-1 text-xs font-bold text-success">
                    {log.status || 'Present'}
                  </span>
                </div>
              ))
            ) : (
              <div className="p-8 text-center text-sm text-muted">No attendance scans recorded yet.</div>
            )}
          </div>
        </div>
      </div>
    </main>
  );
}
export default StudentPage;
