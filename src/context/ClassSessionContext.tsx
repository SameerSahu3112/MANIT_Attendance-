import React, { createContext, useCallback, useContext, useEffect, useState } from 'react';
import { useAuth } from './AuthContext';
import { api } from '@/api/client';

interface ClassSessionContextValue {
  /** True while a professor's class QR session timer is running. */
  sessionActive: boolean;
  /** FacultyPage updates this as the session lifecycle changes. */
  setSessionActive: (active: boolean) => void;
  /** Re-check the server for an active session (e.g. after a reload). */
  refresh: () => Promise<void>;
}

const ClassSessionContext = createContext<ClassSessionContextValue | undefined>(undefined);

export function ClassSessionProvider({ children }: { children: React.ReactNode }) {
  const { user } = useAuth();
  const [sessionActive, setSessionActive] = useState(false);

  const refresh = useCallback(async () => {
    if (user?.role !== 'professor') {
      setSessionActive(false);
      return;
    }
    try {
      const res = await api.get('/api/professor/active-session');
      const active = res?.active_session;
      setSessionActive(Boolean(active && (active.ttl_seconds > 0)));
    } catch {
      setSessionActive(false);
    }
  }, [user?.role]);

  // Seed the global state from the server whenever a professor session starts,
  // so the header lock is accurate even after a reload on a non-dashboard page.
  useEffect(() => {
    refresh();
  }, [refresh]);

  return (
    <ClassSessionContext.Provider value={{ sessionActive, setSessionActive, refresh }}>
      {children}
    </ClassSessionContext.Provider>
  );
}

export function useClassSession(): ClassSessionContextValue {
  const ctx = useContext(ClassSessionContext);
  if (!ctx) {
    throw new Error('useClassSession must be used within a ClassSessionProvider');
  }
  return ctx;
}

export default ClassSessionContext;