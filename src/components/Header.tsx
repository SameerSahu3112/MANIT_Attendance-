import React, { useState } from 'react';
import { Link, useNavigate, useLocation } from 'react-router-dom';
import { Brand } from './ui/Brand';
import { Button } from './ui/Button';
import { Icon, IconName } from './ui/Icon';
import { useAuth } from '@/context/AuthContext';
import { useClassSession } from '@/context/ClassSessionContext';

interface HeaderProps {
  dark: boolean;
  setDark: (val: boolean) => void;
}

export function Header({ dark, setDark }: HeaderProps) {
  const [open, setOpen] = useState(false);
  const { user, logout } = useAuth();
  const { sessionActive } = useClassSession();
  const navigate = useNavigate();
  const location = useLocation();

  // Professors cannot sign out while a class QR session timer is running.
  const logoutLocked = Boolean(sessionActive && user?.role === 'professor');
  const logoutHint = logoutLocked
    ? 'You cannot log out while a class QR session is running. Wait for the timer to finish.'
    : undefined;

  const allLinks: { label: string; path: string; icon: IconName }[] = [
    { label: 'Home', path: '/', icon: 'home' },
    { label: 'Professor', path: user?.role === 'professor' ? '/professor' : '/professor/login', icon: 'book' },
    { label: 'Student', path: user?.role === 'student' ? '/student' : '/student/login', icon: 'user' },
    { label: 'History & reports', path: '/history', icon: 'history' },
  ];
  if (user?.role === 'professor') {
    allLinks.push({ label: 'Page Monitor', path: '/professor/page-violations', icon: 'alert' });
  }
  const links = allLinks.filter((link) => link.path !== '/history' || user?.role === 'professor');

  const handleLogout = async () => {
    if (logoutLocked) return;
    const res = await logout();
    if (res.success) {
      navigate('/');
    }
  };

  return (
    <header className="sticky top-0 z-50 border-b border-white-faint bg-brand-deep text-white shadow-nav">
      <div className="mx-auto flex max-w-layout items-center justify-between gap-3 px-5 py-3 lg:px-8">
        <Link to="/" className="min-w-0 justify-start p-0 text-left hover:opacity-90">
          <Brand />
        </Link>
        <nav className="hidden items-center gap-1 lg:flex">
          {links.map((link) => (
            <Link
              key={link.path}
              to={link.path}
              className={`inline-flex items-center gap-2 rounded-xl px-4 py-2 text-sm font-semibold transition ${
                location.pathname === link.path
                  ? 'bg-white-faint text-white'
                  : 'text-white-muted hover:bg-white-faint hover:text-white'
              }`}
            >
              <Icon name={link.icon} className="size-4" />
              {link.label}
            </Link>
          ))}
        </nav>
        <div className="hidden items-center gap-2 lg:flex">
          <Button
            variant="icon"
            className="size-10 p-0 text-white-muted hover:bg-white-faint hover:text-white"
            onClick={() => setDark(!dark)}
          >
            <Icon name={dark ? 'sun' : 'moon'} />
            <span className="sr-only">Toggle color theme</span>
          </Button>

          {user ? (
            <div className="flex items-center gap-3">
              <span className="text-xs text-white-muted">
                {user.role === 'professor' ? '👨‍🏫 ' : '🎓 '}
                <strong>{user.name}</strong>
              </span>
              <Link to="/password" title="Security settings — change password">
                <Button
                  variant="icon"
                  className="size-10 p-0 text-white-muted hover:bg-white-faint hover:text-white"
                >
                  <Icon name="lock" />
                  <span className="sr-only">Change password</span>
                </Button>
              </Link>
              <Button
                variant="secondary"
                className="border-white-faint bg-white-faint text-white hover:bg-white-soft py-1.5 px-3 text-xs"
                onClick={handleLogout}
                disabled={logoutLocked}
                title={logoutHint}
              >
                {logoutLocked ? (
                  <>
                    <Icon name="lock" className="size-3.5" /> In session
                  </>
                ) : (
                  'Sign out'
                )}
              </Button>
            </div>
          ) : (
            <div className="flex items-center gap-2">
              <Link to="/student/login">
                <Button
                  variant="secondary"
                  className="border-white-faint bg-white-faint text-white hover:bg-white-soft"
                >
                  <Icon name="user" className="size-4" /> Student
                </Button>
              </Link>
              <Link to="/professor/login">
                <Button variant="ghost" className="text-white hover:bg-white-faint">
                  <Icon name="book" className="size-4" /> Faculty
                </Button>
              </Link>
            </div>
          )}
        </div>

        <Button
          variant="icon"
          className="size-11 shrink-0 p-0 text-white lg:hidden"
          onClick={() => setOpen(!open)}
        >
          <Icon name={open ? 'x' : 'menu'} />
          <span className="sr-only">{open ? 'Close menu' : 'Open menu'}</span>
        </Button>
      </div>

      {open && (
        <div className="border-t border-white-faint px-5 py-4 lg:hidden">
          <div className="flex flex-col gap-2">
            {links.map((link) => (
              <Link
                key={link.path}
                to={link.path}
                onClick={() => setOpen(false)}
                className="flex items-center gap-2 rounded-xl px-4 py-2.5 text-sm font-semibold text-white hover:bg-white-faint"
              >
                <Icon name={link.icon} /> {link.label}
              </Link>
            ))}
            <button
              onClick={() => {
                setDark(!dark);
                setOpen(false);
              }}
              className="flex items-center gap-2 rounded-xl px-4 py-2.5 text-left text-sm font-semibold text-white hover:bg-white-faint"
            >
              <Icon name={dark ? 'sun' : 'moon'} /> {dark ? 'Light mode' : 'Dark mode'}
            </button>
            {user ? (
              <>
                <Link
                  to="/password"
                  onClick={() => setOpen(false)}
                  className="flex items-center gap-2 rounded-xl px-4 py-2.5 text-sm font-semibold text-white hover:bg-white-faint"
                >
                  <Icon name="lock" /> Change Password
                </Link>
                <Button
                  variant="secondary"
                  className="mt-2 text-white border-white-faint"
                  onClick={() => {
                    handleLogout();
                    setOpen(false);
                  }}
                  disabled={logoutLocked}
                  title={logoutHint}
                >
                  {logoutLocked ? (
                    <>
                      <Icon name="lock" className="size-4" /> In session
                    </>
                  ) : (
                    `Sign out (${user.name})`
                  )}
                </Button>
              </>
            ) : (
              <div className="mt-2 flex flex-col gap-2">
                <Link to="/student/login" onClick={() => setOpen(false)}>
                  <Button className="w-full">
                    <Icon name="user" /> Student Sign in
                  </Button>
                </Link>
                <Link to="/professor/login" onClick={() => setOpen(false)}>
                  <Button variant="secondary" className="w-full text-white border-white-faint">
                    <Icon name="book" /> Faculty Sign in
                  </Button>
                </Link>
              </div>
            )}
          </div>
        </div>
      )}
    </header>
  );
}
export default Header;
