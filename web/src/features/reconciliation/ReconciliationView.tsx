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
} from 'lucide-react';
import {
  api,
  type Client,
  type ErpPushResponse,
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

  // Seleção para agrupamento manual N:1
  const [selectedBankTxId, setSelectedBankTxId] = useState<string>('');
  const [selectedErpIds, setSelectedErpIds] = useState<string[]>([]);

  useEffect(() => {
    if (!client) return;
    loadSummary();
  }, [client?.id, competenceMonth]);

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
      onToast(`Recalculado: ${res.matched_count} conciliado(s), ${res.divergent_count} divergente(s), ${res.orphan_count} órfão(s).`);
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

  async function handleApproveMatched() {
    if (!client) return;
    setBusy(true);
    try {
      const res = await api.approveAllMatched(client.id, competenceMonth);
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

  if (!client) {
    return (
      <div className="zwei-card p-8 text-center text-zwei-muted">
        Selecione uma empresa-cliente para abrir a Mesa de Conciliação & Hub ERP.
      </div>
    );
  }

  const visibleItems = (summary?.items ?? []).filter((it) => (tab === 'all' ? true : it.status === tab));
  const locked = Boolean(summary?.is_month_locked);

  return (
    <div className="space-y-6">
      {/* Cabeçalho com os 2 Botões Unificados */}
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2">
            <h1 className="text-2xl font-bold tracking-tight">Mesa de Conciliação & Hub ERP</h1>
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
            <Settings2 className="h-4 w-4 text-zwei-primary" /> Conexão ERP & De/Para
          </button>
          <button
            onClick={handleSyncAndReconcile}
            disabled={busy || locked}
            className="zwei-btn-primary inline-flex items-center gap-2"
          >
            <RefreshCw className={`h-4 w-4 ${busy ? 'animate-spin' : ''}`} />
            Atualizar do ERP & Conciliar
          </button>
          <button
            onClick={handleOpenPushPreview}
            disabled={busy || locked}
            className="inline-flex items-center gap-2 rounded-lg bg-emerald-500 px-4 py-2 text-sm font-semibold text-slate-950 transition hover:bg-emerald-400 disabled:opacity-50"
          >
            <Send className="h-4 w-4" />
            Enviar Aprovados ao ERP
          </button>
        </div>
      </div>

      {/* Controles de Conector + Tolerância + Recálculo Local */}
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
            onClick={handleReconcileOnly}
            disabled={busy || locked}
            className="zwei-btn-secondary text-xs"
          >
            Só Rebater Localmente
          </button>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {(selectedBankTxId || selectedErpIds.length > 0) && (
            <button
              onClick={handleGroupNTo1}
              disabled={!selectedBankTxId || selectedErpIds.length === 0 || busy || locked}
              className="zwei-btn-primary inline-flex items-center gap-1.5 text-xs"
            >
              <Layers className="h-3.5 w-3.5" /> Vincular N:1 ({selectedErpIds.length} título(s))
            </button>
          )}
          <button
            onClick={handleApproveMatched}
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

      {/* Tabela do Semáforo */}
      <div className="zwei-card overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-zwei-surfaceAlt text-xs uppercase text-zwei-muted">
              <tr>
                <th className="px-4 py-3">Status</th>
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
                    Nenhum item nesta fila. Clique em <strong>Atualizar do ERP & Conciliar</strong> acima.
                  </td>
                </tr>
              ) : (
                visibleItems.map((it) => (
                  <tr key={it.id} className="hover:bg-zwei-surfaceAlt/40">
                    <td className="px-4 py-3">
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
                      {it.group_key && (
                        <div className="mt-1 text-[10px] font-mono text-zwei-primary">{it.group_key}</div>
                      )}
                    </td>
                    <td className="px-4 py-3 text-xs">
                      {it.bank_transaction ? (
                        <label className="flex cursor-pointer items-start gap-2">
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
                        <label className="flex cursor-pointer items-start gap-2">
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
                      <div className="inline-flex flex-col items-end gap-1">
                        <button
                          onClick={() => handleToggleApprove(it.id, it.approved)}
                          disabled={locked}
                          className={`rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                            it.approved
                              ? 'bg-emerald-500/20 text-emerald-300'
                              : 'border border-zwei-border bg-zwei-surfaceAlt text-zwei-text hover:border-zwei-primary'
                          }`}
                        >
                          {it.approved ? '✓ Aprovado' : 'Aprovar'}
                        </button>
                        {it.synced_to_erp && (
                          <span className="text-[10px] font-semibold text-cyan-400">✓ Enviado ao ERP</span>
                        )}
                      </div>
                    </td>
                  </tr>
                ))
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
            <button onClick={handleCopyWhatsapp} className="zwei-btn-primary inline-flex items-center gap-1.5 text-xs">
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
