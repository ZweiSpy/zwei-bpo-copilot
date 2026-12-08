import React, { useEffect, useRef, useState } from 'react';
import {
  UploadCloud,
  FileCheck2,
  AlertTriangle,
  CopyX,
  Download,
  FolderOpen,
  FileArchive,
  CloudLightning,
} from 'lucide-react';
import { api, type Client, type DocumentItem, type IngestBatchResponse } from '../../shared/api';
import { docTypeLabel, formatBRL, formatDateBR } from '../../shared/format';

interface Props {
  client: Client | null;
  competenceMonth: string;
  onToast: (msg: string) => void;
}

export const InboxView: React.FC<Props> = ({ client, competenceMonth, onToast }) => {
  const [dragActive, setDragActive] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [uploadProgressText, setUploadProgressText] = useState('');
  const [selectedAccountId, setSelectedAccountId] = useState('');
  const [docTypeHint, setDocTypeHint] = useState('');
  const [batchResult, setBatchResult] = useState<IngestBatchResponse | null>(null);
  const [documents, setDocuments] = useState<DocumentItem[]>([]);
  const fileInputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (!client) return;
    setSelectedAccountId(client.bank_accounts[0]?.id ?? '');
    void loadDocs();
  }, [client?.id, competenceMonth]);

  async function loadDocs() {
    if (!client) return;
    try {
      const list = await api.listDocuments(client.id, competenceMonth);
      setDocuments(list);
    } catch {
      // ignore
    }
  }

  async function handleFiles(fileList: FileList | File[]) {
    if (!client) {
      onToast('Selecione ou cadastre uma empresa-cliente primeiro.');
      return;
    }
    const arr = Array.from(fileList);
    if (arr.length === 0) return;
    setUploading(true);
    setUploadProgressText('Iniciando envio do lote...');
    try {
      const res = await api.ingestFilesSmart(
        client.id,
        competenceMonth,
        arr,
        selectedAccountId || undefined,
        docTypeHint || undefined,
        (statusText) => setUploadProgressText(statusText),
      );
      setBatchResult(res);
      await loadDocs();
      onToast(
        `Lote processado: ${res.imported_count} importado(s), ${res.duplicate_count} duplicata(s) bloqueada(s), ${res.transactions_created} lançamentos bancários.`,
      );
    } catch (err) {
      onToast(err instanceof Error ? err.message : 'Erro ao ingerir arquivos.');
    } finally {
      setUploading(false);
      setUploadProgressText('');
    }
  }

  async function handleOpenLocal(docId: string, filename = 'documento') {
    try {
      await api.openDocumentLocal(docId);
    } catch {
      await api.downloadDocument(docId, filename);
    }
  }

  if (!client) {
    return (
      <div className="zwei-card p-8 text-center text-zwei-muted">
        Selecione ou cadastre uma empresa na aba <strong>Carteira de Clientes</strong> para usar a Caixa de Entrada.
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Caixa de Entrada Universal</h1>
          <p className="text-sm text-zwei-muted">
            Arraste extratos (<code>.ofx</code>, <code>.csv</code>), comprovantes (<code>.pdf</code>,{' '}
            <code>.png</code>, <code>.jpg</code>), notas fiscais (<code>.xml</code>), planilhas ERP (
            <code>.xlsx</code>) ou pacotes fechados (<code>.zip</code>). Duplicatas são bloqueadas por SHA-256.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <span className="inline-flex items-center gap-1.5 rounded-full border border-cyan-400/30 bg-cyan-500/10 px-3 py-1 font-medium text-zwei-primary">
            <FileArchive className="h-3.5 w-3.5" /> Pacotes .ZIP Automáticos
          </span>
          <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-400/30 bg-emerald-500/10 px-3 py-1 font-medium text-emerald-300">
            <CloudLightning className="h-3.5 w-3.5" /> Upload Direto &gt; 4.5 MB
          </span>
        </div>
      </div>

      {/* Controles de Lote */}
      <div className="zwei-card grid grid-cols-1 gap-4 p-4 sm:grid-cols-2">
        <div className="space-y-1">
          <label className="text-xs text-zwei-muted">Conta Bancária de Destino (para OFX/CSV)</label>
          <select
            className="zwei-input w-full"
            value={selectedAccountId}
            onChange={(e) => setSelectedAccountId(e.target.value)}
          >
            <option value="">Conta Principal (automática)</option>
            {client.bank_accounts.map((a) => (
              <option key={a.id} value={a.id}>
                {a.bank_name} {a.account_number ? `— ${a.account_number}` : ''}
              </option>
            ))}
          </select>
        </div>
        <div className="space-y-1">
          <label className="text-xs text-zwei-muted">Tipo de Documento</label>
          <select
            className="zwei-input w-full"
            value={docTypeHint}
            onChange={(e) => setDocTypeHint(e.target.value)}
          >
            <option value="">Detecção Automática (Recomendado — ideal p/ .ZIP misto)</option>
            <option value="statement">Forçar: Extrato Bancário (OFX/CSV)</option>
            <option value="receipt">Forçar: Comprovante (PDF/Imagem OCR)</option>
            <option value="nfe">Forçar: Nota Fiscal XML (NF-e/NFS-e)</option>
            <option value="erp_sheet">Forçar: Planilha ERP (VHSYS/Olist)</option>
          </select>
        </div>
      </div>

      {/* Dropzone */}
      <div
        onDragOver={(e) => {
          e.preventDefault();
          setDragActive(true);
        }}
        onDragLeave={() => setDragActive(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDragActive(false);
          if (e.dataTransfer.files?.length) void handleFiles(e.dataTransfer.files);
        }}
        onClick={() => !uploading && fileInputRef.current?.click()}
        className={`zwei-card flex cursor-pointer flex-col items-center justify-center border-2 border-dashed p-10 text-center transition ${
          dragActive ? 'border-zwei-primary bg-cyan-500/10' : 'hover:border-zwei-primary/70'
        }`}
      >
        <input
          ref={fileInputRef}
          type="file"
          multiple
          accept=".ofx,.csv,.pdf,.png,.jpg,.jpeg,.webp,.bmp,.xml,.xlsx,.xlsm,.zip"
          className="hidden"
          onChange={(e) => {
            if (e.target.files?.length) void handleFiles(e.target.files);
            e.target.value = '';
          }}
        />
        <UploadCloud className={`mb-3 h-11 w-11 text-zwei-primary ${uploading ? 'animate-bounce' : ''}`} />
        <p className="text-base font-semibold">
          {uploading
            ? uploadProgressText || 'Processando lote, pacotes ZIP, parsers e OCR...'
            : 'Arraste arquivos avulsos ou pacotes .ZIP aqui (ou clique para selecionar)'}
        </p>
        <p className="mt-1 text-xs text-zwei-muted">
          Empresa ativa: <strong>{client.name}</strong> • Competência: <strong>{competenceMonth}</strong> • Lotes
          grandes sobem direto ao Supabase Storage sem limite de 4.5 MB
        </p>
      </div>

      {/* Resultado do último lote */}
      {batchResult && (
        <div className="zwei-card space-y-3 p-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="font-semibold">Resumo do Último Lote</h2>
            <div className="flex flex-wrap gap-2 text-xs">
              <span className="rounded-full bg-emerald-500/15 px-3 py-1 text-emerald-400">
                Importados: {batchResult.imported_count}
              </span>
              <span className="rounded-full bg-amber-500/15 px-3 py-1 text-amber-300">
                Duplicatas bloqueadas: {batchResult.duplicate_count}
              </span>
              <span className="rounded-full bg-cyan-500/15 px-3 py-1 text-zwei-primary">
                Lançamentos: {batchResult.transactions_created}
              </span>
              {batchResult.erp_entries_created > 0 && (
                <span className="rounded-full bg-indigo-500/15 px-3 py-1 text-indigo-300">
                  Títulos ERP: {batchResult.erp_entries_created}
                </span>
              )}
            </div>
          </div>
          <div className="max-h-72 space-y-1.5 overflow-y-auto text-sm">
            {batchResult.results.map((r, i) => (
              <div
                key={`${r.filename}-${i}`}
                className="flex flex-wrap items-center justify-between gap-2 rounded-lg bg-zwei-surfaceAlt px-3 py-2"
              >
                <div className="flex items-center gap-2">
                  {r.status === 'imported' && <FileCheck2 className="h-4 w-4 text-emerald-400" />}
                  {r.status === 'duplicate' && <CopyX className="h-4 w-4 text-amber-400" />}
                  {r.status === 'error' && <AlertTriangle className="h-4 w-4 text-rose-400" />}
                  <span className="font-medium">{r.filename}</span>
                  {r.doc_type && (
                    <span className="rounded bg-zwei-bg px-2 py-0.5 text-xs text-zwei-muted">
                      {docTypeLabel(r.doc_type)}
                    </span>
                  )}
                </div>
                <span className="text-xs text-zwei-muted">{r.message}</span>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Lista de Documentos do Mês */}
      <div className="zwei-card overflow-hidden">
        <div className="border-b border-zwei-border px-5 py-3.5">
          <h2 className="font-semibold">
            Documentos Arquivados ({competenceMonth}) — {documents.length}
          </h2>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-zwei-surfaceAlt text-xs uppercase text-zwei-muted">
              <tr>
                <th className="px-4 py-3">Arquivo</th>
                <th className="px-4 py-3">Tipo</th>
                <th className="px-4 py-3">Data Extraída</th>
                <th className="px-4 py-3">Valor</th>
                <th className="px-4 py-3">Contraparte / CNPJ</th>
                <th className="px-4 py-3 text-right">Ações</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-zwei-border">
              {documents.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-4 py-8 text-center text-zwei-muted">
                    Nenhum documento importado para {competenceMonth}.
                  </td>
                </tr>
              ) : (
                documents.map((d) => (
                  <tr key={d.id} className="hover:bg-zwei-surfaceAlt/50">
                    <td className="px-4 py-3">
                      <div className="font-medium">{d.filename}</div>
                      <div className="text-[11px] text-zwei-muted">
                        SHA-256: {d.sha256_hash.slice(0, 12)}… {d.ocr_used ? '• OCR Ativado' : ''}
                      </div>
                    </td>
                    <td className="px-4 py-3">
                      <span className="rounded-md bg-cyan-500/10 px-2 py-0.5 text-xs text-zwei-primary">
                        {docTypeLabel(d.doc_type)}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-xs">{formatDateBR(d.parsed_date)}</td>
                    <td className="px-4 py-3 font-medium">{formatBRL(d.parsed_amount)}</td>
                    <td className="px-4 py-3 text-xs">
                      <div>{d.parsed_counterparty || '—'}</div>
                      {d.parsed_cpf_cnpj && <div className="text-zwei-muted">{d.parsed_cpf_cnpj}</div>}
                    </td>
                    <td className="px-4 py-3 text-right">
                      <div className="inline-flex gap-1.5">
                        <button
                          onClick={() => void handleOpenLocal(d.id, d.filename)}
                          className="zwei-btn-secondary inline-flex items-center gap-1 px-2.5 py-1 text-xs"
                          title="Abrir arquivo"
                        >
                          <FolderOpen className="h-3.5 w-3.5" /> Abrir
                        </button>
                        <button
                          onClick={() => void api.downloadDocument(d.id, d.filename)}
                          className="zwei-btn-secondary inline-flex items-center gap-1 px-2.5 py-1 text-xs"
                          title="Baixar arquivo"
                        >
                          <Download className="h-3.5 w-3.5" />
                        </button>
                      </div>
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
