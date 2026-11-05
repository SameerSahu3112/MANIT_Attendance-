/**
 * Centralized API client for MANIT Attendance System
 * Supports cookie-based sessions, json serialization, and error handling.
 */

const API_BASE_URL = import.meta.env.VITE_API_URL || '';

export class ApiError extends Error {
  status: number;
  data: any;

  constructor(message: string, status: number, data?: any) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.data = data;
  }
}

function getBrowserId(): string {
  const key = 'manit_browser_id';
  let id = localStorage.getItem(key);
  if (!id) {
    id = typeof crypto !== 'undefined' && 'randomUUID' in crypto
      ? crypto.randomUUID()
      : `${Date.now().toString(36)}-${Math.random().toString(36).slice(2)}-${Math.random().toString(36).slice(2)}`;
    localStorage.setItem(key, id);
  }
  return id;
}

async function request<T = any>(endpoint: string, options: RequestInit = {}): Promise<T> {
  const url = API_BASE_URL ? `${API_BASE_URL}${endpoint}` : endpoint;
  const config: RequestInit = {
    ...options,
    credentials: 'include',
    headers: {
      'Content-Type': 'application/json',
      Accept: 'application/json',
      'X-Browser-ID': getBrowserId(),
      ...options.headers,
    },
  };

  const response = await fetch(url, config);

  let data: any;
  const contentType = response.headers.get('content-type');
  if (contentType && contentType.includes('application/json')) {
    data = await response.json();
  } else {
    data = await response.text();
  }

  if (!response.ok) {
    const errorMsg = (typeof data === 'object' && data?.message) || response.statusText || 'Request failed';
    const error = new ApiError(errorMsg, response.status, data);
    (error as ApiError & { code?: string }).code = data?.code;
    throw error;
  }

  return data as T;
}

export const api = {
  get: <T = any>(url: string, options?: RequestInit) => request<T>(url, { method: 'GET', ...options }),
  post: <T = any>(url: string, body?: any, options?: RequestInit) =>
    request<T>(url, {
      method: 'POST',
      body: body !== undefined ? JSON.stringify(body) : undefined,
      ...options,
    }),
  put: <T = any>(url: string, body?: any, options?: RequestInit) =>
    request<T>(url, {
      method: 'PUT',
      body: body !== undefined ? JSON.stringify(body) : undefined,
      ...options,
    }),
  del: <T = any>(url: string, options?: RequestInit) => request<T>(url, { method: 'DELETE', ...options }),
};
