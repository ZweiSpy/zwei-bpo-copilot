import React, { useEffect, useState } from 'react';
import {
  FileDown,
  FileSpreadsheet,
  TrendingUp,
  TrendingDown,
  Wallet,
  ShieldCheck,
  Lock,
  Unlock,
  CalendarClock,
  Copy,
} from 'lucide-react';
import { api, type Client, type DashboardSummary } from '../../shared/api';
import { formatBRL } from '../../shared/format';

interface Props {
  client: Client | null;
  competenceMonth: string;
  onSelectClient: (id: string) => void;
  onToast: (msg: string) => void;
}

export const DashboardView: React.FC<Props> = ({
  client,
  competenceMonth,
  onSelectClient,
  onToast,
}) => {
  const [data, setData] = useState<DashboardSummary | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!client) return;
    loadDashboard();
  }, [client?.id, competenceMonth]);

  async function loadDashboard() {
    if (!client) return;
    try {
      const res = await api.getDashboard(client.id, competenceMonth);
      setData(res);
    } catch {
      setData(null);
    }
  }

  async function handleToggleLock() {
    if (!client || !data) return;
    const targetLock = !data.is_month_locked;
    const confirmMsg = targetLock
      ? `Fechar e travar a competência ${competenceMonth} de "${client.name}" contra edições acidentais?`
      : `Reabrir a competência ${competenceMonth} para novos ajustes?`;
    if (!window.confirm(confirmMsg)) return;

    setBusy(true);
    try {
      await api.setMonthLock(client.id, {
        competence_month: competenceMonth,
        lock: targetLock,
        notes: targetLock ? 'Fechamento mensal concluído.' : 'Reaberto pelo Owner.',
      });
      await loadDashboard();
      onToast(
        targetLock
          ? `Competência ${competenceMonth} fechada e protegida!`
          : `Competência ${competenceMonth} reaberta.`,
      );
    } catch (err) {
      onToast(err instanceof Error ? err.message : 'Erro ao alterar trava do mês.');
    } finally {
      setBusy(false);
    }
  }

  async function handleDownloadPdf() {
    if (!client) return;
    try {
      await api.downloadReportPdf(client.id, competenceMonth);
    } catch (err) {
      onToast(err instanceof Error ? err.message : 'Erro ao gerar PDF.');
    }
  }

  async function handleDownloadExcel() {
    if (!client) return;
    try {
      await api.downloadReportExcel(client.id, competenceMonth);
    } catch (err) {
      onToast(err instanceof Error ? err.message : 'Erro ao gerar Excel.');
    }
  }

  async function handleCopyMorningAgenda() {
    if (!data?.upcoming_schedule) return;
    try {
      await navigator.clipboard.writeText(data.upcoming_schedule.morning_whatsapp_text);
      onToast('Agenda matinal de vencimentos copiada para o WhatsApp!');
    } catch {
      onToast('Não foi possível copiar automaticamente.');
    }
  }

  if (!client) {
    return (
      <div className="zwei-card p-8 text-center text-zwei-muted">
        Selecione ou cadastre uma empresa na aba <strong>Carteira de Clientes</strong> para ver o Radar de Caixa.
      </div>
    );
  }

  const sched = data?.upcoming_schedule;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2">
            <h1 className="text-2xl font-bold tracking-tight">Radar de Caixa & Fechamento Mensal</h1>
            {data?.is_month_locked && (
              <span className="rounded-full bg-amber-500/20 px-2.5 py-0.5 text-xs font-semibold text-amber-300">
                🔒 Mês Fechado
              </span>
            )}
          </div>
          <p className="text-sm text-zwei-muted">
            Visão executiva de <strong>{client.name}</strong> ({competenceMonth}) com relatórios timbrados Zwei.
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          <button
            onClick={handleToggleLock}
            disabled={busy}
            className="zwei-btn-secondary inline-flex items-center gap-1.5 text-xs"
          >
            {data?.is_month_locked ? (
              <>
                <Unlock className="h-4 w-4 text-amber-300" /> Reabrir Mês
              </>
            ) : (
              <>
                <Lock className="h-4 w-4 text-zwei-primary" /> Fechar Competência
              </>
            )}
          </button>
          <button onClick={handleDownloadPdf} className="zwei-btn-primary inline-flex items-center gap-2">
            <FileDown className="h-4 w-4" /> Exportar PDF Executivo
          </button>
          <button onClick={handleDownloadExcel} className="zwei-btn-secondary inline-flex items-center gap-2">
            <FileSpreadsheet className="h-4 w-4 text-emerald-400" /> Exportar Excel (.xlsx)
          </button>
        </div>
      </div>

      {/* KPIs */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="zwei-card p-5">
          <div className="flex items-center justify-between text-xs text-zwei-muted">
            Receitas Totais <TrendingUp className="h-4 w-4 text-zwei-income" />
          </div>
          <div className="mt-2 text-2xl font-bold text-zwei-income">{formatBRL(data?.total_income ?? 0)}</div>
        </div>
        <div className="zwei-card p-5">
          <div className="flex items-center justify-between text-xs text-zwei-muted">
            Despesas Totais <TrendingDown className="h-4 w-4 text-zwei-expense" />
          </div>
          <div className="mt-2 text-2xl font-bold text-zwei-expense">{formatBRL(data?.total_expense ?? 0)}</div>
        </div>
        <div className="zwei-card p-5">
          <div className="flex items-center justify-between text-xs text-zwei-muted">
            Resultado Líquido <Wallet className="h-4 w-4 text-zwei-primary" />
          </div>
          <div className="mt-2 text-2xl font-bold text-zwei-primary">{formatBRL(data?.net_result ?? 0)}</div>
          <div className="mt-1 text-xs text-zwei-muted">
            Margem: {data ? `${data.margin_pct.toFixed(1)}%` : '0%'} • Saldo est.: {formatBRL(data?.estimated_balance ?? 0)}
          </div>
        </div>
        <div className="zwei-card p-5">
          <div className="flex items-center justify-between text-xs text-zwei-muted">
            Taxa de Conciliação <ShieldCheck className="h-4 w-4 text-emerald-400" />
          </div>
          <div className="mt-2 text-2xl font-bold">{data ? `${data.reconciliation_rate.toFixed(1)}%` : '0.0%'}</div>
          <div className="mt-1 text-xs text-zwei-muted">
            🟢 {data?.matched_count ?? 0} • 🟡 {data?.divergent_count ?? 0} • 🔴 {data?.orphan_count ?? 0}
          </div>
        </div>
      </div>

      {/* Agenda Matinal de Vencimentos (WhatsApp 1-Clique) */}
      {sched && (
        <div className="zwei-card space-y-3 p-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2 font-semibold">
              <CalendarClock className="h-4 w-4 text-zwei-primary" />
              Agenda Financeira do ERP (Rotina Matinal BPO)
            </div>
            <button
              onClick={handleCopyMorningAgenda}
              className="zwei-btn-primary inline-flex items-center gap-1.5 text-xs"
            >
              <Copy className="h-3.5 w-3.5" /> Copiar Aviso Matinal (WhatsApp)
            </button>
          </div>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3 text-xs">
            <div className="rounded-lg bg-rose-500/10 p-3">
              <div className="text-zwei-muted">Em Atraso / Abertos ({sched.overdue_count})</div>
              <div className="mt-1 text-base font-bold text-rose-400">{formatBRL(sched.overdue_total)}</div>
            </div>
            <div className="rounded-lg bg-amber-500/10 p-3">
              <div className="text-zwei-muted">Vencendo Hoje ({sched.due_today_count})</div>
              <div className="mt-1 text-base font-bold text-amber-300">{formatBRL(sched.due_today_total)}</div>
            </div>
            <div className="rounded-lg bg-cyan-500/10 p-3">
              <div className="text-zwei-muted">Próximos 7 Dias ({sched.next_7_days_count})</div>
              <div className="mt-1 text-base font-bold text-zwei-primary">{formatBRL(sched.next_7_days_total)}</div>
            </div>
          </div>
        </div>
      )}

      {/* DRE Gerencial + Top Categorias */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div className="zwei-card p-5">
          <h2 className="mb-4 font-semibold">DRE Gerencial Simplificada ({competenceMonth})</h2>
          {!data || Object.keys(data.dre_groups).length === 0 ? (
            <p className="text-sm text-zwei-muted">Sem lançamentos consolidados neste mês.</p>
          ) : (
            <div className="space-y-2 text-sm">
              {Object.entries(data.dre_groups).map(([grp, val]) => (
                <div
                  key={grp}
                  className="flex items-center justify-between rounded-lg bg-zwei-surfaceAlt px-3.5 py-2.5"
                >
                  <span>{grp}</span>
                  <span className={`font-semibold ${val >= 0 ? 'text-zwei-income' : 'text-zwei-expense'}`}>
                    {formatBRL(val)}
                  </span>
                </div>
              ))}
              <div className="mt-2 flex items-center justify-between rounded-lg border border-zwei-primary/40 bg-cyan-500/10 px-3.5 py-3 font-bold">
                <span>RESULTADO OPERACIONAL</span>
                <span className="text-zwei-primary">{formatBRL(data.net_result)}</span>
              </div>
            </div>
          )}
        </div>

        <div className="zwei-card p-5">
          <h2 className="mb-4 font-semibold">Distribuição por Categoria</h2>
          {!data || data.by_category.length === 0 ? (
            <p className="text-sm text-zwei-muted">Nenhuma movimentação classificada ainda.</p>
          ) : (
            <div className="space-y-3">
              {data.by_category.slice(0, 8).map((c) => {
                const maxVal = Math.max(...data.by_category.map((x) => x.total), 1);
                const pct = Math.min(100, Math.round((c.total / maxVal) * 100));
                return (
                  <div key={`${c.category_name}-${c.type}`} className="space-y-1 text-xs">
                    <div className="flex justify-between">
                      <span className="font-medium">
                        {c.category_name} <span className="text-zwei-muted">({c.count}x)</span>
                      </span>
                      <span className="font-semibold">{formatBRL(c.total)}</span>
                    </div>
                    <div className="h-2 overflow-hidden rounded-full bg-zwei-surfaceAlt">
                      <div
                        className={`h-full rounded-full ${c.type === 'income' ? 'bg-zwei-income' : 'bg-zwei-primary'}`}
                        style={{ width: `${pct}%` }}
                      />
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      </div>

      {/* Termômetro da Carteira */}
      {data && data.portfolio_thermometer.length > 0 && (
        <div className="zwei-card p-5">
          <h2 className="mb-3 font-semibold">Termômetro de Fechamento da Carteira ({competenceMonth})</h2>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {data.portfolio_thermometer.map((item) => (
              <button
                key={item.client_id}
                onClick={() => onSelectClient(item.client_id)}
                className="rounded-lg border border-zwei-border bg-zwei-surfaceAlt p-3.5 text-left transition hover:border-zwei-primary"
              >
                <div className="flex items-center justify-between">
                  <span className="font-semibold">
                    {item.is_locked ? '🔒 ' : ''}
                    {item.client_name}
                  </span>
                  <span className="text-xs font-bold text-zwei-primary">{item.reconciliation_rate}%</span>
                </div>
                <div className="mt-1 text-xs text-zwei-muted">
                  {item.transactions_count} lançamentos • {item.pending_count} pendência(s)
                </div>
              </button>
            ))}
          </div>
        </div>
      )}
    </div>
  );
};
