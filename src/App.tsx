import React, { useState, useEffect } from 'react';
import { BrowserRouter, Routes, Route, useLocation } from 'react-router-dom';
import { AuthProvider } from '@/context/AuthContext';
import { ClassSessionProvider } from '@/context/ClassSessionContext';
import { Header } from '@/components/Header';
import { Footer } from '@/components/Footer';

import { HomePage } from '@/pages/HomePage';
import { AuthPage } from '@/pages/AuthPage';
import { FacultyPage } from '@/pages/FacultyPage';
import { StudentPage } from '@/pages/StudentPage';
import { PasswordPage } from '@/pages/PasswordPage';
import { HistoryPage } from '@/pages/HistoryPage';
import { PageViolationsPage } from '@/pages/PageViolationsPage';
import { WifiBlockedPage } from '@/pages/WifiBlockedPage';
import { BrowserRestrictedPage } from '@/pages/BrowserRestrictedPage';
import { TermsPage } from '@/pages/TermsPage';

function AppLayout({ dark, setDark }: { dark: boolean; setDark: (val: boolean) => void }) {
  const location = useLocation();
  const isWifiBlockedPage = location.pathname === '/wifi-blocked';

  return (
    <div className="min-h-screen bg-canvas text-ink flex flex-col justify-between">
      {!isWifiBlockedPage && <Header dark={dark} setDark={setDark} />}
      <div className="flex-1">
        <Routes>
          <Route path="/" element={<HomePage />} />
          <Route path="/student" element={<StudentPage />} />
          <Route path="/student/login" element={<AuthPage />} />
          <Route path="/student/register" element={<AuthPage />} />
          <Route path="/professor" element={<FacultyPage />} />
          <Route path="/teacher" element={<FacultyPage />} />
          <Route path="/professor/page-violations" element={<PageViolationsPage />} />
          <Route path="/professor/login" element={<AuthPage />} />
          <Route path="/professor/register" element={<AuthPage />} />
          <Route path="/login" element={<AuthPage />} />
          <Route path="/register" element={<AuthPage />} />
          <Route path="/password" element={<PasswordPage />} />
          <Route path="/change-password" element={<PasswordPage />} />
          <Route path="/history" element={<HistoryPage />} />
          <Route path="/wifi-blocked" element={<WifiBlockedPage />} />
          <Route path="/browser-restricted" element={<BrowserRestrictedPage />} />
          <Route path="/terms" element={<TermsPage />} />
          <Route path="*" element={<HomePage />} />
        </Routes>
      </div>
      {!isWifiBlockedPage && <Footer />}
    </div>
  );
}

export default function App() {
  const [dark, setDark] = useState<boolean>(() => {
    const saved = localStorage.getItem('manit_theme');
    if (saved) return saved === 'dark';
    return window.matchMedia('(prefers-color-scheme: dark)').matches;
  });

  useEffect(() => {
    const root = document.documentElement;
    if (dark) {
      root.classList.add('dark');
      localStorage.setItem('manit_theme', 'dark');
    } else {
      root.classList.remove('dark');
      localStorage.setItem('manit_theme', 'light');
    }
  }, [dark]);

  return (
    <AuthProvider>
      <BrowserRouter>
        <ClassSessionProvider>
          <AppLayout dark={dark} setDark={setDark} />
        </ClassSessionProvider>
      </BrowserRouter>
    </AuthProvider>
  );
}
