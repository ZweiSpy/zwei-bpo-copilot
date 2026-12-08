import React, { useCallback, useEffect, useRef, useState } from 'react';
import {
  Building2,
  UploadCloud,
  Brain,
  Scale,
  BarChart3,
  FileSearch,
  Shield,
  Sun,
  Moon,
  LogOut,
} from 'lucide-react';
import {
  api,
  setApiAuthToken,
  type Client,
  type HealthInfo,
  type PublicConfig,
  type PublicHealth,
} from './shared/api';
import { currentCompetenceMonth } from './shared/format';
import { getSupabaseClient } from './shared/supabase';
import { LoginView } from './features/auth/LoginView';
import { ClientsView } from './features/clients/ClientsView';
import { InboxView } from './features/inbox/InboxView';
import { TransactionsView } from './features/transactions/TransactionsView';
import { ReconciliationView } from './features/reconciliation/ReconciliationView';
import { DashboardView } from './features/dashboard/DashboardView';
import { VaultView } from './features/vault/VaultView';
import { TeamAuditView } from './features/team/TeamAuditView';

type NavKey = 'dashboard' | 'clients' | 'inbox' | 'transactions' | 'reconciliation' | 'vault' | 'team';

const NAV_ITEMS: Array<{ key: NavKey; label: string; icon: React.ComponentType<{ className?: string }> }> = [
  { key: 'dashboard', label: 'Radar & Fechamento', icon: BarChart3 },
  { key: 'clients', label: 'Carteira de Clientes', icon: Building2 },
  { key: 'inbox', label: 'Caixa de Entrada', icon: UploadCloud },
  { key: 'transactions', label: 'Lançamentos & Regras', icon: Brain },
  { key: 'reconciliation', label: 'Mesa & Hub ERP', icon: Scale },
  { key: 'vault', label: 'Cofre Fiscal Ninja', icon: FileSearch },
  { key: 'team', label: 'Equipe & Auditoria', icon: Shield },
];

