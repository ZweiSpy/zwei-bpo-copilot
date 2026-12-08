import React, { useEffect, useState } from 'react';
import { Shield, UserPlus, Trash2, CheckCircle2, Ban, History } from 'lucide-react';
import { api, type AuditLogItem, type TeamMember } from '../../shared/api';

interface Props {
  userRole: 'owner' | 'analyst' | 'viewer';
  selectedClientId: string;
  onToast: (msg: string) => void;
}

export const TeamAuditView: React.FC<Props> = ({ userRole, selectedClientId, onToast }) => {
  const [members, setMembers] = useState<TeamMember[]>([]);
  const [logs, setLogs] = useState<AuditLogItem[]>([]);
  const [email, setEmail] = useState('');
  const [fullName, setFullName] = useState('');
  const [role, setRole] = useState<'owner' | 'analyst' | 'viewer'>('analyst');
  const [password, setPassword] = useState('');
  const [filterClientOnly, setFilterClientOnly] = useState(false);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    loadAll();
  }, [selectedClientId, filterClientOnly]);

  async function loadAll() {
    try {
      const [m, l] = await Promise.all([
        api.listTeamMembers(),
        api.listAuditLogs(filterClientOnly && selectedClientId ? selectedClientId : undefined),
      ]);
      setMembers(m);
      setLogs(l);
    } catch {
      // ignore
    }
  }

  async function handleAdd(e: React.FormEvent) {
    e.preventDefault();
    if (!email.trim()) return;
    setBusy(true);
    try {
      await api.addTeamMember({
        email: email.trim(),
        full_name: fullName.trim(),
        role,
        password: password.trim() || undefined,
      });
      setEmail('');
      setFullName('');
      setPassword('');
      await loadAll();
      onToast('Operador autorizado! Se a senha foi preenchida, o login já está ativo no Supabase Auth.');
    } catch (err) {
      onToast(err instanceof Error ? err.message : 'Erro ao cadastrar membro.');
    } finally {
      setBusy(false);
    }
  }

  async function handleToggleActive(m: TeamMember) {
    try {
      await api.updateTeamMember(m.id, { is_active: !m.is_active });
      await loadAll();
      onToast(`Acesso de ${m.email} ${!m.is_active ? 'reativado' : 'bloqueado'}.`);
    } catch (err) {
      onToast(err instanceof Error ? err.message : 'Erro ao atualizar acesso.');
    }
  }

  async function handleDelete(m: TeamMember) {
    if (!window.confirm(`Remover "${m.email}" da equipe autorizada?`)) return;
    try {
      await api.deleteTeamMember(m.id);
      await loadAll();
      onToast('Operador removido da allowlist.');
    } catch (err) {
      onToast(err instanceof Error ? err.message : 'Erro ao remover membro.');
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Equipe Restrita & Trilha de Auditoria</h1>
        <p className="text-sm text-zwei-muted">
          Controle fechado de quem pode logar no escritório (senhas salvas com hash no Supabase Auth) e histórico de ações.
        </p>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        {/* Cadastrar Novo Operador (Owner Only) */}
        <div className="zwei-card p-5">
          <div className="mb-4 flex items-center gap-2 font-semibold text-zwei-primary">
            <UserPlus className="h-4 w-4" /> Autorizar Operador do Escritório
          </div>
          {userRole !== 'owner' ? (
            <p className="text-xs text-zwei-muted">
              Apenas o administrador (<strong>Owner</strong>) pode adicionar ou bloquear logins da equipe.
            </p>
          ) : (
            <form onSubmit={handleAdd} className="space-y-3">
              <div>
                <label className="text-xs text-zwei-muted">Nome Completo</label>
                <input
                  className="zwei-input mt-1 w-full"
                  placeholder="Ex.: Analista Financeiro"
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                />
              </div>
              <div>
                <label className="text-xs text-zwei-muted">E-mail de Login *</label>
                <input
                  type="email"
                  required
                  className="zwei-input mt-1 w-full"
                  placeholder="analista@zweicoorp.com.br"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                />
              </div>
              <div>
                <label className="text-xs text-zwei-muted">Senha Inicial (mín. 8 caracteres)</label>
                <input
                  type="password"
                  minLength={8}
                  className="zwei-input mt-1 w-full"
                  placeholder="Cria direto no Supabase Auth"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                />
              </div>
              <div>
                <label className="text-xs text-zwei-muted">Perfil de Permissão</label>
                <select
                  className="zwei-input mt-1 w-full"
                  value={role}
                  onChange={(e) => setRole(e.target.value as 'owner' | 'analyst' | 'viewer')}
                >
                  <option value="analyst">Analista BPO (Opera empresas, não exclui clientes)</option>
                  <option value="viewer">Somente Leitura (Auditoria / Consulta)</option>
                  <option value="owner">Owner / Tech Lead (Acesso Total)</option>
                </select>
              </div>
              <button type="submit" disabled={busy} className="zwei-btn-primary w-full">
                {busy ? 'Salvando...' : 'Autorizar Login'}
              </button>
            </form>
          )}
        </div>

        {/* Allowlist de Membros */}
        <div className="zwei-card p-5 lg:col-span-2">
          <div className="mb-3 flex items-center gap-2 font-semibold">
            <Shield className="h-4 w-4 text-zwei-primary" /> Operadores Autorizados ({members.length})
          </div>
          {members.length === 0 ? (
            <p className="text-xs text-zwei-muted">
              Modo Desktop Local ativo (ou aguardando 1º login Owner no modo SaaS).
            </p>
          ) : (
            <div className="space-y-2">
              {members.map((m) => (
                <div
                  key={m.id}
                  className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-zwei-border bg-zwei-surfaceAlt px-3.5 py-2.5 text-xs"
                >
                  <div>
                    <div className="font-semibold">
                      {m.full_name || m.email}{' '}
                      <span className="ml-1 rounded bg-cyan-500/15 px-2 py-0.5 uppercase text-zwei-primary">
                        {m.role}
                      </span>
                    </div>
                    <div className="text-zwei-muted">{m.email}</div>
                  </div>
                  {userRole === 'owner' && (
                    <div className="flex items-center gap-1.5">
                      <button
                        onClick={() => handleToggleActive(m)}
                        className="zwei-btn-secondary inline-flex items-center gap-1 px-2.5 py-1 text-xs"
                      >
                        {m.is_active ? (
                          <>
                            <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400" /> Ativo
                          </>
                        ) : (
                          <>
                            <Ban className="h-3.5 w-3.5 text-rose-400" /> Bloqueado
                          </>
                        )}
                      </button>
                      <button
                        onClick={() => handleDelete(m)}
                        className="rounded p-1.5 text-rose-400 hover:bg-rose-500/10"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* Trilha de Auditoria */}
      <div className="zwei-card overflow-hidden">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-zwei-border px-5 py-3.5">
          <div className="flex items-center gap-2 font-semibold">
            <History className="h-4 w-4 text-zwei-primary" /> Trilha de Auditoria do Escritório ({logs.length})
          </div>
          {selectedClientId && (
            <label className="inline-flex cursor-pointer items-center gap-2 text-xs text-zwei-muted">
              <input
                type="checkbox"
                checked={filterClientOnly}
                onChange={(e) => setFilterClientOnly(e.target.checked)}
                className="accent-cyan-400"
              />
              Filtrar apenas empresa selecionada
            </label>
          )}
        </div>
        <div className="max-h-96 overflow-y-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-zwei-surfaceAlt uppercase text-zwei-muted">
              <tr>
                <th className="px-4 py-2.5">Data/Hora</th>
                <th className="px-4 py-2.5">Operador</th>
                <th className="px-4 py-2.5">Ação</th>
                <th className="px-4 py-2.5">Alvo / Detalhes</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-zwei-border">
              {logs.length === 0 ? (
                <tr>
                  <td colSpan={4} className="px-4 py-6 text-center text-zwei-muted">
                    Nenhum evento registrado ainda.
                  </td>
                </tr>
              ) : (
                logs.map((l) => (
                  <tr key={l.id} className="hover:bg-zwei-surfaceAlt/40">
                    <td className="whitespace-nowrap px-4 py-2.5 text-zwei-muted">
                      {new Date(l.created_at).toLocaleString('pt-BR')}
                    </td>
                    <td className="px-4 py-2.5 font-medium">{l.actor_email}</td>
                    <td className="px-4 py-2.5">
                      <span className="rounded bg-cyan-500/10 px-2 py-0.5 text-zwei-primary">{l.action}</span>
                    </td>
                    <td className="px-4 py-2.5 text-zwei-muted">
                      {l.target_type} {l.target_id ? `#${l.target_id.slice(0, 12)}` : ''} — {l.details_json}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
