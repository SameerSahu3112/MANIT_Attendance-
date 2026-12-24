import React, { createContext, useContext, useState, useEffect } from 'react';
import { api } from '@/api/client';

export interface User {
  user_id: number;
  name: string;
  email: string;
  role: 'student' | 'professor';
  scholar_number?: string;
  roll_number?: string;
  department?: string;
  section?: string;
  professor_id_code?: string;
}

interface AuthResult {
  success: boolean;
  message?: string;
  code?: string;
  email?: string;
  email_verification_required?: boolean;
}

interface AuthContextType {
  user: User | null;
  loading: boolean;
  loginStudent: (identifier: string, password: string) => Promise<AuthResult>;
  registerStudent: (data: {
    name: string;
    roll_number: string;
    scholar_number?: string;
    email: string;
    department: string;
    section?: string;
    password: string;
    confirm_password?: string;
  }) => Promise<AuthResult>;
  loginProfessor: (email: string, password: string) => Promise<AuthResult>;
  registerProfessor: (data: {
    name: string;
    email: string;
    department: string;
    registration_code?: string;
    password: string;
    confirm_password?: string;
  }) => Promise<AuthResult>;
  verifyOtp: (email: string, code: string, purpose: string) => Promise<AuthResult>;
  resendOtp: (email: string, purpose: string) => Promise<AuthResult>;
  logout: () => Promise<AuthResult>;
  refreshUser: () => Promise<void>;
}

const AuthContext = createContext<AuthContextType | undefined>(undefined);

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);

  const refreshUser = async () => {
    try {
      const data = await api.get('/api/auth/me');
      if (data.authenticated && data.user) {
        setUser(data.user);
      } else {
        setUser(null);
      }
    } catch {
      setUser(null);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    refreshUser();
  }, []);

  useEffect(() => {
    if (!user) return;
    const heartbeat = window.setInterval(() => {
      api.post('/api/auth/browser-heartbeat').catch(() => undefined);
    }, 30_000);
    return () => window.clearInterval(heartbeat);
  }, [user?.user_id]);

  const loginStudent = async (identifier: string, password: string) => {
    try {
      const res = await api.post('/api/auth/student/login', { roll_number: identifier, password });
      if (res.success && res.user) {
        setUser(res.user);
        return { success: true };
      }
      return { success: false, message: res.message || 'Login failed' };
    } catch (err: any) {
      return { success: false, message: err.message || 'Login failed', code: err.code, email: err.data?.email };
    }
  };

  const registerStudent = async (formData: any) => {
    try {
      const res = await api.post('/api/auth/student/register', formData);
      return {
        success: res.success,
        message: res.message,
        email: res.email,
        email_verification_required: res.email_verification_required,
      };
    } catch (err: any) {
      return { success: false, message: err.message || 'Registration failed', code: err.code };
    }
  };

  const verifyOtp = async (email: string, code: string, purpose: string) => {
    try {
      const res = await api.post('/api/auth/verify-otp', { email, code, purpose });
      return { success: res.success, message: res.message };
    } catch (err: any) {
      return { success: false, message: err.message || 'Verification failed', code: err.code };
    }
  };

  const resendOtp = async (email: string, purpose: string) => {
    try {
      const res = await api.post('/api/auth/resend-otp', { email, purpose });
      return { success: res.success, message: res.message };
    } catch (err: any) {
      return { success: false, message: err.message || 'Could not resend code', code: err.code };
    }
  };

  const loginProfessor = async (email: string, password: string) => {
    try {
      const res = await api.post('/api/auth/professor/login', { email, password });
      if (res.success && res.user) {
        setUser(res.user);
        return { success: true };
      }
      return { success: false, message: res.message || 'Login failed' };
    } catch (err: any) {
      return { success: false, message: err.message || 'Login failed', code: err.code, email: err.data?.email };
    }
  };

  const registerProfessor = async (formData: any) => {
    try {
      const res = await api.post('/api/auth/professor/register', formData);
      return {
        success: res.success,
        message: res.message,
        email: res.email,
        email_verification_required: res.email_verification_required,
      };
    } catch (err: any) {
      return { success: false, message: err.message || 'Registration failed', code: err.code };
    }
  };

  const logout = async (): Promise<{ success: boolean; message?: string; code?: string }> => {
    try {
      await api.post('/api/auth/logout');
      setUser(null);
      return { success: true };
    } catch (err: any) {
      // The server may reject logout (e.g. a live class session is running).
      // Keep the user signed in and surface the reason.
      return { success: false, message: err.message || 'Logout failed', code: err.code };
    }
  };

  return (
    <AuthContext.Provider
      value={{
        user,
        loading,
        loginStudent,
        registerStudent,
        loginProfessor,
        registerProfessor,
        verifyOtp,
        resendOtp,
        logout,
        refreshUser,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
};

export const useAuth = () => {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error('useAuth must be used within an AuthProvider');
  }
  return context;
};
