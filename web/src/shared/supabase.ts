import { createClient, type SupabaseClient } from '@supabase/supabase-js';

let clientInstance: SupabaseClient | null = null;

export function getSupabaseClient(runtimeUrl?: string, runtimeAnonKey?: string): SupabaseClient | null {
  if (clientInstance) return clientInstance;
  const url = (import.meta.env.VITE_SUPABASE_URL as string | undefined) || runtimeUrl || '';
  const key = (import.meta.env.VITE_SUPABASE_ANON_KEY as string | undefined) || runtimeAnonKey || '';
  if (!url.trim() || !key.trim()) return null;
  clientInstance = createClient(url.trim(), key.trim(), {
    auth: {
      persistSession: true,
      autoRefreshToken: true,
    },
  });
  return clientInstance;
}
