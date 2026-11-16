import React, { FormEvent, useState } from 'react';
import { useNavigate, useLocation, Link } from 'react-router-dom';
import { Title, Eyebrow } from '@/components/ui/Typography';
import { Button } from '@/components/ui/Button';
import { Field, SelectField } from '@/components/ui/Fields';
import { Brand } from '@/components/ui/Brand';
import { Icon } from '@/components/ui/Icon';
import { useAuth } from '@/context/AuthContext';

export function AuthPage() {
  const navigate = useNavigate();
  const location = useLocation();
  const { loginStudent, registerStudent, loginProfessor, registerProfessor, verifyStudentOtp } = useAuth();

  // Determine initial role and mode based on current URL path
  const isRegisterInitial = location.pathname.includes('register');
  const isProfessorInitial = location.pathname.includes('professor');

  const [role, setRole] = useState<'student' | 'faculty'>(isProfessorInitial ? 'faculty' : 'student');
  const [mode, setMode] = useState<'login' | 'register'>(isRegisterInitial ? 'register' : 'login');

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  // Form states
  const [name, setName] = useState('');
  const [identifier, setIdentifier] = useState(''); // scholar number or email
  const [rollNumber, setRollNumber] = useState('');
  const [scholarNumber, setScholarNumber] = useState('');
  const [email, setEmail] = useState('');
  const [department, setDepartment] = useState('Computer Science & Engineering');
  const [section, setSection] = useState('A');
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [otpMode, setOtpMode] = useState(false);
  const [otp, setOtp] = useState('');
  const [otpIdentifier, setOtpIdentifier] = useState('');

  const departments = [
    'Computer Science & Engineering',
    'Electronics & Communication Engineering',
    'Electrical Engineering',
    'Mechanical Engineering',
    'Civil Engineering',
    'Chemical Engineering',
    'Materials & Metallurgical Engineering',
    'Mathematics & Data Science',
  ];

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setSuccessMsg(null);
    setLoading(true);

    try {
      if (role === 'student') {
        if (mode === 'login') {
          if (otpMode) {
            const res = await verifyStudentOtp(otpIdentifier || identifier, otp);
            if (res.success) {
              setOtpMode(false);
              setOtp('');
              navigate('/student');
            } else {
              setError(res.message || 'Verification failed.');
            }
          } else {
            const res = await loginStudent(identifier, password);
            if (res.success) {
              navigate('/student');
            } else if (res.requires_otp) {
              setOtpMode(true);
              setOtpIdentifier(identifier);
              setSuccessMsg(res.message || 'OTP sent. Enter the code.');
            } else if (res.code === 'BROWSER_ALREADY_ACTIVE') {
              navigate('/browser-restricted', { state: { message: res.message } });
            } else {
              setError(res.message || 'Login failed. Please check your credentials.');
            }
          }
        } else {
          // Register student
          const res = await registerStudent({
            name,
            roll_number: rollNumber,
            scholar_number: scholarNumber,
            email,
            department,
            section,
            password,
            confirm_password: confirmPassword,
          });
          if (res.success) {
            setSuccessMsg('Registration successful! Please sign in with your credentials.');
            setMode('login');
            setIdentifier(rollNumber || scholarNumber);
            setPassword('');
          } else {
            setError(res.message || 'Registration failed.');
          }
        }
      } else {
        // Faculty
        if (mode === 'login') {
          const res = await loginProfessor(email, password);
          if (res.success) {
            navigate('/professor');
          } else if (res.code === 'BROWSER_ALREADY_ACTIVE') {
            navigate('/browser-restricted', { state: { message: res.message } });
          } else {
            setError(res.message || 'Faculty login failed. Check email and password.');
          }
        } else {
          // Register professor
          const res = await registerProfessor({
            name,
            email,
            department,
            password,
            confirm_password: confirmPassword,
          });
          if (res.success) {
            setSuccessMsg('Professor registration successful! Please log in.');
            setMode('login');
            setPassword('');
          } else {
            setError(res.message || 'Registration failed.');
          }
        }
      }
    } catch (err: any) {
      setError(err.message || 'Network error. Please try again.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <main className="grid min-h-auth lg:grid-cols-auth">
      <section className="relative hidden overflow-hidden bg-brand-deep p-12 text-white lg:flex lg:flex-col lg:justify-between">
        <div className="auth-grid absolute inset-0 opacity-30" />
        <div className="relative">
          <Link to="/">
            <Brand />
          </Link>
        </div>
        <div className="relative max-w-lg">
          <div className="mb-6 grid size-14 place-items-center rounded-2xl bg-white-faint text-gold">
            <Icon name="shield" className="size-7" />
          </div>
          <div className="font-display text-4xl font-bold leading-tight">A simpler way to stay present.</div>
          <div className="mt-5 text-base leading-7 text-white-muted">
            Secure classroom attendance, Wi-Fi verified presence records, and meaningful insights—all in one place.
          </div>
          <div className="mt-10 flex items-center gap-4 border-t border-white-faint pt-6">
            <div className="flex -space-x-2">
              {['CS', 'EC', 'EE'].map((initials) => (
                <span
                  key={initials}
                  className="grid size-9 place-items-center rounded-full border-2 border-brand-deep bg-gold-soft text-xs font-bold text-brand-deep"
                >
                  {initials}
                </span>
              ))}
            </div>
            <div className="text-sm text-white-muted">
              <strong className="text-white">MANIT Bhopal</strong> Smart Attendance
            </div>
          </div>
        </div>
        <div className="relative text-xs text-white-dim">Maulana Azad National Institute of Technology, Bhopal</div>
      </section>

      <section className="flex items-center justify-center bg-canvas px-5 py-12">
        <div className="w-full max-w-auth">
          <Eyebrow>{mode === 'login' ? 'Welcome back' : 'Join the portal'}</Eyebrow>
          <Title size="page">
            {mode === 'login'
              ? `Sign in as ${role === 'faculty' ? 'professor' : 'student'}`
              : `Create your ${role === 'faculty' ? 'professor' : 'student'} account`}
          </Title>
          <div className="mt-3 text-sm leading-6 text-muted">
            {mode === 'login'
              ? 'Use your institutional credentials to continue.'
              : 'Register with your official MANIT information.'}
          </div>

          <div className="mt-8 grid grid-cols-2 rounded-xl bg-soft p-1">
            {(['student', 'faculty'] as const).map((item) => (
              <button
                key={item}
                type="button"
                className={`inline-flex items-center justify-center gap-2 rounded-lg py-2 text-sm font-semibold transition ${
                  role === item ? 'bg-surface text-ink shadow-sm' : 'text-muted hover:text-ink'
                }`}
                onClick={() => {
                  setRole(item);
                  setError(null);
                  setSuccessMsg(null);
                }}
              >
                <Icon name={item === 'student' ? 'user' : 'book'} className="size-4" />
                {item === 'student' ? 'Student' : 'Professor'}
              </button>
            ))}
          </div>

          {error && (
            <div className="mt-6 rounded-xl border border-danger bg-danger-soft p-4 text-sm font-medium text-danger">
              {error}
            </div>
          )}

          {successMsg && (
            <div className="mt-6 rounded-xl border border-success bg-success-soft p-4 text-sm font-medium text-success">
              {successMsg}
            </div>
          )}

          <form className="mt-7 space-y-5" onSubmit={handleSubmit}>
            {mode === 'register' && (
              <Field
                label={role === 'student' ? 'Full name' : 'Full name with title'}
                placeholder={role === 'student' ? 'Your full name' : 'e.g. Dr. Bholanath Roy'}
                value={name}
                onChange={(e) => setName(e.target.value)}
                required
              />
            )}

            {mode === 'register' && role === 'student' && (
              <>
                <Field
                  label="Roll Number"
                  placeholder="e.g. 26A001"
                  helper="Format: 26<section letter><roll> e.g. 26A001. Section must match below."
                  value={rollNumber}
                  onChange={(e) => {
                    const v = e.target.value.toUpperCase();
                    setRollNumber(v);
                  }}
                  required
                />
                <Field
                  label="Scholar Number"
                  placeholder="e.g. 26416011101"
                  helper="Your 11-digit scholar number."
                  value={scholarNumber}
                  onChange={(e) => {
                    const v = e.target.value;
                    setScholarNumber(v);
                    if (v) setEmail(`${v.toLowerCase()}@stu.manit.ac.in`);
                  }}
                  required
                />
              </>
            )}

            {role === 'student' ? (
              mode === 'login' ? (
                <Field
                  label="Roll Number or Email"
                  placeholder="Roll number or email"
                  value={identifier}
                  onChange={(e) => setIdentifier(e.target.value)}
                  required
                />
              ) : (
                <Field
                  label="Student Email"
                  placeholder="Student email"
                  type="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  required
                />
              )
            ) : (
              <Field
                label="Faculty Email"
                placeholder="Faculty email"
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                required
              />
            )}

            {mode === 'register' && (
              <SelectField
                label="Department"
                options={departments}
                value={department}
                onChange={(e) => setDepartment(e.target.value)}
              />
            )}

            {mode === 'register' && role === 'student' && (
              <SelectField
                label="Class Section"
                options={['Section A', 'Section B', 'Section C', 'Section D', 'Section E', 'Section F', 'Section G', 'Section H', 'Section I', 'Section J']}
                value={`Section ${section}`}
                onChange={(e) => setSection(e.target.value.replace('Section ', '').trim())}
              />
            )}

            <Field
              label={mode === 'login' ? 'Password' : 'Choose password'}
              placeholder="Password"
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
            />

            {mode === 'login' && otpMode && (
              <Field
                label="Verification Code (OTP)"
                placeholder="6-digit code sent to your email"
                value={otp}
                onChange={(e) => setOtp(e.target.value)}
                required
              />
            )}

            {mode === 'register' && (
              <Field
                label="Confirm Password"
                placeholder="Confirm password"
                type="password"
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
                required
              />
            )}

            {mode === 'login' && (
              <div className="flex items-center justify-between text-sm">
                <label className="flex items-center gap-2 text-muted">
                  <input type="checkbox" className="size-4 rounded border-line accent-brand" /> Remember me
                </label>
                <Link to="/password" className="text-brand hover:text-brand-strong font-medium">
                  Forgot password?
                </Link>
              </div>
            )}

            <Button type="submit" disabled={loading} className="w-full py-3">
              {loading
                ? 'Processing...'
                : mode === 'login'
                ? 'Sign in'
                : `Register as ${role === 'faculty' ? 'professor' : 'student'}`}{' '}
              <Icon name="arrow" className="size-4" />
            </Button>
          </form>

          <div className="mt-7 border-t border-line pt-6 text-center text-sm text-muted">
            {mode === 'login' ? 'New to the portal? ' : 'Already registered? '}
            <button
              type="button"
              className="font-semibold text-brand hover:text-brand-strong"
              onClick={() => {
                setMode(mode === 'login' ? 'register' : 'login');
                setError(null);
                setSuccessMsg(null);
              }}
            >
              {mode === 'login' ? 'Create an account' : 'Sign in instead'}
            </button>
          </div>
        </div>
      </section>
    </main>
  );
}
export default AuthPage;
