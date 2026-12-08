import React, { useEffect, useState } from 'react';
import { Brain, Trash2, Filter } from 'lucide-react';
import {
  api,
  type BankTransaction,
  type Category,
  type CategoryRule,
  type Client,
} from '../../shared/api';
import { confidenceLabel, formatBRL, formatDateBR } from '../../shared/format';

interface Props {
  client: Client | null;
  competenceMonth: string;
  onToast: (msg: string) => void;
}

export const TransactionsView: React.FC<Props> = ({ client, competenceMonth, onToast }) => {
  const [txs, setTxs] = useState<BankTransaction[]>([]);
  const [categories, setCategories] = useState<Category[]>([]);
  const [rules, setRules] = useState<CategoryRule[]>([]);
  const [unclassifiedOnly, setUnclassifiedOnly] = useState(false);
  const [showRaw, setShowRaw] = useState(false);
  const [memorize, setMemorize] = useState(true);

  useEffect(() => {
    if (!client) return;
    loadAll();
  }, [client?.id, competenceMonth, unclassifiedOnly]);

  async function loadAll() {
    if (!client) return;
    try {
      const [tList, cList, rList] = await Promise.all([
        api.listTransactions(client.id, competenceMonth, unclassifiedOnly),
        api.listCategories(client.id),
        api.listCategoryRules(client.id),
      ]);
      setTxs(tList);
      setCategories(cList);
      setRules(rList);
    } catch (err) {
      onToast(err instanceof Error ? err.message : 'Erro ao carregar lançamentos.');
    }
  }

  async function handleCategoryChange(tx: BankTransaction, categoryId: string) {
    try {
      const res = await api.updateTransactionCategory(tx.id, {
        category_id: categoryId || null,
        memorize_rule: memorize,
        apply_retroactive: memorize,
      });
      await loadAll();
      if (res.rule_saved) {
        onToast(
          `Categoria aplicada e regra "${tx.merchant_pattern}" memorizada (${res.retroactive_updated} lançamento(s) atualizados)!`,
        );
      } else {
        onToast('Categoria atualizada.');
      }
    } catch (err) {
      onToast(err instanceof Error ? err.message : 'Erro ao atualizar categoria.');
    }
  }

  async function handleDeleteRule(ruleId: string) {
    try {
      await api.deleteCategoryRule(ruleId);
      await loadAll();
      onToast('Regra removida da memória do cliente.');
    } catch (err) {
      onToast(err instanceof Error ? err.message : 'Erro ao remover regra.');
    }
  }

  if (!client) {
    return (
      <div className="zwei-card p-8 text-center text-zwei-muted">
        Selecione uma empresa-cliente para revisar lançamentos e regras de categorização.
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Lançamentos & Cérebro de Categorias</h1>
          <p className="text-sm text-zwei-muted">
            Classifique lançamentos e ensine o motor por empresa-cliente — nos próximos meses o Copilot categoriza sozinho.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-3 text-xs">
          <label className="inline-flex cursor-pointer items-center gap-2 rounded-lg border border-zwei-border bg-zwei-surface px-3 py-2">
            <input
              type="checkbox"
              checked={memorize}
              onChange={(e) => setMemorize(e.target.checked)}
              className="accent-cyan-400"
            />
            <Brain className="h-3.5 w-3.5 text-zwei-primary" />
            Memorizar regra ao alterar
          </label>
          <label className="inline-flex cursor-pointer items-center gap-2 rounded-lg border border-zwei-border bg-zwei-surface px-3 py-2">
            <input
              type="checkbox"
              checked={unclassifiedOnly}
              onChange={(e) => setUnclassifiedOnly(e.target.checked)}
              className="accent-cyan-400"
            />
            <Filter className="h-3.5 w-3.5" />
            Só sem categoria
          </label>
          <label className="inline-flex cursor-pointer items-center gap-2 rounded-lg border border-zwei-border bg-zwei-surface px-3 py-2">
            <input
              type="checkbox"
              checked={showRaw}
              onChange={(e) => setShowRaw(e.target.checked)}
              className="accent-cyan-400"
            />
            Mostrar extrato bruto
          </label>
        </div>
      </div>

      {/* Tabela de Lançamentos */}
      <div className="zwei-card overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-zwei-surfaceAlt text-xs uppercase text-zwei-muted">
              <tr>
                <th className="px-4 py-3">Data</th>
                <th className="px-4 py-3">Descrição</th>
                <th className="px-4 py-3">Valor</th>
                <th className="px-4 py-3">Origem / Confiança</th>
                <th className="px-4 py-3">Categoria (Plano de Contas)</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-zwei-border">
              {txs.length === 0 ? (
                <tr>
                  <td colSpan={5} className="px-4 py-8 text-center text-zwei-muted">
                    Nenhum lançamento encontrado para {competenceMonth}. Importe um extrato OFX/CSV na Caixa de Entrada.
                  </td>
                </tr>
              ) : (
                txs.map((tx) => {
                  const badge = confidenceLabel(tx.category_confidence);
                  const compatibleCats = categories.filter((c) =>
                    tx.direction === 'credit' ? c.type === 'income' : c.type === 'expense',
                  );
                  return (
                    <tr key={tx.id} className="hover:bg-zwei-surfaceAlt/40">
                      <td className="whitespace-nowrap px-4 py-3 text-xs">{formatDateBR(tx.date)}</td>
                      <td className="px-4 py-3">
                        <div className="font-medium">{tx.clean_description}</div>
                        <div className="text-[11px] text-zwei-muted">
                          Padrão: <code className="text-zwei-primary">{tx.merchant_pattern || '—'}</code>
                        </div>
                        {showRaw && (
                          <div className="mt-1 rounded bg-zwei-bg/70 px-2 py-1 text-[11px] text-zwei-muted">
                            Bruto: {tx.raw_description}
                          </div>
                        )}
                      </td>
                      <td
                        className={`whitespace-nowrap px-4 py-3 font-semibold ${
                          tx.direction === 'credit' ? 'text-zwei-income' : 'text-zwei-expense'
                        }`}
                      >
                        {tx.direction === 'credit' ? '+' : '-'} {formatBRL(tx.amount)}
                      </td>
                      <td className="px-4 py-3">
                        <span className={`inline-block rounded-full border px-2.5 py-0.5 text-[11px] font-medium ${badge.cls}`}>
                          {badge.label}
                        </span>
                      </td>
                      <td className="px-4 py-3">
                        <select
                          className="zwei-input w-full min-w-[220px] text-xs"
                          value={tx.category_id ?? ''}
                          onChange={(e) => handleCategoryChange(tx, e.target.value)}
                        >
                          <option value="">— Selecionar categoria —</option>
                          {compatibleCats.map((c) => (
                            <option key={c.id} value={c.id}>
                              {c.name} ({c.dre_group})
                            </option>
                          ))}
                        </select>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Memória de Regras Aprendidas */}
      <div className="zwei-card p-5">
        <div className="mb-3 flex items-center gap-2 font-semibold">
          <Brain className="h-4 w-4 text-zwei-primary" />
          Regras Memorizadas para {client.name} ({rules.length})
        </div>
        {rules.length === 0 ? (
          <p className="text-xs text-zwei-muted">
            Ainda não há regras customizadas memorizadas. Altere qualquer categoria acima com "Memorizar regra" ativado.
          </p>
        ) : (
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-3">
            {rules.map((r) => (
              <div
                key={r.id}
                className="flex items-center justify-between rounded-lg border border-zwei-border bg-zwei-surfaceAlt px-3 py-2 text-xs"
              >
                <div>
                  <div className="font-semibold text-zwei-primary">{r.merchant_pattern}</div>
                  <div className="text-zwei-muted">
                    → {r.category_name} ({r.hit_count}x)
                  </div>
                </div>
                <button
                  onClick={() => handleDeleteRule(r.id)}
                  className="rounded p-1.5 text-rose-400 hover:bg-rose-500/10"
                  title="Remover regra"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
};
