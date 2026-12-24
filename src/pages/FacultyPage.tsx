import React, { useState, useEffect, useRef } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Title, Eyebrow } from '@/components/ui/Typography';
import { Button } from '@/components/ui/Button';
import { MetricCard } from '@/components/ui/MetricCard';
import { Field, SelectField } from '@/components/ui/Fields';
import { Icon } from '@/components/ui/Icon';
import { api } from '@/api/client';
import { useAuth } from '@/context/AuthContext';
import { useClassSession } from '@/context/ClassSessionContext';

interface Subject {
  subject_id: number;
  subject_code: string;
  subject_name: string;
  semester?: number;
  section?: string;
}

interface StudentItem {
  user_id: number;
  name: string;
  scholar_number?: string;
  roll_number?: string;
  section?: string;
  is_present?: boolean;
  scanned_at_formatted?: string;
  has_violation?: boolean;
  violation_count?: number;
  last_violation_at?: string;
}

export function FacultyPage() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const { setSessionActive } = useClassSession();

  // Dashboard Data
  const [subjects, setSubjects] = useState<Subject[]>([]);
  const [selectedSubjectId, setSelectedSubjectId] = useState<number | string>('');
  const [selectedSection, setSelectedSection] = useState<string>('A');
  const [professorIdCode, setProfessorIdCode] = useState<string>('');
  const [studentsMasterList, setStudentsMasterList] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);

  // Active Session State
  const [activeSession, setActiveSession] = useState<any | null>(null);
  const [remainingSeconds, setRemainingSeconds] = useState(60);
  const [isExpired, setIsExpired] = useState(false);
  const [sessionAttendees, setSessionAttendees] = useState<StudentItem[]>([]);
  const [sessionViolationsCount, setSessionViolationsCount] = useState<number>(0);
  const [activeFilter, setActiveFilter] = useState<'all' | 'present' | 'absent'>('all');
  const [searchQuery, setSearchQuery] = useState('');

  // Manual attendance (late arrival / missed scan)
  const [manualRollNumber, setManualRollNumber] = useState('');
  const [markingManual, setMarkingManual] = useState(false);
  const [manualFeedback, setManualFeedback] = useState<{ type: 'success' | 'error'; message: string } | null>(null);
  const refreshRosterRef = useRef<(() => void) | null>(null);

  // Fullscreen QR projection (for students at the back of the class)
  const [qrFullscreen, setQrFullscreen] = useState(false);

  // Wi-Fi Modal State
  const [wifiModalOpen, setWifiModalOpen] = useState(false);
  const [wifiInfo, setWifiInfo] = useState({
    wifi_ssid: 'MANIT',
    wifi_password: '',
    configured_network: '',
    effective_subnet: '',
    server_ip: '',
  });
  const [savingWifi, setSavingWifi] = useState(false);

  // Subject Management Modal
  const [subjectModalOpen, setSubjectModalOpen] = useState(false);
  const [newSubjCode, setNewSubjCode] = useState('');
  const [newSubjName, setNewSubjName] = useState('');
  const [newSubjSem, setNewSubjSem] = useState('5');
  const [newSubjSection, setNewSubjSection] = useState('A');
  const [subjectError, setSubjectError] = useState<string | null>(null);

  // Audio & polling refs
  const knownScansRef = useRef<Set<number>>(new Set());
  const countdownTimerRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const pollingTimerRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const [pollError, setPollError] = useState<string | null>(null);
  const [lastUpdated, setLastUpdated] = useState<string | null>(null);

  const playCheckinChime = () => {
    try {
      const AudioCtx = window.AudioContext || (window as any).webkitAudioContext;
      if (!AudioCtx) return;
      const ctx = new AudioCtx();
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = 'sine';
      osc.frequency.setValueAtTime(587.33, ctx.currentTime); // D5
      osc.frequency.exponentialRampToValueAtTime(880, ctx.currentTime + 0.15); // A5
      gain.gain.setValueAtTime(0.2, ctx.currentTime);
      gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.35);
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start();
      osc.stop(ctx.currentTime + 0.35);
    } catch {
      // Audio autoplay restrictions
    }
  };

  // Load professor dashboard data scoped to the target section
  const loadDashboard = async (sectionOverride?: string) => {
    const targetSection = (sectionOverride || selectedSection || 'A').trim().toUpperCase();
    try {
      setLoading(true);
      const data = await api.get(`/api/professor/dashboard?section=${encodeURIComponent(targetSection)}`);
      if (data.success) {
        const fetchedSubjects: Subject[] = data.subjects || [];
        setSubjects(fetchedSubjects);
        const matchingSubjects = fetchedSubjects.filter(
          (sub) => !sub.section || sub.section.trim().toUpperCase() === targetSection
        );
        setSelectedSubjectId((prev) => {
          const stillValid = matchingSubjects.some((sub) => String(sub.subject_id) === String(prev));
          if (stillValid) return prev;
          return matchingSubjects.length > 0 ? matchingSubjects[0].subject_id : '';
        });
        if (data.professor_id_code) {
          setProfessorIdCode(data.professor_id_code);
        }
        setStudentsMasterList(
          (data.students_list || []).filter(
            (s: any) => !targetSection || String(s.section || '').trim().toUpperCase() === targetSection
          )
        );
        if (data.wifi_info) {
          setWifiInfo(data.wifi_info);
        }
        if (data.active_session && !activeSession) {
          setActiveSession(data.active_session);
          setRemainingSeconds(data.active_session.ttl_seconds || 0);
          setIsExpired((data.active_session.ttl_seconds || 0) <= 0);
        }
      }
    } catch (err: any) {
      if (err?.status === 401) {
        navigate('/professor/login');
      }
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadDashboard(selectedSection);
    return () => {
      if (countdownTimerRef.current) clearInterval(countdownTimerRef.current);
      if (pollingTimerRef.current) clearInterval(pollingTimerRef.current);
    };
  }, [selectedSection]);

  // Countdown timer effect
  useEffect(() => {
    if (countdownTimerRef.current) clearInterval(countdownTimerRef.current);
    if (activeSession && !isExpired) {
      countdownTimerRef.current = setInterval(() => {
        setRemainingSeconds((prev) => {
          if (prev <= 1) {
            if (countdownTimerRef.current) clearInterval(countdownTimerRef.current);
            setIsExpired(true);
            return 0;
          }
          return prev - 1;
        });
      }, 1000);
    }
    return () => {
      if (countdownTimerRef.current) clearInterval(countdownTimerRef.current);
    };
  }, [activeSession?.session_id, isExpired]);

  // Sync the global class-session flag so the header can lock logout while the
  // QR timer is running. Only acts once a session exists; clears on expiry.
  useEffect(() => {
    if (activeSession) {
      setSessionActive(!isExpired);
    }
  }, [activeSession, isExpired, setSessionActive]);

  // Live polling attendees effect (2s interval, uncached, server-synced timer)
  useEffect(() => {
    if (!activeSession?.session_id) return;
    let cancelled = false;
    const activeSection = String(activeSession.section || '').trim().toUpperCase();

    const pollAttendees = async () => {
      try {
        const res = await api.get(`/api/session-attendees/${activeSession.session_id}`, {
          cache: 'no-store',
        });
        if (cancelled) return;
        if (res.success) {
          setPollError(null);
          if (typeof res.seconds_remaining === 'number') {
            setRemainingSeconds(res.seconds_remaining);
          }
          if (res.is_expired) {
            setIsExpired(true);
          }
          const serverSection = String(res.section || activeSection).trim().toUpperCase();
          const students: StudentItem[] = (res.students || []).filter(
            (s: StudentItem) => !serverSection || String(s.section || serverSection).trim().toUpperCase() === serverSection
          );

          // Detect new check-ins
          let hasNewScan = false;
          students.forEach((s) => {
            if (s.is_present && !knownScansRef.current.has(s.user_id)) {
              knownScansRef.current.add(s.user_id);
              hasNewScan = true;
            }
          });

          if (hasNewScan && knownScansRef.current.size > 0) {
            playCheckinChime();
          }

          if (res.violations_count !== undefined) {
            setSessionViolationsCount(res.violations_count);
          }

          setSessionAttendees(students);
          setLastUpdated(new Date().toLocaleTimeString());
        } else {
          setPollError(res.message || 'Unable to refresh live roster.');
        }
      } catch (err: any) {
        if (!cancelled) {
          setPollError(err?.message || 'Live updates temporarily unavailable.');
        }
      }
    };

    // Expose an on-demand refresh so manual attendance marks update instantly.
    refreshRosterRef.current = pollAttendees;
    pollAttendees();
    pollingTimerRef.current = setInterval(pollAttendees, 2000);
    return () => {
      cancelled = true;
      refreshRosterRef.current = null;
      if (pollingTimerRef.current) clearInterval(pollingTimerRef.current);
    };
  }, [activeSession?.session_id]);

  // Generate new session
  const handleGenerateSession = async () => {
    if (!selectedSubjectId) {
      alert('Please select or add a subject first.');
      return;
    }

    try {
      const res = await api.post('/api/generate-session', {
        subject_id: parseInt(String(selectedSubjectId)),
        section: selectedSection,
      });

      if (res.success) {
        if (!Number.isInteger(res.session_id)) {
          alert('The server did not return a valid session ID. Attendance was not started.');
          return;
        }
        knownScansRef.current.clear();
        setSessionAttendees([]);
        setPollError(null);
        setLastUpdated(null);
        setActiveSession(res);
        setRemainingSeconds(res.ttl_seconds || 60);
        setIsExpired(false);
      } else {
        alert(res.message || 'Failed to generate attendance session.');
      }
    } catch (err: any) {
      alert(err.message || 'Failed to generate session.');
    }
  };

  // Manually mark a student Present by roll number (late arrival / missed scan).
  // The server re-validates authentication, roll number, and section membership.
  const markAttendanceManually = async (rawRoll: string) => {
    const roll = (rawRoll || '').trim().toUpperCase();
    if (!activeSession?.session_id) {
      setManualFeedback({ type: 'error', message: 'Start a session first, then add attendance manually.' });
      return;
    }
    if (!roll) {
      setManualFeedback({ type: 'error', message: 'Enter a roll number.' });
      return;
    }
    setMarkingManual(true);
    setManualFeedback(null);
    try {
      const res = await api.post('/api/mark-attendance-manual', {
        session_id: activeSession.session_id,
        roll_number: roll,
      });
      if (res.success) {
        setManualFeedback({ type: 'success', message: res.message });
        setManualRollNumber('');
        refreshRosterRef.current?.();
      } else {
        setManualFeedback({ type: 'error', message: res.message || 'Could not mark attendance.' });
      }
    } catch (err: any) {
      // The API throws for wrong roll numbers / section mismatches; surface the reason.
      setManualFeedback({ type: 'error', message: err?.message || 'Could not mark attendance.' });
    } finally {
      setMarkingManual(false);
    }
  };

  const handleManualAttendanceSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    markAttendanceManually(manualRollNumber);
  };

  // Fullscreen QR projection. The fixed overlay covers the viewport in every
  // context; the Fullscreen API is a best-effort bonus for true monitor-wide
  // projection (it is silently ignored where blocked, e.g. inside an iframe).
  const enterQrFullscreen = () => {
    setQrFullscreen(true);
    try {
      document.documentElement.requestFullscreen?.().catch(() => {});
    } catch {
      /* Fullscreen API unavailable — the overlay still works. */
    }
  };

  const exitQrFullscreen = () => {
    setQrFullscreen(false);
    try {
      if (document.fullscreenElement) document.exitFullscreen?.().catch(() => {});
    } catch {
      /* ignore */
    }
  };

  // Allow Escape to leave the projection.
  useEffect(() => {
    if (!qrFullscreen) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') exitQrFullscreen();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [qrFullscreen]);

  // Subject CRUD
  const handleAddSubject = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubjectError(null);
    try {
      const res = await api.post('/api/subjects', {
        subject_code: newSubjCode.trim(),
        subject_name: newSubjName.trim(),
        semester: parseInt(newSubjSem) || 5,
        section: newSubjSection.trim().toUpperCase() || 'A',
      });

      if (res.success) {
        setNewSubjCode('');
        setNewSubjName('');
        setSubjectModalOpen(false);
        await loadDashboard();
      } else {
        setSubjectError(res.message || 'Could not add subject');
      }
    } catch (err: any) {
      setSubjectError(err.message || 'Error creating subject');
    }
  };

  const handleDeleteSubject = async (id: number) => {
    if (!confirm('Are you sure you want to delete this subject?')) return;
    try {
      const res = await api.del(`/api/subjects/${id}`);
      if (res.success) {
        await loadDashboard();
      } else {
        alert(res.message || 'Error deleting subject');
      }
    } catch (err: any) {
      alert(err.message || 'Failed to delete');
    }
  };

  // Save Wi-Fi config
  const handleSaveWifi = async (e: React.FormEvent) => {
    e.preventDefault();
    setSavingWifi(true);
    try {
      const res = await api.post('/api/wifi-config', {
        wifi_ssid: wifiInfo.wifi_ssid,
        wifi_password: wifiInfo.wifi_password,
        allowed_ip_or_subnet: wifiInfo.configured_network,
      });
      if (res.success) {
        setWifiInfo(res.config);
        setWifiModalOpen(false);
        alert('Wi-Fi configuration updated successfully.');
      } else {
        alert(res.message || 'Failed to save Wi-Fi settings');
      }
    } catch (err: any) {
      alert(err.message || 'Error updating Wi-Fi settings');
    } finally {
      setSavingWifi(false);
    }
  };

  // Strict section-scoped standby list and live attendees
  const normalizedSelectedSection = selectedSection.trim().toUpperCase();
  const standbyStudents = studentsMasterList.filter((s) => {
    const sec = String(s.section || '').trim().toUpperCase();
    if (normalizedSelectedSection && sec !== normalizedSelectedSection) return false;
    if (searchQuery.trim()) {
      const q = searchQuery.toLowerCase();
      return (
        String(s.name || '').toLowerCase().includes(q) ||
        String(s.roll_number || '').toLowerCase().includes(q) ||
        String(s.scholar_number || '').toLowerCase().includes(q)
      );
    }
    return true;
  });

  const enrolledInSelectedSection = studentsMasterList.filter(
    (s) => !normalizedSelectedSection || String(s.section || '').trim().toUpperCase() === normalizedSelectedSection
  ).length;

  const presentCount = sessionAttendees.filter((s) => s.is_present).length;
  const absentCount = sessionAttendees.filter((s) => !s.is_present).length;
  const totalCount = activeSession ? sessionAttendees.length : enrolledInSelectedSection;
  const turnoutPct = totalCount > 0 ? Math.round((presentCount / totalCount) * 100) : 0;

  const filteredAttendees = sessionAttendees.filter((s) => {
    if (activeFilter === 'present' && !s.is_present) return false;
    if (activeFilter === 'absent' && s.is_present) return false;
    if (searchQuery.trim()) {
      const q = searchQuery.toLowerCase();
      const matchName = s.name.toLowerCase().includes(q);
      const matchRoll = (s.roll_number || '').toLowerCase().includes(q);
      const matchScholar = (s.scholar_number || '').toLowerCase().includes(q);
      return matchName || matchRoll || matchScholar;
    }
    return true;
  });

  const sectionSubjects = subjects.filter(
    (sub) => !selectedSection || !sub.section || sub.section.trim().toUpperCase() === normalizedSelectedSection
  );

  return (
    <main className="min-h-content bg-canvas">
      {/* Top Banner */}
      <section className="border-b border-line bg-surface">
        <div className="mx-auto flex max-w-layout flex-col gap-6 px-5 py-8 md:flex-row md:items-end md:justify-between lg:px-8">
          <div>
            <Eyebrow>Faculty Workspace</Eyebrow>
            <Title size="page">Good day, {user?.name || 'Professor'}</Title>
            <div className="mt-2 flex flex-wrap items-center gap-2 text-sm text-muted">
              <span>{user?.department || 'Department of Computer Science & Engineering'} &bull; MANIT Bhopal</span>
              {(professorIdCode || user?.professor_id_code) && (
                <span className="inline-flex items-center gap-1 rounded-md bg-brand-pale px-2.5 py-0.5 font-mono text-xs font-semibold text-brand">
                  ID: {professorIdCode || user?.professor_id_code}
                </span>
              )}
            </div>
          </div>
          <div className="flex flex-wrap gap-3">
            <Link to="/password">
              <Button variant="secondary">
                <Icon name="lock" className="size-4" /> Change Password
              </Button>
            </Link>
            <Button variant="secondary" onClick={() => { setNewSubjSection(selectedSection || 'A'); setSubjectModalOpen(true); }}>
              <Icon name="book" className="size-4" /> Manage Subjects
            </Button>
            <Button variant="secondary" onClick={() => setWifiModalOpen(true)}>
              <Icon name="wifi" className="size-4" /> Wi-Fi Settings
            </Button>
            <Link to="/history">
              <Button variant="secondary">
                <Icon name="history" className="size-4" /> Past Sessions
              </Button>
            </Link>
            <Link to="/professor/page-violations">
              <Button variant="secondary" className="relative gap-2">
                <Icon name="alert" className="size-4" /> Page-Change Alerts
                {sessionViolationsCount > 0 && (
                  <span className="absolute -right-2 -top-2 grid size-5 place-items-center rounded-full bg-rose-500 text-[10px] font-bold text-white shadow-sm animate-pulse">
                    {sessionViolationsCount}
                  </span>
                )}
              </Button>
            </Link>
          </div>
        </div>
      </section>

      <div className="mx-auto max-w-layout px-5 py-8 lg:px-8">
        <div className="grid gap-6 lg:grid-cols-faculty">
          {/* Class Session Setup */}
          <div className="rounded-2xl border border-line bg-surface p-6 shadow-card">
            <div className="flex items-center gap-3">
              <div className="grid size-10 place-items-center rounded-xl bg-brand-pale text-brand">
                <Icon name="settings" className="size-5" />
              </div>
              <div>
                <Title size="card">Class Session Setup</Title>
                <div className="text-xs text-muted">Configure and project attendance QR code</div>
              </div>
            </div>

            <div className="mt-6 space-y-4">
              <div>
                <label className="mb-2 block text-sm font-semibold text-ink">Select Course / Subject</label>
                {subjects.length > 0 ? (
                  <>
                    <select
                      value={selectedSubjectId}
                      onChange={(e) => setSelectedSubjectId(e.target.value)}
                      className="w-full rounded-xl border border-line bg-surface px-4 py-3 text-sm text-ink outline-none transition focus:border-brand-soft focus:ring-4 focus:ring-brand-pale"
                    >
                      {sectionSubjects.length === 0 && (
                        <option value="">No courses for Section {selectedSection}</option>
                      )}
                      {sectionSubjects.map((sub) => (
                        <option key={sub.subject_id} value={sub.subject_id}>
                          {sub.subject_code} - {sub.subject_name} (Sem {sub.semester || 5}{sub.section ? ` · Sec ${sub.section}` : ''})
                        </option>
                      ))}
                    </select>
                    {sectionSubjects.length === 0 && (
                      <p className="mt-2 text-xs text-muted">No courses registered for Section {selectedSection}. Click &quot;Manage Subjects&quot; to add one.</p>
                    )}
                  </>
                ) : (
                  <div className="rounded-xl border border-line bg-soft p-4 text-sm text-muted">
                    No subjects registered yet. Click &quot;Manage Subjects&quot; to add your courses.
                  </div>
                )}
              </div>

              <div>
                <label className="mb-2 block text-sm font-semibold text-ink">Target Section</label>
                <div className="grid grid-cols-5 gap-2">
                  {['A', 'B', 'C', 'D', 'E', 'F', 'G', 'H', 'I', 'J'].map((sec) => (
                    <button
                      key={sec}
                      type="button"
                      onClick={() => setSelectedSection(sec)}
                      className={`rounded-xl border py-2.5 text-center text-xs font-bold transition ${
                        selectedSection === sec
                          ? 'border-brand bg-brand text-white shadow-sm'
                          : 'border-line bg-surface text-ink hover:bg-soft'
                      }`}
                    >
                      Sec {sec}
                    </button>
                  ))}
                </div>
              </div>

              <div className="flex items-center gap-3 rounded-xl bg-soft p-4 text-sm text-muted">
                <Icon name="clock" className="size-5 shrink-0 text-brand" />
                <span>
                  The QR code remains active for <strong className="text-ink">60 seconds</strong> anti-proxy window.
                </span>
              </div>

              <Button
                className="w-full py-3.5"
                onClick={handleGenerateSession}
                disabled={sectionSubjects.length === 0 || !selectedSubjectId}
              >
                <Icon name="qr" className="size-4" />{' '}
                {activeSession ? 'Generate New Session Code' : 'Generate Dynamic Attendance QR Code'}
              </Button>
            </div>

            {/* Active Session Info Box */}
            {activeSession && (
              <div className="mt-6 rounded-xl border border-brand-soft bg-brand-pale/50 p-4 text-sm">
                <div className="flex items-center justify-between">
                  <span className="font-semibold text-brand">Active Session Code</span>
                  <span className="font-mono text-base font-bold text-brand">{activeSession.session_code}</span>
                </div>
                <div className="mt-2 flex items-center gap-2 text-xs text-muted">
                  <span>Course: <strong>{activeSession.subject_code} - {activeSession.subject_name}</strong></span>
                  {activeSession.section && (
                    <span className="rounded bg-brand px-1.5 py-0.5 text-[11px] font-bold text-white">
                      Section {activeSession.section}
                    </span>
                  )}
                </div>
                <div className="mt-1 text-xs text-muted">
                  Created at: {activeSession.created_at}
                </div>
              </div>
            )}
          </div>

          {/* Projected QR Code Card */}
          <div
            className={`rounded-2xl border p-6 shadow-card transition ${
              activeSession ? 'border-brand-soft bg-brand-deep text-white' : 'border-line bg-surface'
            }`}
          >
            <div className="flex items-start justify-between">
              <div>
                <div
                  className={`text-xs font-bold uppercase tracking-wider ${
                    activeSession ? 'text-white-dim' : 'text-muted'
                  }`}
                >
                  Projected QR Code
                </div>
                <div className={`mt-1 font-semibold ${activeSession ? 'text-white' : 'text-ink'}`}>
                  {activeSession ? (
                    <span className="flex items-center gap-2">
                      <span>{activeSession.subject_code} · {activeSession.subject_name}</span>
                      {activeSession.section && (
                        <span className="rounded bg-white/20 px-2 py-0.5 text-xs font-bold text-white">
                          Section {activeSession.section}
                        </span>
                      )}
                    </span>
                  ) : (
                    'No active session'
                  )}
                </div>
              </div>
              <div className="flex items-center gap-2">
                {activeSession && (
                  <button
                    type="button"
                    onClick={enterQrFullscreen}
                    title="Project the QR & session code fullscreen for students at the back"
                    className="inline-flex items-center gap-1.5 rounded-lg bg-white/15 px-3 py-1.5 text-xs font-semibold text-white transition hover:bg-white/25"
                  >
                    <Icon name="expand" className="size-4" /> Fullscreen
                  </button>
                )}
                <span
                  className={`rounded-full px-3 py-1 text-xs font-bold ${
                    activeSession
                      ? isExpired
                        ? 'bg-danger text-white'
                        : 'bg-success text-white'
                      : 'bg-soft text-muted'
                  }`}
                >
                  {activeSession ? (isExpired ? 'Expired' : 'Active (1m)') : 'Standby'}
                </span>
              </div>
            </div>

            {activeSession ? (
              <div className="mt-6">
                <div className="grid items-center gap-6 sm:grid-cols-preview">
                  <div className="relative aspect-square overflow-hidden rounded-2xl bg-white p-3 shadow-lg">
                    {activeSession.qr_image ? (
                      <img
                        src={activeSession.qr_image}
                        alt="Dynamic Attendance QR"
                        className={`size-full object-contain ${isExpired ? 'opacity-20 blur-xs' : ''}`}
                      />
                    ) : (
                      <div className="qr-pattern size-full rounded-lg" />
                    )}
                    {isExpired && (
                      <div className="absolute inset-0 flex flex-col items-center justify-center bg-black/60 p-4 text-center text-white">
                        <span className="text-3xl">⏱️</span>
                        <div className="mt-2 font-display text-lg font-bold text-red-400">EXPIRED</div>
                        <div className="text-xs text-white-muted">1-minute scanning window closed.</div>
                      </div>
                    )}
                  </div>

                  <div>
                    <div className="text-xs text-white-muted">Session Code</div>
                    <div className="mt-1 font-mono text-2xl font-bold tracking-widest text-gold">
                      {activeSession.session_code}
                    </div>

                    <div className="mt-6 text-xs text-white-muted">Expires In</div>
                    <div
                      className={`mt-1 font-display text-4xl font-bold ${
                        remainingSeconds <= 15 ? 'text-red-400 animate-pulse' : 'text-gold'
                      }`}
                    >
                      {String(Math.floor(remainingSeconds / 60)).padStart(2, '0')}:
                      {String(remainingSeconds % 60).padStart(2, '0')}
                    </div>

                    <div className="mt-3 h-2 overflow-hidden rounded-full bg-white-faint">
                      <div
                        className="h-full rounded-full bg-gold transition-all duration-1000 ease-linear"
                        style={{ width: `${Math.max(0, (remainingSeconds / 60) * 100)}%` }}
                      />
                    </div>
                  </div>
                </div>
              </div>
            ) : (
              <div className="mt-7 flex flex-col items-center rounded-2xl border border-dashed border-line bg-soft px-6 py-12 text-center">
                <div className="grid size-12 place-items-center rounded-xl bg-surface text-muted">
                  <Icon name="qr" />
                </div>
                <div className="mt-4 text-sm font-semibold text-ink">Ready for your lecture</div>
                <div className="mt-1 max-w-xs text-xs leading-5 text-muted">
                  Select your course and click generate to project the encrypted dynamic attendance QR code.
                </div>
              </div>
            )}
          </div>
        </div>

        {/* Live Attendance Metric Cards */}
        <div className="mt-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <MetricCard
            label="Enrolled"
            value={activeSession ? totalCount : enrolledInSelectedSection}
            detail={`Section ${activeSession?.section || selectedSection} students`}
            icon="users"
          />
          <MetricCard
            label="Present"
            value={activeSession ? presentCount : 0}
            detail={activeSession ? 'Checked in live' : 'Session not started'}
            icon="check"
            tone="success"
          />
          <MetricCard
            label="Absent"
            value={activeSession ? absentCount : 0}
            detail={activeSession ? 'Awaiting check-in' : 'Session not started'}
            icon="clock"
            tone="danger"
          />
          <MetricCard
            label="Turnout"
            value={activeSession ? `${turnoutPct}%` : '—'}
            detail="Class attendance rate"
            icon="trend"
            tone="gold"
          />
        </div>

        {/* Real-time Attendees Table */}
        <div className="mt-6 overflow-hidden rounded-2xl border border-line bg-surface shadow-card">
          <div className="flex flex-col gap-4 border-b border-line p-5 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <Title size="card">
                Live Classroom Roster {activeSession?.section ? `— Section ${activeSession.section}` : selectedSection ? `— Section ${selectedSection}` : ''}
              </Title>
              <div className="mt-1 flex flex-wrap items-center gap-2 text-xs text-muted">
                <span>Updates dynamically with audible chime upon verified student scan</span>
                {activeSession && (
                  <span className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[10px] font-bold ${
                    pollError ? 'bg-danger-soft text-danger' : 'bg-success-soft text-success'
                  }`}>
                    {pollError ? `⚠ ${pollError}` : `● Live${lastUpdated ? ` · ${lastUpdated}` : ''}`}
                  </span>
                )}
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              {activeSession && (
                <a
                  href={`/api/export-attendance/${activeSession.session_id}`}
                  download
                  className="inline-flex items-center gap-1.5 rounded-xl border border-line bg-surface px-3 py-2 text-xs font-semibold text-ink hover:bg-soft"
                >
                  <Icon name="download" className="size-4" /> Export CSV
                </a>
              )}
              <div className="relative">
                <input
                  type="text"
                  placeholder="Search student..."
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  className="rounded-xl border border-line bg-surface px-3 py-1.5 pl-8 text-xs text-ink outline-none focus:border-brand-soft"
                />
                <span className="absolute left-2.5 top-2 text-muted">
                  <Icon name="search" className="size-3.5" />
                </span>
              </div>
            </div>
          </div>

          {/* Filter Bar */}
          <div className="flex gap-2 border-b border-line bg-soft px-5 py-2.5">
            <button
              onClick={() => setActiveFilter('all')}
              className={`rounded-lg px-3 py-1 text-xs font-semibold transition ${
                activeFilter === 'all' ? 'bg-brand text-white shadow-sm' : 'text-muted hover:text-ink'
              }`}
            >
              All ({totalCount})
            </button>
            <button
              onClick={() => setActiveFilter('present')}
              className={`rounded-lg px-3 py-1 text-xs font-semibold transition ${
                activeFilter === 'present' ? 'bg-success text-white shadow-sm' : 'text-muted hover:text-ink'
              }`}
            >
              Present ({presentCount})
            </button>
            <button
              onClick={() => setActiveFilter('absent')}
              className={`rounded-lg px-3 py-1 text-xs font-semibold transition ${
                activeFilter === 'absent' ? 'bg-danger text-white shadow-sm' : 'text-muted hover:text-ink'
              }`}
            >
              Absent ({absentCount})
            </button>
          </div>

          {/* Manual attendance entry — for late arrivals or missed scans */}
          {activeSession && (
            <div className="border-b border-line bg-surface px-5 py-3">
              <form onSubmit={handleManualAttendanceSubmit} className="flex flex-wrap items-center gap-2">
                <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-ink">
                  <Icon name="check" className="size-4 text-brand" /> Late arrival / missed scan?
                </span>
                <input
                  type="text"
                  placeholder="Roll no. e.g. 26J001"
                  value={manualRollNumber}
                  onChange={(e) => setManualRollNumber(e.target.value.toUpperCase())}
                  disabled={markingManual}
                  aria-label="Roll number to mark present manually"
                  className="w-44 rounded-xl border border-line bg-surface px-3 py-2 font-mono text-xs text-ink outline-none transition focus:border-brand-soft focus:ring-4 focus:ring-brand-pale disabled:opacity-50"
                />
                <Button type="submit" disabled={markingManual || !manualRollNumber.trim()} className="py-2 text-xs">
                  {markingManual ? 'Marking…' : 'Mark Present'}
                </Button>
              </form>
              {manualFeedback && (
                <div
                  role="status"
                  className={`mt-2 rounded-lg px-3 py-2 text-xs font-medium ${
                    manualFeedback.type === 'success' ? 'bg-success-soft text-success' : 'bg-danger-soft text-danger'
                  }`}
                >
                  {manualFeedback.message}
                </div>
              )}
            </div>
          )}

          <div className="overflow-x-auto" role="region" aria-label="Live attendance roster" tabIndex={0}>
            <table className="w-full min-w-table text-left text-sm">
              <thead className="bg-soft text-xs font-bold uppercase tracking-wider text-muted">
                <tr>
                  <th className="px-5 py-3.5">Roll No.</th>
                  <th className="px-5 py-3.5">Scholar Number</th>
                  <th className="px-5 py-3.5">Student Name</th>
                  <th className="px-5 py-3.5">Status</th>
                  <th className="px-5 py-3.5">Verified Scan Time</th>
                  <th className="px-5 py-3.5">Integrity</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {activeSession ? (
                  filteredAttendees.length > 0 ? (
                    filteredAttendees.map((s) => (
                      <tr
                        key={s.user_id}
                        className={`transition ${s.has_violation ? 'bg-rose-500/5 hover:bg-rose-500/10' : s.is_present ? 'bg-success-soft/30 hover:bg-success-soft/50' : 'hover:bg-soft'}`}
                      >
                        <td className="px-5 py-4 font-mono font-semibold text-brand">
                          {s.roll_number || 'N/A'}
                        </td>
                        <td className="px-5 py-4 font-mono text-xs text-muted">
                          {s.scholar_number || 'N/A'}
                        </td>
                        <td className="px-5 py-4 font-medium text-ink">
                          <span>{s.name}</span>
                          {s.has_violation && (
                            <span className="ml-2 inline-flex items-center gap-1 rounded-full bg-rose-500/10 border border-rose-500/25 px-2 py-0.5 text-[10px] font-bold text-rose-600 dark:text-rose-400">
                              <Icon name="alert" className="size-3" /> {s.violation_count}× tab switched
                            </span>
                          )}
                        </td>
                        <td className="px-5 py-4">
                          <span
                            className={`rounded-full px-2.5 py-1 text-xs font-bold ${
                              s.is_present ? 'bg-success-soft text-success' : 'bg-danger-soft text-danger'
                            }`}
                          >
                            {s.is_present ? '🟢 PRESENT' : '🔴 ABSENT'}
                          </span>
                          {!s.is_present && (
                            <button
                              type="button"
                              onClick={() => markAttendanceManually(s.roll_number || '')}
                              disabled={markingManual}
                              title={`Manually mark ${s.name} present for this session`}
                              className="mt-1.5 block rounded-lg border border-line bg-surface px-2 py-1 text-[11px] font-semibold text-brand transition hover:bg-brand-pale disabled:opacity-50"
                            >
                              Mark Present
                            </button>
                          )}
                        </td>
                        <td className="px-5 py-4 text-xs text-muted">
                          {s.scanned_at_formatted || '—'}
                        </td>
                        <td className="px-5 py-4">
                          {s.has_violation ? (
                            <span className="inline-flex items-center gap-1 rounded-full bg-rose-500/15 border border-rose-500/30 px-2.5 py-1 text-[11px] font-bold text-rose-600 dark:text-rose-400">
                              ⚠️ Flagged ({s.violation_count})
                            </span>
                          ) : (
                            <span className="text-xs text-muted">✓ Clean</span>
                          )}
                        </td>
                      </tr>
                    ))
                  ) : (
                    <tr>
                      <td colSpan={6} className="py-10 text-center text-sm text-muted">
                        No students match the selected filter.
                      </td>
                    </tr>
                  )
                ) : standbyStudents.length > 0 ? (
                  standbyStudents.map((s, idx) => (
                    <tr key={s.user_id || idx} className="hover:bg-soft">
                      <td className="px-5 py-4 font-mono font-semibold text-brand">
                        {s.roll_number || 'N/A'}
                      </td>
                      <td className="px-5 py-4 font-mono text-xs text-muted">
                        {s.scholar_number || 'N/A'}
                      </td>
                      <td className="px-5 py-4 font-medium text-ink">{s.name}</td>
                      <td className="px-5 py-4">
                        <span className="rounded-full bg-soft px-2.5 py-1 text-xs font-medium text-muted">
                          Standby
                        </span>
                      </td>
                      <td className="px-5 py-4 text-xs text-muted">—</td>
                      <td className="px-5 py-4 text-xs text-muted">—</td>
                    </tr>
                  ))
                ) : (
                  <tr>
                    <td colSpan={6} className="py-10 text-center text-sm text-muted">
                      No students found for Section {selectedSection}.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
      </div>

      {/* Wi-Fi Configuration Modal */}
      {wifiModalOpen && (
        <div className="fixed inset-0 z-50 grid place-items-center overflow-y-auto bg-overlay p-4 sm:p-5">
          <div className="my-auto w-full max-w-modal rounded-3xl border border-line bg-surface p-6 shadow-preview sm:p-8">
            <div className="flex items-start justify-between">
              <div>
                <Eyebrow>Classroom Security</Eyebrow>
                <Title size="page">Wi-Fi Settings</Title>
              </div>
              <Button variant="icon" className="size-10 p-0" onClick={() => setWifiModalOpen(false)}>
                <Icon name="x" />
              </Button>
            </div>
            <div className="mt-2 text-sm text-muted">
              Access is matched against the visitor's IP address, not the Wi-Fi name (SSID). Enter an exact IP, CIDR subnet, or inclusive start-end IP range.
            </div>

            <form onSubmit={handleSaveWifi} className="mt-6 space-y-4">
              <Field
                label="Wi-Fi SSID (Network Name)"
                value={wifiInfo.wifi_ssid}
                onChange={(e) => setWifiInfo({ ...wifiInfo, wifi_ssid: e.target.value })}
                required
              />
              <Field
                label="Wi-Fi Password"
                type="password"
                value={wifiInfo.wifi_password}
                onChange={(e) => setWifiInfo({ ...wifiInfo, wifi_password: e.target.value })}
              />
              <Field
                label="Allowed IP, Subnet, or Range"
                placeholder="e.g. 192.168.1.25, 192.168.1.0/24, or 192.168.1.0-192.168.1.254"
                helper="A range includes both endpoints. Leave blank to use the server's active LAN subnet."
                value={wifiInfo.configured_network}
                onChange={(e) => setWifiInfo({ ...wifiInfo, configured_network: e.target.value })}
              />

              <div className="rounded-xl bg-brand-pale p-4 text-xs text-brand">
                <div>
                  Server IP on Campus LAN: <strong>http://{wifiInfo.server_ip}:5001</strong>
                </div>
                <div className="mt-1 text-brand-strong">Share this link with students on the Wi-Fi.</div>
              </div>

              <div className="flex justify-end gap-3 pt-3">
                <Button variant="secondary" onClick={() => setWifiModalOpen(false)}>
                  Cancel
                </Button>
                <Button type="submit" disabled={savingWifi}>
                  {savingWifi ? 'Saving...' : 'Save Wi-Fi Configuration'}
                </Button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Subject Management Modal */}
      {subjectModalOpen && (
        <div className="fixed inset-0 z-50 grid place-items-center overflow-y-auto bg-overlay p-4 sm:p-5">
          <div className="my-auto w-full max-w-modal rounded-3xl border border-line bg-surface p-6 shadow-preview sm:p-8">
            <div className="flex items-start justify-between">
              <div>
                <Eyebrow>Teacher-Defined Courses</Eyebrow>
                <Title size="page">Manage Subjects</Title>
              </div>
              <Button variant="icon" className="size-10 p-0" onClick={() => setSubjectModalOpen(false)}>
                <Icon name="x" />
              </Button>
            </div>

            {subjectError && (
              <div className="mt-4 rounded-xl border border-danger bg-danger-soft p-3 text-xs text-danger">
                {subjectError}
              </div>
            )}

            {/* List of current subjects */}
            <div className="mt-5">
              <div className="text-xs font-bold uppercase tracking-wider text-muted">Your Courses</div>
              <div className="mt-2 divide-y divide-line rounded-xl border border-line">
                {subjects.length > 0 ? (
                  subjects.map((sub) => (
                    <div key={sub.subject_id} className="flex items-center justify-between p-3 text-sm">
                      <div>
                        <span className="font-mono font-bold text-brand">{sub.subject_code}</span> &bull;{' '}
                        <span className="font-medium text-ink">{sub.subject_name}</span>
                        <span className="ml-2 text-xs text-muted">(Sem {sub.semester}{sub.section ? ` · Sec ${sub.section}` : ''})</span>
                      </div>
                      <button
                        type="button"
                        onClick={() => handleDeleteSubject(sub.subject_id)}
                        className="rounded-lg p-1.5 text-danger hover:bg-danger-soft"
                        title="Delete Course"
                      >
                        <Icon name="trash" className="size-4" />
                      </button>
                    </div>
                  ))
                ) : (
                  <div className="p-4 text-center text-xs text-muted">No courses added yet.</div>
                )}
              </div>
            </div>

            {/* Add new subject form */}
            <form onSubmit={handleAddSubject} className="mt-6 border-t border-line pt-5 space-y-4">
              <div className="text-xs font-bold uppercase tracking-wider text-muted">Add New Course</div>
              <div className="grid gap-3 sm:grid-cols-3">
                <Field
                  label="Course Code"
                  placeholder="e.g. CS-301"
                  value={newSubjCode}
                  onChange={(e) => setNewSubjCode(e.target.value)}
                  required
                />
                <Field
                  label="Semester"
                  placeholder="e.g. 5"
                  type="number"
                  value={newSubjSem}
                  onChange={(e) => setNewSubjSem(e.target.value)}
                  required
                />
                <div>
                  <label className="mb-2 block text-sm font-semibold text-ink">Section</label>
                  <select
                    value={newSubjSection}
                    onChange={(e) => setNewSubjSection(e.target.value)}
                    className="w-full rounded-xl border border-line bg-surface px-4 py-3 text-sm text-ink outline-none transition focus:border-brand-soft focus:ring-4 focus:ring-brand-pale"
                  >
                    <option value="A">Section A</option>
                    <option value="B">Section B</option>
                    <option value="C">Section C</option>
                    <option value="D">Section D</option>
                    <option value="E">Section E</option>
                    <option value="F">Section F</option>
                    <option value="G">Section G</option>
                    <option value="H">Section H</option>
                    <option value="I">Section I</option>
                    <option value="J">Section J</option>
                  </select>
                </div>
              </div>
              <Field
                label="Course Name"
                placeholder="e.g. Operating Systems"
                value={newSubjName}
                onChange={(e) => setNewSubjName(e.target.value)}
                required
              />
              <div className="flex justify-end gap-3 pt-2">
                <Button variant="secondary" onClick={() => setSubjectModalOpen(false)}>
                  Close
                </Button>
                <Button type="submit">
                  <Icon name="plus" className="size-4" /> Add Course
                </Button>
              </div>
            </form>
          </div>
        </div>
      )}
      {/* Fullscreen QR & Session Code Projection */}
      {qrFullscreen && activeSession && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Fullscreen attendance QR projection"
          className="fixed inset-0 z-[100] flex flex-col bg-brand-deep text-white"
        >
          {/* Top bar: subject, countdown, exit */}
          <div className="flex items-center justify-between gap-4 border-b border-white/10 px-5 py-4 md:px-8">
            <div className="min-w-0">
              <div className="truncate text-sm font-semibold md:text-lg">
                {activeSession.subject_code} · {activeSession.subject_name}
              </div>
              {activeSession.section && (
                <div className="mt-0.5 text-xs text-white-muted md:text-sm">Section {activeSession.section}</div>
              )}
            </div>
            <div className="flex items-center gap-4 md:gap-6">
              <div className="text-right">
                <div className="text-[10px] uppercase tracking-wider text-white-muted">Expires in</div>
                <div
                  className={`font-mono text-2xl font-bold md:text-3xl ${
                    remainingSeconds <= 15 ? 'animate-pulse text-red-400' : 'text-gold'
                  }`}
                >
                  {String(Math.floor(remainingSeconds / 60)).padStart(2, '0')}:
                  {String(remainingSeconds % 60).padStart(2, '0')}
                </div>
              </div>
              <button
                type="button"
                onClick={exitQrFullscreen}
                className="inline-flex items-center gap-1.5 rounded-xl bg-white/15 px-4 py-2 text-sm font-semibold text-white transition hover:bg-white/25"
              >
                <Icon name="x" className="size-4" /> Exit
              </button>
            </div>
          </div>

          {/* Center: large QR + oversized session code */}
          <div className="flex flex-1 flex-col items-center justify-center gap-8 overflow-hidden px-6 pb-10 lg:flex-row lg:gap-16">
            <div className="relative aspect-square w-[min(72vmin,60vh)] shrink-0 overflow-hidden rounded-3xl bg-white p-4 shadow-2xl md:p-6">
              {activeSession.qr_image ? (
                <img
                  src={activeSession.qr_image}
                  alt="Attendance QR code (fullscreen)"
                  className={`size-full object-contain ${isExpired ? 'opacity-20 blur-xs' : ''}`}
                />
              ) : (
                <div className="qr-pattern size-full rounded-lg" />
              )}
              {isExpired && (
                <div className="absolute inset-0 flex flex-col items-center justify-center bg-black/70 p-6 text-center">
                  <span className="text-5xl">⏱️</span>
                  <div className="mt-3 font-display text-2xl font-bold text-red-400 md:text-3xl">EXPIRED</div>
                  <div className="mt-1 text-sm text-white-muted">Generate a new session to resume scanning.</div>
                </div>
              )}
            </div>

            <div className="flex flex-col items-center gap-4 text-center lg:items-start lg:text-left">
              <div>
                <div className="text-sm uppercase tracking-wider text-white-muted">Session Code</div>
                <div className="mt-2 font-mono text-5xl font-bold tracking-widest text-gold md:text-7xl xl:text-8xl">
                  {activeSession.session_code}
                </div>
              </div>
              <div className="max-w-md text-sm leading-6 text-white-muted md:text-base">
                Students at the back can <strong className="text-white">scan the QR code</strong> or{' '}
                <strong className="text-white">type this code</strong> in the student portal to mark attendance.
              </div>
              {!isExpired && (
                <div className="mt-1 h-2 w-56 overflow-hidden rounded-full bg-white/15 md:w-72">
                  <div
                    className="h-full rounded-full bg-gold transition-all duration-1000 ease-linear"
                    style={{ width: `${Math.max(0, (remainingSeconds / 60) * 100)}%` }}
                  />
                </div>
              )}
            </div>
          </div>
        </div>
      )}
    </main>
  );
}
export default FacultyPage;
