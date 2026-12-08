import React, { useEffect, useState } from 'react';
import {
  CheckCircle2,
  AlertTriangle,
  XCircle,
  RefreshCw,
  Copy,
  CheckCheck,
  Send,
  Settings2,
  Lock,
  Layers,
  Zap,
  Keyboard,
} from 'lucide-react';
import {
  api,
  type Client,
  type ErpPushResponse,
  type ReconciliationItem,
  type ReconciliationSummary,
} from '../../shared/api';
import { formatBRL, formatDateBR } from '../../shared/format';
import { ErpConnectionModal } from '../erp/ErpConnectionModal';
import { ErpPushPreviewModal } from '../erp/ErpPushPreviewModal';

interface Props {
  client: Client | null;
  competenceMonth: string;
  redirectUri: string;
  onToast: (msg: string) => void;
}

export const ReconciliationView: React.FC<Props> = ({
  client,
  competenceMonth,
  redirectUri,
  onToast,
}) => {
  const [summary, setSummary] = useState<ReconciliationSummary | null>(null);
  const [tab, setTab] = useState<'all' | 'matched' | 'divergent' | 'orphan'>('all');
  const [toleranceAmount, setToleranceAmount] = useState('0.05');
  const [toleranceDays, setToleranceDays] = useState('2');
  const [provider, setProvider] = useState<'auto' | 'olist' | 'vhsys' | 'demo'>('auto');
  const [busy, setBusy] = useState(false);

  const [showConnModal, setShowConnModal] = useState(false);
  const [pushPreview, setPushPreview] = useState<ErpPushResponse | null>(null);

  // Seleção para agrupamento manual N:1 + cursor do Modo Turbo
  const [selectedBankTxId, setSelectedBankTxId] = useState<string>('');
  const [selectedErpIds, setSelectedErpIds] = useState<string[]>([]);
  const [focusedIndex, setFocusedIndex] = useState<number>(0);

  useEffect(() => {
    if (!client) return;
    void loadSummary();
  }, [client?.id, competenceMonth]);

  useEffect(() => {
    setFocusedIndex(0);
  }, [tab, client?.id, competenceMonth]);

  async function loadSummary() {
    if (!client) return;
    try {
      const res = await api.getReconciliation(client.id, competenceMonth);
      setSummary(res);
    } catch {
      // ignore
    }
  }

  async function handleSyncAndReconcile() {
    if (!client) return;
    setBusy(true);
    try {
      const res = await api.syncAndReconcileErp(client.id, {
        provider,
        competence_month: competenceMonth,
        dry_run: false,
        auto_reconcile: true,
        tolerance_amount: Number(toleranceAmount.replace(',', '.')) || 0.05,
        tolerance_days: Number(toleranceDays) || 2,
      });
      await loadSummary();
      onToast(res.message);
    } catch (err) {
      onToast(err instanceof Error ? err.message : 'Erro ao atualizar do ERP e conciliar.');
    } finally {
      setBusy(false);
    }
  }

  async function handleReconcileOnly() {
    if (!client) return;
    setBusy(true);
    try {
      const res = await api.runReconciliation(client.id, {
        competence_month: competenceMonth,
        tolerance_amount: Number(toleranceAmount.replace(',', '.')) || 0.05,
        tolerance_days: Number(toleranceDays) || 2,
        receipt_required_min_amount: 250,
      });
      setSummary(res);
      onToast(
        `Recalculado: ${res.matched_count} conciliado(s), ${res.divergent_count} divergente(s), ${res.orphan_count} órfão(s).`,
      );
    } catch (err) {
      onToast(err instanceof Error ? err.message : 'Erro ao conciliar.');
    } finally {
      setBusy(false);
    }
  }

  async function handleOpenPushPreview() {
    if (!client) return;
    setBusy(true);
    try {
      const prev = await api.pushToErp(client.id, {
        provider,
        competence_month: competenceMonth,
        dry_run: true,
        allow_create_missing_entries: true,
      });
      setPushPreview(prev);
    } catch (err) {
      onToast(err instanceof Error ? err.message : 'Erro ao preparar prévia de envio ao ERP.');
    } finally {
      setBusy(false);
    }
  }

  async function handleConfirmPushExecute() {
    if (!client) return;
    setBusy(true);
    try {
      const exec = await api.pushToErp(client.id, {
        provider,
        competence_month: competenceMonth,
        dry_run: false,
        allow_create_missing_entries: true,
      });
      setPushPreview(null);
      await loadSummary();
      onToast(exec.message);
    } catch (err) {
      onToast(err instanceof Error ? err.message : 'Erro ao enviar para o ERP.');
    } finally {
      setBusy(false);
    }
  }

  async function handleApproveHighConfidence() {
    if (!client) return;
    setBusy(true);
    try {
      const res = await api.approveAllMatched(client.id, competenceMonth, 0.95);
      await loadSummary();
      onToast(`Modo Turbo: ${res.approved_now} item(ns) com confiança ≥ 95% aprovado(s)!`);
    } catch (err) {
      onToast(err instanceof Error ? err.message : 'Erro ao aprovar itens ≥ 95%.');
    } finally {
      setBusy(false);
    }
  }

  async function handleApproveMatched() {
    if (!client) return;
    setBusy(true);
    try {
      const res = await api.approveAllMatched(client.id, competenceMonth, 0);
      await loadSummary();
      onToast(`${res.approved_now} item(ns) conciliado(s) aprovado(s) em lote!`);
    } catch (err) {
      onToast(err instanceof Error ? err.message : 'Erro ao aprovar em lote.');
    } finally {
      setBusy(false);
    }
  }

  async function handleToggleApprove(id: string, approved: boolean) {
    try {
      await api.updateReconciliationItem(id, { approved: !approved });
      await loadSummary();
    } catch (err) {
      onToast(err instanceof Error ? err.message : 'Erro ao atualizar aprovação.');
    }
  }

  async function handleRejectItem(item: ReconciliationItem) {
    try {
      const reviewNote = item.notes.includes('[Revisão]')
        ? item.notes
        : `[Revisão] ${item.notes}`.trim();
      await api.updateReconciliationItem(item.id, {
        approved: false,
        status: item.status === 'matched' ? 'divergent' : item.status,
        notes: reviewNote,
      });
      await loadSummary();
      onToast('Item desmarcado e enviado para revisão.');
    } catch (err) {
      onToast(err instanceof Error ? err.message : 'Erro ao marcar item para revisão.');
    }
  }

  async function handleGroupNTo1() {
    if (!client || !selectedBankTxId || selectedErpIds.length === 0) return;
    setBusy(true);
    try {
      const res = await api.groupMatchNTo1(client.id, {
        competence_month: competenceMonth,
        bank_transaction_id: selectedBankTxId,
        erp_entry_ids: selectedErpIds,
      });
      setSelectedBankTxId('');
      setSelectedErpIds([]);
      setSummary(res);
      onToast('Agrupamento N:1 criado e aprovado!');
    } catch (err) {
      onToast(err instanceof Error ? err.message : 'Erro ao agrupar itens.');
    } finally {
      setBusy(false);
    }
  }

  async function handleCopyWhatsapp() {
    if (!summary) return;
    try {
      await navigator.clipboard.writeText(summary.pendency_whatsapp_text);
      onToast('Lista de pendências copiada para o WhatsApp!');
    } catch {
      onToast('Selecione o texto abaixo para copiar.');
    }
  }

  const visibleItems = (summary?.items ?? []).filter((it) => (tab === 'all' ? true : it.status === tab));
  const locked = Boolean(summary?.is_month_locked);
  const clampedFocus =
    visibleItems.length === 0 ? -1 : Math.min(Math.max(0, focusedIndex), visibleItems.length - 1);

  const highConfidencePendingCount = (summary?.items ?? []).filter(
    (it) => it.status === 'matched' && !it.approved && it.confidence >= 0.95,
  ).length;

  // Modo Turbo: Atalhos de Teclado (↑/↓ ou J/K navegar, A aprovar, R rejeitar/revisar, G agrupar N:1)
  useEffect(() => {
    function onKeyDown(e: KeyboardEvent) {
      if (showConnModal || pushPreview || busy) return;
      if (e.ctrlKey || e.metaKey || e.altKey) return;
      const target = e.target as HTMLElement | null;
      if (target) {
        const tag = target.tagName.toLowerCase();
        if (tag === 'input' || tag === 'textarea' || tag === 'select' || target.isContentEditable) {
          return;
        }
      }
      if (visibleItems.length === 0) return;

      const key = e.key.toLowerCase();
      if (e.key === 'ArrowDown' || key === 'j') {
        e.preventDefault();
        setFocusedIndex((idx) => Math.min(visibleItems.length - 1, Math.max(0, idx) + 1));
      } else if (e.key === 'ArrowUp' || key === 'k') {
        e.preventDefault();
        setFocusedIndex((idx) => Math.max(0, idx - 1));
      } else if (key === 'a' && !locked) {
        e.preventDefault();
        const item = visibleItems[clampedFocus];
        if (item) void handleToggleApprove(item.id, item.approved);
      } else if (key === 'r' && !locked) {
        e.preventDefault();
        const item = visibleItems[clampedFocus];
        if (item) void handleRejectItem(item);
      } else if (key === 'g' && !locked) {
        e.preventDefault();
        if (selectedBankTxId && selectedErpIds.length > 0) {
          void handleGroupNTo1();
          return;
        }
        const item = visibleItems[clampedFocus];
        if (!item) return;
        if (item.bank_transaction && !selectedBankTxId) {
          setSelectedBankTxId(item.bank_transaction.id);
          onToast('Movimento bancário marcado para N:1. Selecione os títulos ERP e pressione G para vincular.');
        } else if (item.erp_entry) {
          const erpId = item.erp_entry.id;
          setSelectedErpIds((prev) =>
            prev.includes(erpId) ? prev.filter((x) => x !== erpId) : [...prev, erpId],
          );
        }
      }
    }

    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  });

  if (!client) {
    return (
      <div className="zwei-card p-8 text-center text-zwei-muted">
        Selecione uma empresa-cliente para abrir a Mesa de Conciliação &amp; Hub ERP.
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Cabeçalho com os 2 Botões Unificados */}
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2">
            <h1 className="text-2xl font-bold tracking-tight">Mesa de Conciliação &amp; Hub ERP</h1>
            {locked && (
              <span className="inline-flex items-center gap-1 rounded-full bg-amber-500/20 px-2.5 py-0.5 text-xs font-semibold text-amber-300">
                <Lock className="h-3.5 w-3.5" /> Competência Fechada
              </span>
            )}
          </div>
          <p className="text-sm text-zwei-muted">
            Puxe do ERP (Olist OAuth 2.0 / VHSYS API), bata contra o OFX/CSV/XLSX do banco e envie os aprovados de volta ao ERP.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            onClick={() => setShowConnModal(true)}
            className="zwei-btn-secondary inline-flex items-center gap-1.5 text-xs"
          >
            <Settings2 className="h-4 w-4 text-zwei-primary" /> Conexão ERP &amp; De/Para
          </button>
          <button
            onClick={() => void handleSyncAndReconcile()}
            disabled={busy || locked}
            className="zwei-btn-primary inline-flex items-center gap-2"
          >
            <RefreshCw className={`h-4 w-4 ${busy ? 'animate-spin' : ''}`} />
            Atualizar do ERP &amp; Conciliar
          </button>
          <button
            onClick={() => void handleOpenPushPreview()}
            disabled={busy || locked}
            className="inline-flex items-center gap-2 rounded-lg bg-emerald-500 px-4 py-2 text-sm font-semibold text-slate-950 transition hover:bg-emerald-400 disabled:opacity-50"
          >
            <Send className="h-4 w-4" />
            Enviar Aprovados ao ERP
          </button>
        </div>
      </div>

      {/* Controles de Conector + Tolerância + Modo Turbo */}
      <div className="zwei-card flex flex-wrap items-end justify-between gap-4 p-4">
        <div className="flex flex-wrap items-end gap-3">
          <div>
            <label className="text-xs text-zwei-muted">Origem ERP</label>
            <select
              className="zwei-input mt-1 block text-xs"
              value={provider}
              onChange={(e) => setProvider(e.target.value as 'auto' | 'olist' | 'vhsys' | 'demo')}
            >
              <option value="auto">Automático ({client.erp_type.toUpperCase()} ou Demo)</option>
              <option value="olist">Olist ERP (API v3)</option>
              <option value="vhsys">VHSYS (API v2)</option>
              <option value="demo">Demo Sintético (Teste)</option>
            </select>
          </div>
          <div>
            <label className="text-xs text-zwei-muted">Tolerância Valor (R$)</label>
            <input
              className="zwei-input mt-1 block w-28 text-xs"
              value={toleranceAmount}
              onChange={(e) => setToleranceAmount(e.target.value)}
            />
          </div>
          <div>
            <label className="text-xs text-zwei-muted">Janela Dias (±)</label>
            <input
              className="zwei-input mt-1 block w-24 text-xs"
              value={toleranceDays}
              onChange={(e) => setToleranceDays(e.target.value)}
            />
          </div>
          <button
            onClick={() => void handleReconcileOnly()}
            disabled={busy || locked}
            className="zwei-btn-secondary text-xs"
          >
            Só Rebater Localmente
          </button>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {(selectedBankTxId || selectedErpIds.length > 0) && (
            <button
              onClick={() => void handleGroupNTo1()}
              disabled={!selectedBankTxId || selectedErpIds.length === 0 || busy || locked}
              className="zwei-btn-primary inline-flex items-center gap-1.5 text-xs"
            >
              <Layers className="h-3.5 w-3.5" /> Vincular N:1 ({selectedErpIds.length} título(s))
            </button>
          )}
          <button
            onClick={() => void handleApproveHighConfidence()}
            disabled={busy || locked || highConfidencePendingCount === 0}
            className="inline-flex items-center gap-1.5 rounded-lg border border-cyan-400/40 bg-cyan-500/15 px-3 py-2 text-xs font-semibold text-zwei-primary transition hover:bg-cyan-500/25 disabled:opacity-45"
            title="Aprova em 1 clique todos os itens conciliados com confiança ≥ 95%"
          >
            <Zap className="h-3.5 w-3.5" />
            Aprovar Todos ≥ 95% ({highConfidencePendingCount})
          </button>
          <button
            onClick={() => void handleApproveMatched()}
            disabled={busy || locked || !summary || summary.matched_count === 0}
            className="zwei-btn-secondary inline-flex items-center gap-1.5 text-xs"
          >
            <CheckCheck className="h-4 w-4 text-emerald-400" />
            Aprovar Todos Conciliados
          </button>
        </div>
      </div>

      {/* Cards Semáforo */}
      <div className="grid grid-cols-2 gap-4 sm:grid-cols-5">
        <button
          onClick={() => setTab('all')}
          className={`zwei-card p-4 text-left transition ${tab === 'all' ? 'ring-2 ring-zwei-primary' : ''}`}
        >
          <div className="text-xs text-zwei-muted">Taxa Conciliação</div>
          <div className="mt-1 text-2xl font-bold text-zwei-primary">
            {summary ? `${summary.reconciliation_rate.toFixed(1)}%` : '0.0%'}
          </div>
        </button>
        <button
          onClick={() => setTab('matched')}
          className={`zwei-card p-4 text-left transition ${tab === 'matched' ? 'ring-2 ring-emerald-400' : ''}`}
        >
          <div className="flex items-center gap-1.5 text-xs text-emerald-400">
            <CheckCircle2 className="h-4 w-4" /> Conciliados
          </div>
          <div className="mt-1 text-2xl font-bold">{summary?.matched_count ?? 0}</div>
        </button>
        <button
          onClick={() => setTab('divergent')}
          className={`zwei-card p-4 text-left transition ${tab === 'divergent' ? 'ring-2 ring-amber-400' : ''}`}
        >
          <div className="flex items-center gap-1.5 text-xs text-amber-400">
            <AlertTriangle className="h-4 w-4" /> Divergentes
          </div>
          <div className="mt-1 text-2xl font-bold">{summary?.divergent_count ?? 0}</div>
        </button>
        <button
          onClick={() => setTab('orphan')}
          className={`zwei-card p-4 text-left transition ${tab === 'orphan' ? 'ring-2 ring-rose-400' : ''}`}
        >
          <div className="flex items-center gap-1.5 text-xs text-rose-400">
            <XCircle className="h-4 w-4" /> Órfãos
          </div>
          <div className="mt-1 text-2xl font-bold">{summary?.orphan_count ?? 0}</div>
        </button>
        <div className="zwei-card p-4 text-left">
          <div className="text-xs text-zwei-muted">Sincronizados ERP</div>
          <div className="mt-1 text-2xl font-bold text-emerald-300">{summary?.synced_count ?? 0}</div>
        </div>
      </div>

      {/* Barra de Atalhos do Modo Turbo */}
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-zwei-border bg-zwei-surface px-4 py-2.5 text-xs text-zwei-muted">
        <div className="flex items-center gap-2 font-medium text-zwei-primary">
          <Keyboard className="h-4 w-4" />
          <span>Modo Turbo de Mesa Ativo</span>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <span>
            <kbd className="rounded border border-zwei-border bg-zwei-surfaceAlt px-1.5 py-0.5 font-mono text-[11px] text-zwei-text">
              ↑/↓
            </kbd>{' '}
            ou{' '}
            <kbd className="rounded border border-zwei-border bg-zwei-surfaceAlt px-1.5 py-0.5 font-mono text-[11px] text-zwei-text">
              J/K
            </kbd>{' '}
            navegar
          </span>
          <span>
            <kbd className="rounded border border-zwei-border bg-zwei-surfaceAlt px-1.5 py-0.5 font-mono text-[11px] text-emerald-300">
              A
            </kbd>{' '}
            aprovar
          </span>
          <span>
            <kbd className="rounded border border-zwei-border bg-zwei-surfaceAlt px-1.5 py-0.5 font-mono text-[11px] text-amber-300">
              R
            </kbd>{' '}
            revisão
          </span>
          <span>
            <kbd className="rounded border border-zwei-border bg-zwei-surfaceAlt px-1.5 py-0.5 font-mono text-[11px] text-cyan-300">
              G
            </kbd>{' '}
            agrupar N:1
          </span>
        </div>
      </div>

      {/* Tabela do Semáforo */}
      <div className="zwei-card overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-zwei-surfaceAlt text-xs uppercase text-zwei-muted">
              <tr>
                <th className="px-4 py-3">Status &amp; Confiança</th>
                <th className="px-4 py-3">Extrato Bancário (1)</th>
                <th className="px-4 py-3">Contraparte ERP (N)</th>
                <th className="px-4 py-3">Documento / Nota</th>
                <th className="px-4 py-3">Diagnóstico</th>
                <th className="px-4 py-3 text-right">Auditoria / ERP</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-zwei-border">
              {visibleItems.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-4 py-8 text-center text-zwei-muted">
                    Nenhum item nesta fila. Clique em <strong>Atualizar do ERP &amp; Conciliar</strong> acima.
                  </td>
                </tr>
              ) : (
                visibleItems.map((it, idx) => {
                  const isFocused = idx === clampedFocus;
                  const pct = Math.round((it.confidence || 0) * 100);
                  return (
                    <tr
                      key={it.id}
                      onClick={() => setFocusedIndex(idx)}
                      className={`cursor-pointer transition ${
                        isFocused
                          ? 'bg-cyan-500/10 ring-1 ring-inset ring-cyan-400/40'
                          : 'hover:bg-zwei-surfaceAlt/40'
                      }`}
                    >
                      <td className="px-4 py-3">
                        <div className="flex flex-wrap items-center gap-1.5">
                          <span
                            className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-semibold ${
                              it.status === 'matched'
                                ? 'bg-emerald-500/15 text-emerald-400'
                                : it.status === 'divergent'
                                  ? 'bg-amber-500/15 text-amber-300'
                                  : 'bg-rose-500/15 text-rose-400'
                            }`}
                          >
                            {it.status === 'matched'
                              ? 'Conciliado'
                              : it.status === 'divergent'
                                ? 'Divergente'
                                : 'Órfão'}
                          </span>
                          {pct > 0 && (
                            <span
                              className={`rounded px-1.5 py-0.5 text-[11px] font-mono ${
                                pct >= 95
                                  ? 'bg-cyan-500/15 text-cyan-300'
                                  : 'bg-zwei-surfaceAlt text-zwei-muted'
                              }`}
                            >
                              {pct}%
                            </span>
                          )}
                        </div>
                        {it.group_key && (
                          <div className="mt-1 text-[10px] font-mono text-zwei-primary">{it.group_key}</div>
                        )}
                      </td>
                      <td className="px-4 py-3 text-xs">
                        {it.bank_transaction ? (
                          <label
                            className="flex cursor-pointer items-start gap-2"
                            onClick={(e) => e.stopPropagation()}
                          >
                            <input
                              type="radio"
                              name="n1_bank"
                              checked={selectedBankTxId === it.bank_transaction.id}
                              onChange={() =>
                                setSelectedBankTxId(
                                  selectedBankTxId === it.bank_transaction!.id ? '' : it.bank_transaction!.id,
                                )
                              }
                              className="mt-0.5 accent-cyan-400"
                              title="Selecionar movimento bancário para agrupamento N:1"
                            />
                            <div>
                              <div className="font-semibold">{it.bank_transaction.clean_description}</div>
                              <div className="text-zwei-muted">
                                {formatDateBR(it.bank_transaction.date)} •{' '}
                                <span
                                  className={
                                    it.bank_transaction.direction === 'credit'
                                      ? 'text-zwei-income'
                                      : 'text-zwei-expense'
                                  }
                                >
                                  {formatBRL(it.bank_transaction.amount)}
                                </span>
                              </div>
                            </div>
                          </label>
                        ) : (
                          <span className="text-zwei-muted">— Sem registro bancário</span>
                        )}
                      </td>
                      <td className="px-4 py-3 text-xs">
                        {it.erp_entry ? (
                          <label
                            className="flex cursor-pointer items-start gap-2"
                            onClick={(e) => e.stopPropagation()}
                          >
                            <input
                              type="checkbox"
                              checked={selectedErpIds.includes(it.erp_entry.id)}
                              onChange={(e) => {
                                const id = it.erp_entry!.id;
                                setSelectedErpIds((prev) =>
                                  e.target.checked ? [...prev, id] : prev.filter((x) => x !== id),
                                );
                              }}
                              className="mt-0.5 accent-cyan-400"
                              title="Marcar título ERP para agrupamento N:1"
                            />
                            <div>
                              <div className="font-semibold">{it.erp_entry.counterparty}</div>
                              <div className="text-zwei-muted">
                                {formatDateBR(it.erp_entry.payment_date || it.erp_entry.due_date)} •{' '}
                                {formatBRL(it.erp_entry.amount)} ({it.erp_entry.status})
                              </div>
                            </div>
                          </label>
                        ) : (
                          <span className="text-zwei-muted">— Sem título no ERP</span>
                        )}
                      </td>
                      <td className="px-4 py-3 text-xs">
                        {it.document ? (
                          <span className="rounded bg-cyan-500/10 px-2 py-1 text-zwei-primary">
                            {it.document.filename}
                          </span>
                        ) : (
                          <span className="text-zwei-muted">—</span>
                        )}
                      </td>
                      <td className="max-w-xs px-4 py-3 text-xs text-zwei-muted">{it.notes}</td>
                      <td className="px-4 py-3 text-right">
                        <div
                          className="inline-flex flex-col items-end gap-1"
                          onClick={(e) => e.stopPropagation()}
                        >
                          <div className="inline-flex items-center gap-1.5">
                            <button
                              onClick={() => void handleToggleApprove(it.id, it.approved)}
                              disabled={locked}
                              className={`rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                                it.approved
                                  ? 'bg-emerald-500/20 text-emerald-300'
                                  : 'border border-zwei-border bg-zwei-surfaceAlt text-zwei-text hover:border-zwei-primary'
                              }`}
                            >
                              {it.approved ? '✓ Aprovado' : 'Aprovar'}
                            </button>
                            {!locked && (
                              <button
                                onClick={() => void handleRejectItem(it)}
                                title="Enviar para revisão (Tecla R)"
                                className="rounded-lg border border-zwei-border bg-zwei-surfaceAlt px-2 py-1.5 text-xs text-amber-300 hover:border-amber-400/50"
                              >
                                Revisar
                              </button>
                            )}
                          </div>
                          {it.synced_to_erp && (
                            <span className="text-[10px] font-semibold text-cyan-400">✓ Enviado ao ERP</span>
                          )}
                        </div>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Lista de Pendências WhatsApp */}
      {summary && (
        <div className="zwei-card space-y-3 p-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="font-semibold">Lista de Pendências Pronta para WhatsApp</h2>
            <button
              onClick={() => void handleCopyWhatsapp()}
              className="zwei-btn-primary inline-flex items-center gap-1.5 text-xs"
            >
              <Copy className="h-3.5 w-3.5" /> Copiar Mensagem
            </button>
          </div>
          <pre className="whitespace-pre-wrap rounded-lg bg-zwei-bg p-4 text-xs text-zwei-muted">
            {summary.pendency_whatsapp_text}
          </pre>
        </div>
      )}

      {showConnModal && (
        <ErpConnectionModal
          client={client}
          redirectUri={redirectUri}
          onClose={() => setShowConnModal(false)}
          onToast={onToast}
        />
      )}

      {pushPreview && (
        <ErpPushPreviewModal
          preview={pushPreview}
          busy={busy}
          onConfirmExecute={handleConfirmPushExecute}
          onClose={() => setPushPreview(null)}
        />
      )}
    </div>
  );
};