export default function App() {
  const [nav, setNav] = useState<NavKey>('clients');
  const [theme, setTheme] = useState<'zwei-dark' | 'zwei-light'>('zwei-dark');
  const [pubConfig, setPubConfig] = useState<PublicConfig | null>(null);
  const [publicHealth, setPublicHealth] = useState<PublicHealth | null>(null);
  const [booting, setBooting] = useState(true);
  const [sessionReady, setSessionReady] = useState(false);
  const [authError, setAuthError] = useState<string | null>(null);

  const [clients, setClients] = useState<Client[]>([]);
  const [selectedClientId, setSelectedClientId] = useState<string>('');
  const [competenceMonth, setCompetenceMonth] = useState<string>(currentCompetenceMonth());
  const [health, setHealth] = useState<HealthInfo | null>(null);
  const [toast, setToast] = useState<string | null>(null);
  const authUnsubRef = useRef<(() => void) | null>(null);

  useEffect(() => {
    document.documentElement.setAttribute('data-theme', theme);
  }, [theme]);

  function showToast(msg: string) {
    setToast(msg);
    window.setTimeout(() => setToast((cur) => (cur === msg ? null : cur)), 5500);
  }

  const loadAuthenticatedWorkspace = useCallback(async (cfgOverride?: PublicConfig | null): Promise<boolean> => {
    const activeCfg = cfgOverride ?? pubConfig;
    try {
      const [h, list] = await Promise.all([api.health(), api.listClients()]);
      setHealth(h);
      setClients(list);
      setSelectedClientId((prev) => {
        if (list.length === 0) return '';
        if (prev && list.some((c) => c.id === prev)) return prev;
        return list[0].id;
      });
      setSessionReady(true);
      return true;
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Acesso negado.';
      setAuthError(msg);
      setSessionReady(false);
      if (activeCfg?.auth_required) {
        const supa = getSupabaseClient(activeCfg.supabase_url, activeCfg.supabase_anon_key);
        await supa?.auth.signOut();
      }
      return false;
    }
  }, [pubConfig]);

  const bootApplication = useCallback(async () => {
    if (authUnsubRef.current) {
      authUnsubRef.current();
      authUnsubRef.current = null;
    }
    setBooting(true);
    setAuthError(null);
    try {
      const cfg = await api.publicConfig();
      setPubConfig(cfg);

      // Diagnóstico em background (não bloqueia a UI, mas informa avisos úteis do banco)
      api
        .publicHealth()
        .then((ph) => setPublicHealth(ph))
        .catch(() => setPublicHealth(null));

      if (!cfg.auth_required) {
        await loadAuthenticatedWorkspace(cfg);
        return;
      }

      const supa = getSupabaseClient(cfg.supabase_url, cfg.supabase_anon_key);
      if (!supa) {
        setSessionReady(false);
        setAuthError('Configure SUPABASE_URL e SUPABASE_ANON_KEY nas variáveis de ambiente da Vercel.');
        return;
      }

      const { data } = await supa.auth.getSession();
      if (data.session?.access_token) {
        setApiAuthToken(data.session.access_token);
        await loadAuthenticatedWorkspace(cfg);
      } else {
        setSessionReady(false);
      }

      const { data: sub } = supa.auth.onAuthStateChange(async (_evt, session) => {
        if (session?.access_token) {
          setApiAuthToken(session.access_token);
          setAuthError(null);
          await loadAuthenticatedWorkspace(cfg);
        } else {
          setApiAuthToken(null);
          setSessionReady(false);
        }
      });
      authUnsubRef.current = () => sub.subscription.unsubscribe();
    } catch (err) {
      // Fail-Closed estrito: se /api/v1/public/config falhar, mantém pubConfig=null e trava na LoginView
      setPubConfig(null);
      setSessionReady(false);
      const detail = err instanceof Error ? err.message : 'Erro desconhecido';
      setAuthError(`Não foi possível conectar à API do Zwei BPO Copilot (${detail}).`);
    } finally {
      setBooting(false);
    }
  }, [loadAuthenticatedWorkspace]);

  useEffect(() => {
    void bootApplication();

    const params = new URLSearchParams(window.location.search);
    if (params.get('olist_connected') === '1') {
      showToast('Olist conectado via OAuth 2.0 com sucesso!');
      setNav('reconciliation');
      window.history.replaceState({}, '', window.location.pathname);
    } else if (params.get('olist_error')) {
      showToast(`Falha no OAuth Olist: ${params.get('olist_error')}`);
      window.history.replaceState({}, '', window.location.pathname);
    }

    return () => {
      if (authUnsubRef.current) {
        authUnsubRef.current();
        authUnsubRef.current = null;
      }
    };
  }, []);

  async function refreshClients() {
    try {
      const list = await api.listClients();
      setClients(list);
      if (list.length > 0 && !list.some((c) => c.id === selectedClientId)) {
        setSelectedClientId(list[0].id);
      }
      if (list.length === 0) setSelectedClientId('');
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Erro ao atualizar carteira.');
    }
  }

  async function handleLogout() {
    if (!pubConfig) return;
    const supa = getSupabaseClient(pubConfig.supabase_url, pubConfig.supabase_anon_key);
    await supa?.auth.signOut();
    setApiAuthToken(null);
    setSessionReady(false);
  }

  if (booting) {
    return (
      <div className="flex min-h-screen flex-col items-center justify-center bg-[#020617] text-slate-300">
        <img src="/z-logo.png" alt="Zwei" className="mb-4 h-16 w-16 animate-pulse rounded-2xl" />
        <span className="text-xs tracking-widest uppercase text-cyan-400">Inicializando Zwei BPO Copilot...</span>
      </div>
    );
  }

  // Fail-Closed: nunca exibe o sistema sem configuração válida ou sem sessão aprovada pela allowlist
  const mustBlockAtLogin = !pubConfig || !sessionReady;
  if (mustBlockAtLogin) {
    const supa = pubConfig ? getSupabaseClient(pubConfig.supabase_url, pubConfig.supabase_anon_key) : null;
    return (
      <LoginView
        supabase={supa}
        apiConnected={Boolean(pubConfig)}
        publicHealth={publicHealth}
        authError={authError}
        onRetryConnection={bootApplication}
      />
    );
  }

  const activeClient = clients.find((c) => c.id === selectedClientId) ?? null;

  return (
    <div className="flex min-h-screen bg-zwei-bg text-zwei-text">
      {/* Sidebar com Logo Oficial >Z< do Zwei Finance */}
      <aside className="flex w-64 shrink-0 flex-col border-r border-zwei-border bg-zwei-surface">
        <div className="border-b border-zwei-border p-5">
          <div className="flex items-center gap-3">
            <img
              src="/z-logo.png"
              alt="Zwei Coorporações"
              className="h-10 w-10 rounded-xl border border-cyan-400/30 object-cover"
            />
            <div>
              <div className="text-sm font-bold tracking-wide text-zwei-primary">ZWEI BPO COPILOT</div>
              <div className="text-[11px] text-zwei-muted">
                {health ? `${health.mode.toUpperCase()} • v${health.version}` : 'Online'}
              </div>
            </div>
          </div>
        </div>

        <nav className="flex-1 space-y-1 p-3">
          {NAV_ITEMS.map(({ key, label, icon: Icon }) => {
            const active = nav === key;
            return (
              <button
                key={key}
                onClick={() => setNav(key)}
                className={`flex w-full items-center gap-3 rounded-lg px-3 py-2.5 text-left text-sm font-medium transition ${
                  active
                    ? 'bg-cyan-400/15 text-zwei-primary ring-1 ring-cyan-400/30'
                    : 'text-zwei-muted hover:bg-zwei-surfaceAlt hover:text-zwei-text'
                }`}
              >
                <Icon className="h-4 w-4 shrink-0" />
                {label}
              </button>
            );
          })}
        </nav>

        <div className="border-t border-zwei-border p-4 text-[11px] text-zwei-muted">
          <div className="truncate font-medium text-zwei-text">{health?.user_email ?? 'Operador'}</div>
          <div className="mt-0.5 flex items-center justify-between">
            <span className="uppercase text-zwei-primary">{health?.user_role ?? 'owner'}</span>
            {pubConfig.auth_required && (
              <button
                onClick={handleLogout}
                className="inline-flex items-center gap-1 text-rose-400 hover:underline"
              >
                <LogOut className="h-3 w-3" /> Sair
              </button>
            )}
          </div>
        </div>
      </aside>

      {/* Main Content */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex flex-wrap items-center justify-between gap-3 border-b border-zwei-border bg-zwei-surface/80 px-6 py-3 backdrop-blur">
          <div className="flex flex-wrap items-center gap-3">
            <div className="flex items-center gap-2">
              <span className="text-xs font-medium text-zwei-muted">Empresa:</span>
              <select
                className="zwei-input min-w-[210px] text-xs font-semibold"
                value={selectedClientId}
                onChange={(e) => setSelectedClientId(e.target.value)}
              >
                {clients.length === 0 ? (
                  <option value="">Nenhuma empresa cadastrada</option>
                ) : (
                  clients.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.name}
                    </option>
                  ))
                )}
              </select>
            </div>
            <div className="flex items-center gap-2">
              <span className="text-xs font-medium text-zwei-muted">Competência:</span>
              <input
                type="month"
                className="zwei-input text-xs font-semibold"
                value={competenceMonth}
                onChange={(e) => setCompetenceMonth(e.target.value)}
              />
            </div>
          </div>

          <button
            onClick={() => setTheme((t) => (t === 'zwei-dark' ? 'zwei-light' : 'zwei-dark'))}
            className="zwei-btn-secondary inline-flex items-center gap-2 text-xs"
          >
            {theme === 'zwei-dark' ? (
              <Sun className="h-4 w-4 text-amber-300" />
            ) : (
              <Moon className="h-4 w-4 text-cyan-700" />
            )}
            {theme === 'zwei-dark' ? 'Zwei Light' : 'Zwei Dark'}
          </button>
        </header>

        {toast && (
          <div className="fixed bottom-5 right-5 z-50 max-w-md rounded-xl border border-zwei-primary/40 bg-zwei-surface px-4 py-3 text-sm shadow-2xl">
            {toast}
          </div>
        )}

        <main className="mx-auto w-full max-w-7xl flex-1 p-6">
          {nav === 'clients' && (
            <ClientsView
              clients={clients}
              selectedClientId={selectedClientId}
              competenceMonth={competenceMonth}
              onSelectClient={setSelectedClientId}
              onRefresh={refreshClients}
              onToast={showToast}
            />
          )}
          {nav === 'inbox' && (
            <InboxView client={activeClient} competenceMonth={competenceMonth} onToast={showToast} />
          )}
          {nav === 'transactions' && (
            <TransactionsView client={activeClient} competenceMonth={competenceMonth} onToast={showToast} />
          )}
          {nav === 'reconciliation' && (
            <ReconciliationView
              client={activeClient}
              competenceMonth={competenceMonth}
              redirectUri={health?.olist_redirect_uri ?? `${window.location.origin}/api/v1/erp/olist/callback`}
              onToast={showToast}
            />
          )}
          {nav === 'dashboard' && (
            <DashboardView
              client={activeClient}
              competenceMonth={competenceMonth}
              onSelectClient={setSelectedClientId}
              onToast={showToast}
            />
          )}
          {nav === 'vault' && (
            <VaultView client={activeClient} competenceMonth={competenceMonth} onToast={showToast} />
          )}
          {nav === 'team' && (
            <TeamAuditView
              userRole={health?.user_role ?? 'owner'}
              selectedClientId={selectedClientId}
              onToast={showToast}
            />
          )}
        </main>
      </div>
    </div>
  );
}
