export function formatBRL(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return '—';
  return value.toLocaleString('pt-BR', { style: 'currency', currency: 'BRL' });
}

export function formatDateBR(iso: string | null | undefined): string {
  if (!iso || iso.length < 10) return '—';
  const [y, m, d] = iso.slice(0, 10).split('-');
  return `${d}/${m}/${y}`;
}

export function currentCompetenceMonth(): string {
  const now = new Date();
  const y = now.getFullYear();
  const m = String(now.getMonth() + 1).padStart(2, '0');
  return `${y}-${m}`;
}

export function docTypeLabel(t: string): string {
  const map: Record<string, string> = {
    statement: 'Extrato Bancário',
    receipt: 'Comprovante',
    nfe: 'NF-e / XML',
    erp_sheet: 'Planilha ERP',
    other: 'Outro',
  };
  return map[t] ?? t;
}

export function confidenceLabel(c: string): { label: string; cls: string } {
  const map: Record<string, { label: string; cls: string }> = {
    exact_rule: { label: 'Regra Exata', cls: 'bg-emerald-500/15 text-emerald-400 border-emerald-500/30' },
    learned: { label: 'Aprendida', cls: 'bg-cyan-500/15 text-cyan-300 border-cyan-500/30' },
    heuristic: { label: 'Heurística BR', cls: 'bg-amber-500/15 text-amber-300 border-amber-500/30' },
    manual: { label: 'Manual', cls: 'bg-indigo-500/15 text-indigo-300 border-indigo-500/30' },
    unclassified: { label: 'Sem Categoria', cls: 'bg-rose-500/15 text-rose-400 border-rose-500/30' },
  };
  return map[c] ?? { label: c, cls: 'bg-slate-500/15 text-slate-300 border-slate-500/30' };
}
