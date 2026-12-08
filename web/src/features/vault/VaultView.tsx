import React, { useEffect, useState } from 'react';
import { Search, FolderOpen, Download, FileSearch } from 'lucide-react';
import { api, type Client, type VaultSearchResponse } from '../../shared/api';
import { docTypeLabel, formatBRL, formatDateBR } from '../../shared/format';

interface Props {
  client: Client | null;
  competenceMonth: string;
  onToast: (msg: string) => void;
}

export const VaultView: React.FC<Props> = ({ client, competenceMonth, onToast }) => {
  const [query, setQuery] = useState('');
  const [operator, setOperator] = useState<'AND' | 'OR'>('AND');
  const [docType, setDocType] = useState('all');
  const [scopeMonth, setScopeMonth] = useState<'current' | 'all'>('all');
  const [res, setRes] = useState<VaultSearchResponse | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (client) runSearch();
  }, [client?.id, operator, docType, scopeMonth, competenceMonth]);

  async function runSearch(e?: React.FormEvent) {
    if (e) e.preventDefault();
    if (!client) return;
    setLoading(true);
    try {
      const data = await api.vaultSearch({
        client_id: client.id,
        query,
        operator,
        doc_type: docType,
        competence_month: scopeMonth === 'current' ? competenceMonth : 'all',
      });
      setRes(data);
    } catch (err) {
      onToast(err instanceof Error ? err.message : 'Erro na busca fiscal.');
    } finally {
      setLoading(false);
    }
  }

  async function handleOpen(docId: string, filename = 'documento') {
    try {
      await api.openDocumentLocal(docId);
    } catch {
      await api.downloadDocument(docId, filename);
    }
  }

  if (!client) {
    return (
      <div className="zwei-card p-8 text-center text-zwei-muted">
        Selecione uma empresa-cliente para pesquisar no Cofre Fiscal Ninja.
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Cofre & Busca Fiscal Ninja</h1>
        <p className="text-sm text-zwei-muted">
          Pesquise CNPJs (com ou sem pontuação), valores, fornecedores ou termos separados por vírgula com lógica{' '}
          <strong>E / OU</strong> em todos os PDFs, XMLs e extratos de <strong>{client.name}</strong>.
        </p>
      </div>

      <form onSubmit={runSearch} className="zwei-card space-y-3 p-4">
        <div className="flex flex-wrap gap-2">
          <div className="relative flex-1 min-w-[240px]">
            <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-zwei-muted" />
            <input
              className="zwei-input w-full pl-9"
              placeholder="Ex.: 12345678000190, bateria  ou  Light, 842"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
            />
          </div>
          <select
            className="zwei-input text-xs"
            value={operator}
            onChange={(e) => setOperator(e.target.value as 'AND' | 'OR')}
          >
            <option value="AND">Regra E (todos os termos)</option>
            <option value="OR">Regra OU (qualquer termo)</option>
          </select>
          <select
            className="zwei-input text-xs"
            value={docType}
            onChange={(e) => setDocType(e.target.value)}
          >
            <option value="all">Todos os tipos</option>
            <option value="nfe">Somente NF-e / XML</option>
            <option value="receipt">Somente Comprovantes</option>
            <option value="statement">Somente Extratos</option>
            <option value="erp_sheet">Somente Planilhas ERP</option>
          </select>
          <select
            className="zwei-input text-xs"
            value={scopeMonth}
            onChange={(e) => setScopeMonth(e.target.value as 'current' | 'all')}
          >
            <option value="all">Todos os meses</option>
            <option value="current">Apenas {competenceMonth}</option>
          </select>
          <button type="submit" disabled={loading} className="zwei-btn-primary">
            {loading ? 'Buscando...' : 'Pesquisar'}
          </button>
        </div>
      </form>

      <div className="space-y-3">
        <div className="text-xs text-zwei-muted">
          {res ? `${res.total_hits} documento(s) encontrado(s)` : 'Digite um termo para buscar.'}
        </div>
        {res && res.hits.length === 0 ? (
          <div className="zwei-card flex flex-col items-center p-10 text-center text-zwei-muted">
            <FileSearch className="mb-2 h-8 w-8 opacity-60" />
            Nenhum documento corresponde aos filtros informados.
          </div>
        ) : (
          res?.hits.map((hit) => (
            <div key={hit.document_id} className="zwei-card space-y-2 p-4">
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-semibold">{hit.filename}</span>
                    <span className="rounded bg-cyan-500/10 px-2 py-0.5 text-xs text-zwei-primary">
                      {docTypeLabel(hit.doc_type)}
                    </span>
                    <span className="text-xs text-zwei-muted">{hit.competence_month}</span>
                  </div>
                  <div className="mt-1 text-xs text-zwei-muted">
                    Data: {formatDateBR(hit.parsed_date)} • Valor: {formatBRL(hit.parsed_amount)} •{' '}
                    {hit.parsed_counterparty || 'Sem contraparte'} {hit.parsed_cpf_cnpj ? `(${hit.parsed_cpf_cnpj})` : ''}
                  </div>
                </div>
                <div className="flex gap-1.5">
                  <button
                    onClick={() => handleOpen(hit.document_id, hit.filename)}
                    className="zwei-btn-secondary inline-flex items-center gap-1 px-2.5 py-1 text-xs"
                  >
                    <FolderOpen className="h-3.5 w-3.5" /> Abrir Arquivo
                  </button>
                  <button
                    onClick={() => api.downloadDocument(hit.document_id, hit.filename)}
                    className="zwei-btn-secondary inline-flex items-center gap-1 px-2.5 py-1 text-xs"
                  >
                    <Download className="h-3.5 w-3.5" />
                  </button>
                </div>
              </div>
              <p className="rounded-lg bg-zwei-bg/70 p-2.5 text-xs text-zwei-muted">{hit.snippet}</p>
            </div>
          ))
        )}
      </div>
    </div>
  );
};
