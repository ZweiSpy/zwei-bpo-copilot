import React, { useState } from 'react';
import { Lock, Mail, KeyRound, ShieldAlert, RefreshCw, AlertTriangle, CheckCircle2 } from 'lucide-react';
import type { SupabaseClient } from '@supabase/supabase-js';
import type { PublicHealth } from '../../shared/api';

interface Props {
  supabase: SupabaseClient | null;
  apiConnected: boolean;
  publicHealth: PublicHealth | null;
  authError: string | null;
  onRetryConnection: () => void;
}

export const LoginView: React.FC<Props> = ({
  supabase,
  apiConnected,
  publicHealth,
  authError,
  onRetryConnection,
}) => {
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [loading, setLoading] = useState(false);
  const [retrying, setRetrying] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function handleLogin(e: React.FormEvent) {
    e.preventDefault();
    if (!apiConnected) {
      setError('A API ainda não respondeu. Clique em "Tentar Reconectar" abaixo.');
      return;
    }
    if (!supabase) {
      setError('Configuração do Supabase Auth ausente (SUPABASE_URL e SUPABASE_ANON_KEY na Vercel).');
      return;
    }
    setLoading(true);
    setError(null);
    setMessage(null);
    try {
      const { error: signInError } = await supabase.auth.signInWithPassword({
        email: email.trim(),
        password,
      });
      if (signInError) {
        setError('E-mail ou senha inválidos.');
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Erro ao autenticar.');
    } finally {
      setLoading(false);
    }
  }

  async function handleRetry() {
    setRetrying(true);
    setError(null);
    try {
      await onRetryConnection();
    } finally {
      setRetrying(false);
    }
  }

  async function handleResetPassword() {
    if (!supabase) return;
    if (!email.trim()) {
      setError('Digite seu e-mail acima antes de solicitar a redefinição de senha.');
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const { error: resetErr } = await supabase.auth.resetPasswordForEmail(email.trim(), {
        redirectTo: window.location.origin,
      });
      if (resetErr) setError(resetErr.message);
      else setMessage('Link de redefinição enviado para o seu e-mail.');
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-[#020617] px-4 py-10 text-slate-100">
      <div className="w-full max-w-md rounded-2xl border border-cyan-400/25 bg-[#0F172A]/90 p-8 shadow-2xl backdrop-blur">
        <div className="flex flex-col items-center text-center">
          <img
            src="/z-logo.png"
            alt="Zwei Coorporações LTDA"
            className="mb-4 h-20 w-20 rounded-2xl border border-cyan-400/30 object-cover shadow-lg shadow-cyan-500/10"
          />
          <h1 className="text-2xl font-bold tracking-tight text-cyan-400">ZWEI BPO COPILOT</h1>
          <p className="mt-1 text-xs text-slate-400">
            Acesso Corporativo Restrito — Zwei Coorporações LTDA
          </p>
          <div className="mt-2 inline-flex items-center gap-1.5 rounded-full border border-slate-700/80 bg-slate-900/70 px-3 py-0.5 text-[11px]">
            {apiConnected && publicHealth?.db_reachable !== false ? (
              <>
                <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400" />
                <span className="text-emerald-300">Servidor Online • Proteção Fail-Closed</span>
              </>
            ) : (
              <>
                <AlertTriangle className="h-3.5 w-3.5 text-amber-400" />
                <span className="text-amber-300">
                  {apiConnected ? 'Atenção na conexão com o Banco' : 'Verificando API Serverless'}
                </span>
              </>
            )}
          </div>
        </div>

        {(error || authError) && (
          <div className="mt-5 space-y-2 rounded-lg border border-rose-500/30 bg-rose-500/10 p-3 text-xs text-rose-300">
            <div className="flex items-start gap-2">
              <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0" />
              <span>{error || authError}</span>
            </div>
            {!apiConnected && (
              <button
                type="button"
                onClick={handleRetry}
                disabled={retrying}
                className="inline-flex items-center gap-1.5 rounded-md border border-cyan-400/40 bg-cyan-500/15 px-3 py-1.5 text-xs font-semibold text-cyan-300 hover:bg-cyan-500/25"
              >
                <RefreshCw className={`h-3.5 w-3.5 ${retrying ? 'animate-spin' : ''}`} />
                {retrying ? 'Reconectando...' : 'Tentar Reconectar'}
              </button>
            )}
          </div>
        )}

        {publicHealth?.warning && (
          <div className="mt-4 flex items-start gap-2 rounded-lg border border-amber-500/30 bg-amber-500/10 p-3 text-xs text-amber-200">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-400" />
            <span>{publicHealth.warning}</span>
          </div>
        )}

        {message && (
          <div className="mt-5 rounded-lg border border-emerald-500/30 bg-emerald-500/10 p-3 text-xs text-emerald-300">
            {message}
          </div>
        )}

        <form onSubmit={handleLogin} className="mt-6 space-y-4">
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-400">E-mail Corporativo</label>
            <div className="relative">
              <Mail className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
              <input
                type="email"
                required
                autoComplete="email"
                placeholder="voce@zweicoorp.com.br"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="zwei-input w-full pl-9"
              />
            </div>
          </div>

          <div>
            <label className="mb-1 block text-xs font-medium text-slate-400">Senha de Acesso</label>
            <div className="relative">
              <KeyRound className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
              <input
                type="password"
                required
                autoComplete="current-password"
                placeholder="••••••••"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="zwei-input w-full pl-9"
              />
            </div>
          </div>

          <button
            type="submit"
            disabled={loading || !apiConnected}
            className="zwei-btn-primary mt-2 flex w-full items-center justify-center gap-2 py-2.5 disabled:opacity-50"
          >
            <Lock className="h-4 w-4" />
            {loading ? 'Autenticando...' : 'Entrar no Escritório Digital'}
          </button>
        </form>

        <div className="mt-5 flex items-center justify-between border-t border-slate-800 pt-4 text-xs text-slate-400">
          <span>Cadastro público desativado</span>
          <button
            type="button"
            onClick={handleResetPassword}
            className="font-medium text-cyan-400 hover:underline"
          >
            Esqueci minha senha
          </button>
        </div>
      </div>
    </div>
  );
};
