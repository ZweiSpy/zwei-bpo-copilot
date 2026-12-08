import React from 'react';
import { X, Send, CheckCircle2, AlertCircle } from 'lucide-react';
import type { ErpPushResponse } from '../../shared/api';
import { formatBRL, formatDateBR } from '../../shared/format';

interface Props {
  preview: ErpPushResponse;
  busy: boolean;
  onConfirmExecute: () => void;
  onClose: () => void;
}

export const ErpPushPreviewModal: React.FC<Props> = ({
  preview,
  busy,
  onConfirmExecute,
  onClose,
}) => {
  const readyTotal = preview.settle_ready_count + preview.create_ready_count;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4 backdrop-blur-sm">
      <div className="zwei-card max-h-[88vh] w-full max-w-3xl overflow-y-auto p-6">
        <div className="flex items-center justify-between border-b border-zwei-border pb-4">
          <div>
            <h2 className="text-lg font-bold text-zwei-primary">
              Revisão Obrigatória Antes de Enviar ao ERP ({preview.provider.toUpperCase()})
            </h2>
            <p className="text-xs text-zwei-muted">{preview.message}</p>
          </div>
          <button onClick={onClose} className="rounded-lg p-1.5 hover:bg-zwei-surfaceAlt">
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="mt-4 grid grid-cols-3 gap-3 text-center text-xs">
          <div className="rounded-lg bg-emerald-500/10 p-3">
            <div className="text-lg font-bold text-emerald-400">{preview.settle_ready_count}</div>
            <div className="text-zwei-muted">Baixas de Títulos</div>
          </div>
          <div className="rounded-lg bg-cyan-500/10 p-3">
            <div className="text-lg font-bold text-zwei-primary">{preview.create_ready_count}</div>
            <div className="text-zwei-muted">Novos Lançamentos</div>
          </div>
          <div className="rounded-lg bg-slate-500/10 p-3">
            <div className="text-lg font-bold text-slate-300">{preview.skipped_count}</div>
            <div className="text-zwei-muted">Ignorados / Já Enviados</div>
          </div>
        </div>

        <div className="mt-4 max-h-72 space-y-2 overflow-y-auto pr-1 text-xs">
          {preview.items.length === 0 ? (
            <div className="rounded-lg bg-zwei-surfaceAlt p-6 text-center text-zwei-muted">
              Nenhum item aprovado encontrado nesta competência. Aprove os itens na Mesa de Conciliação primeiro.
            </div>
          ) : (
            preview.items.map((it) => (
              <div
                key={it.match_id}
                className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-zwei-border bg-zwei-surfaceAlt px-3.5 py-2.5"
              >
                <div className="flex items-start gap-2">
                  {it.ready ? (
                    <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-400" />
                  ) : (
                    <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-amber-400" />
                  )}
                  <div>
                    <div className="font-semibold">{it.description}</div>
                    <div className="text-zwei-muted">
                      {formatDateBR(it.date)} • {it.reason}
                      {it.fee_or_diff !== 0 && ` • Ajuste/Taxa: ${formatBRL(it.fee_or_diff)}`}
                    </div>
                  </div>
                </div>
                <div className="font-bold text-zwei-primary">{formatBRL(it.amount)}</div>
              </div>
            ))
          )}
        </div>

        <div className="mt-6 flex items-center justify-end gap-3 border-t border-zwei-border pt-4">
          <button onClick={onClose} className="zwei-btn-secondary">
            Cancelar
          </button>
          <button
            onClick={onConfirmExecute}
            disabled={busy || readyTotal === 0}
            className="zwei-btn-primary inline-flex items-center gap-2"
          >
            <Send className="h-4 w-4" />
            {busy ? 'Enviando ao ERP...' : `Confirmar e Enviar (${readyTotal} operação(ões))`}
          </button>
        </div>
      </div>
    </div>
  );
};
