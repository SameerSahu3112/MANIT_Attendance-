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

interface AuthContextType {
  user: User | null;
  loading: boolean;
  loginStudent: (identifier: string, password: string) => Promise<{ success: boolean; message?: string; code?: string; requires_otp?: boolean }>;
  verifyStudentOtp: (identifier: string, otp: string) => Promise<{ success: boolean; message?: string }>;
  registerStudent: (data: {
    name: string;
    roll_number: string;
    email: string;
    department: string;
    password: string;
    confirm_password?: string;
  }) => Promise<{ success: boolean; message?: string }>;
  loginProfessor: (email: string, password: string) => Promise<{ success: boolean; message?: string; code?: string }>;
  registerProfessor: (data: {
    name: string;
    email: string;
    department: string;
    password: string;
    confirm_password?: string;
  }) => Promise<{ success: boolean; message?: string }>;
  logout: () => Promise<void>;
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
      if (res.requires_otp) {
        return { success: false, requires_otp: true, message: res.message };
      }
      if (res.success && res.user) {
        setUser(res.user);
        return { success: true };
      }
      return { success: false, message: res.message || 'Login failed' };
    } catch (err: any) {
      return { success: false, message: err.message || 'Login failed', code: err.code };
    }
  };

  const verifyStudentOtp = async (identifier: string, otp: string) => {
    try {
      const res = await api.post('/api/auth/student/verify-otp', { roll_number: identifier, otp });
      if (res.success && res.user) {
        setUser(res.user);
        return { success: true };
      }
      return { success: false, message: res.message || 'Verification failed' };
    } catch (err: any) {
      return { success: false, message: err.message || 'Verification failed' };
    }
  };

  const registerStudent = async (formData: any) => {
    try {
      const res = await api.post('/api/auth/student/register', formData);
      return { success: res.success, message: res.message };
    } catch (err: any) {
      return { success: false, message: err.message || 'Registration failed' };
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
      return { success: false, message: err.message || 'Login failed', code: err.code };
    }
  };

  const registerProfessor = async (formData: any) => {
    try {
      const res = await api.post('/api/auth/professor/register', formData);
      return { success: res.success, message: res.message };
    } catch (err: any) {
      return { success: false, message: err.message || 'Registration failed' };
    }
  };

  const logout = async () => {
    try {
      await api.post('/api/auth/logout');
    } finally {
      setUser(null);
    }
  };

  return (
    <AuthContext.Provider
      value={{
        user,
        loading,
        loginStudent,
        verifyStudentOtp,
        registerStudent,
        loginProfessor,
        registerProfessor,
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
