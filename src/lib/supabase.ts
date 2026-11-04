/**
 * Supabase client configuration & utilities for MANIT Attendance System
 */

export const SUPABASE_URL =
  import.meta.env.NEXT_PUBLIC_SUPABASE_URL ||
  import.meta.env.VITE_SUPABASE_URL ||
  'https://cxtlaabuwvuegifiyhaj.supabase.co';

export const SUPABASE_PUBLISHABLE_KEY =
  import.meta.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY ||
  import.meta.env.VITE_SUPABASE_ANON_KEY ||
  'sb_publishable_A6wbCqSEpkjB12AJgVpC3Q_I8CQl4on';

export interface SupabaseConfig {
  url: string;
  publishableKey: string;
}

export const supabaseConfig: SupabaseConfig = {
  url: SUPABASE_URL,
  publishableKey: SUPABASE_PUBLISHABLE_KEY,
};

/**
 * Direct REST helper to query Supabase tables if needed
 */
export async function supabaseRestQuery<T = any>(
  table: string,
  params: Record<string, string> = {}
): Promise<T[]> {
  const query = new URLSearchParams(params).toString();
  const endpoint = `${SUPABASE_URL}/rest/v1/${table}${query ? `?${query}` : ''}`;
  const res = await fetch(endpoint, {
    headers: {
      apikey: SUPABASE_PUBLISHABLE_KEY,
      Authorization: `Bearer ${SUPABASE_PUBLISHABLE_KEY}`,
      'Content-Type': 'application/json',
    },
  });
  if (!res.ok) {
    throw new Error(`Supabase query error: ${res.statusText}`);
  }
  return res.json();
}

