export interface PublicConfig {
  app: string;
  version: string;
  mode: 'desktop' | 'saas';
  auth_required: boolean;
  supabase_url: string;
  supabase_anon_key: string;
  direct_upload_enabled?: boolean;
}

export interface PublicHealth {
  status: string;
  app: string;
  version: string;
  mode: string;
  auth_required: boolean;
  supabase_auth_configured: boolean;
  storage_cloud_configured: boolean;
  db_reachable: boolean;
  db_backend: string;
  db_schema_ready: boolean;
  warning: string;
}

export interface SignedUploadOut {
  direct_upload_supported: boolean;
  storage_key: string;
  signed_url: string;
  token: string;
}

export interface HealthInfo {
  status: string;
  app: string;
  version: string;
  mode: string;
  workspace_id: string;
  user_email: string;
  user_role: 'owner' | 'analyst' | 'viewer';
  olist_configured: boolean;
  olist_dry_run_default: boolean;
  olist_redirect_uri: string;
}

export interface TeamMember {
  id: string;
  workspace_id: string;
  user_id: string | null;
  email: string;
  full_name: string;
  role: 'owner' | 'analyst' | 'viewer';
  is_active: boolean;
  created_at: string;
}

export interface AuditLogItem {
  id: string;
  client_id: string | null;
  actor_email: string;
  action: string;
  target_type: string;
  target_id: string;
  details_json: string;
  created_at: string;
}

export interface BankAccount {
  id: string;
  client_id: string;
  bank_name: string;
  agency: string;
  account_number: string;
  initial_balance: number;
}

export interface Client {
  id: string;
  workspace_id: string;
  name: string;
  cnpj: string;
  erp_type: 'olist' | 'vhsys' | 'vhsys_sheet' | 'none';
  status: string;
  notes: string;
  bank_accounts: BankAccount[];
}

export interface Category {
  id: string;
  client_id: string;
  name: string;
  type: 'income' | 'expense';
  dre_group: string;
  color: string;
}

export interface CategoryRule {
  id: string;
  client_id: string;
  merchant_pattern: string;
  direction: string;
  category_id: string;
  source: string;
  hit_count: number;
  category_name: string | null;
}

export interface DocumentItem {
  id: string;
  client_id: string;
  competence_month: string;
  doc_type: string;
  filename: string;
  mime_type: string;
  size_bytes: number;
  sha256_hash: string;
  parsed_amount: number | null;
  parsed_date: string | null;
  parsed_counterparty: string;
  parsed_cpf_cnpj: string;
  ocr_used: boolean;
  created_at: string;
}

export interface IngestFileResult {
  filename: string;
  status: 'imported' | 'duplicate' | 'error';
  doc_type: string;
  document_id: string | null;
  transactions_created: number;
  transactions_duplicated: number;
  erp_entries_created: number;
  ocr_used: boolean;
  message: string;
}

export interface IngestBatchResponse {
  client_id: string;
  competence_month: string;
  total_files: number;
  imported_count: number;
  duplicate_count: number;
  error_count: number;
  transactions_created: number;
  erp_entries_created: number;
  results: IngestFileResult[];
}

export interface BankTransaction {
  id: string;
  client_id: string;
  bank_account_id: string;
  competence_month: string;
  date: string;
  amount: number;
  direction: 'credit' | 'debit';
  raw_description: string;
  clean_description: string;
  merchant_pattern: string;
  category_id: string | null;
  category_name: string | null;
  category_dre_group: string | null;
  category_confidence: string;
  source_document_id: string | null;
}

export interface ErpEntry {
  id: string;
  client_id: string;
  competence_month: string;
  source: string;
  external_id: string;
  entry_type: 'payable' | 'receivable';
  due_date: string;
  payment_date: string | null;
  amount: number;
  counterparty: string;
  cpf_cnpj: string;
  description: string;
  status: string;
  document_number: string;
}

export interface ErpConnectionStatus {
  provider: 'olist' | 'vhsys';
  configured: boolean;
  auth_mode: string;
  is_active: boolean;
  default_erp_account_id: string;
  default_erp_account_name: string;
  last_sync_at: string | null;
  status_message: string;
  oauth_authorize_url: string;
}

export interface ErpMapping {
  id: string;
  client_id: string;
  erp_provider: string;
  mapping_type: 'bank_account' | 'category';
  local_id: string;
  remote_id: string;
  remote_name: string;
}

export interface ErpPushPreviewItem {
  match_id: string;
  action: 'settle_entry' | 'create_entry' | 'skip_already_synced' | 'skip_incomplete';
  description: string;
  amount: number;
  date: string;
  remote_entry_id: string;
  target_account_remote_id: string;
  target_category_remote_id: string;
  fee_or_diff: number;
  ready: boolean;
  reason: string;
}

export interface ErpPushResponse {
  provider: string;
  dry_run: boolean;
  settle_ready_count: number;
  create_ready_count: number;
  skipped_count: number;
  executed_success_count: number;
  executed_error_count: number;
  items: ErpPushPreviewItem[];
  message: string;
}

export interface ReconciliationItem {
  id: string;
  group_key: string;
  status: 'matched' | 'divergent' | 'orphan';
  match_type: string;
  confidence: number;
  diff_amount: number;
  approved: boolean;
  synced_to_erp: boolean;
  notes: string;
  bank_transaction: BankTransaction | null;
  document: DocumentItem | null;
  erp_entry: ErpEntry | null;
}

export interface ReconciliationSummary {
  client_id: string;
  competence_month: string;
  is_month_locked: boolean;
  matched_count: number;
  divergent_count: number;
  orphan_count: number;
  approved_count: number;
  synced_count: number;
  reconciliation_rate: number;
  pendency_whatsapp_text: string;
  items: ReconciliationItem[];
}

export interface VaultSearchHit {
  document_id: string;
  filename: string;
  doc_type: string;
  competence_month: string;
  parsed_date: string | null;
  parsed_amount: number | null;
  parsed_counterparty: string;
  parsed_cpf_cnpj: string;
  ocr_used: boolean;
  matched_terms: string[];
  snippet: string;
}

export interface VaultSearchResponse {
  total_hits: number;
  terms: string[];
  operator: string;
  hits: VaultSearchHit[];
}

export interface UpcomingSchedule {
  overdue_count: number;
  overdue_total: number;
  due_today_count: number;
  due_today_total: number;
  next_7_days_count: number;
  next_7_days_total: number;
  morning_whatsapp_text: string;
  items: ErpEntry[];
}

export interface DashboardSummary {
  client_id: string;
  client_name: string;
  competence_month: string;
  is_month_locked: boolean;
  total_income: number;
  total_expense: number;
  net_result: number;
  margin_pct: number;
  estimated_balance: number;
  transactions_count: number;
  unclassified_count: number;
  documents_count: number;
  erp_entries_count: number;
  matched_count: number;
  divergent_count: number;
  orphan_count: number;
  reconciliation_rate: number;
  dre_groups: Record<string, number>;
  by_category: Array<{
    category_id: string | null;
    category_name: string;
    dre_group: string;
    type: string;
    total: number;
    count: number;
  }>;
  upcoming_schedule: UpcomingSchedule | null;
  portfolio_thermometer: Array<{
    client_id: string;
    client_name: string;
    erp_type: string;
    is_locked: boolean;
    transactions_count: number;
    reconciliation_rate: number;
    pending_count: number;
  }>;
}

const API_BASE = '/api/v1';
let authToken: string | null = null;

export function setApiAuthToken(token: string | null) {
  authToken = token;
}

function buildAuthHeaders(extra?: HeadersInit, isMultipart = false): Record<string, string> {
  const headers: Record<string, string> = {};
  if (!isMultipart) {
    headers['Content-Type'] = 'application/json';
  }
  if (authToken) {
    headers['Authorization'] = `Bearer ${authToken}`;
  }
  if (extra) {
    Object.assign(headers, extra);
  }
  return headers;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const isMultipart = init?.body instanceof FormData;
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: buildAuthHeaders(init?.headers, isMultipart),
  });
  if (!res.ok) {
    let detail = `Erro HTTP ${res.status}`;
    try {
      const err = await res.json();
      detail = err.detail || detail;
    } catch {
      // ignore
    }
    throw new Error(detail);
  }
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

export async function downloadAuthenticatedFile(path: string, fallbackFilename: string): Promise<void> {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: buildAuthHeaders(undefined, true),
  });
  if (!res.ok) {
    let detail = `Falha no download (HTTP ${res.status})`;
    try {
      const err = await res.json();
      detail = err.detail || detail;
    } catch {
      // ignore
    }
    throw new Error(detail);
  }
  const blob = await res.blob();
  const disp = res.headers.get('Content-Disposition') || '';
  const match = disp.match(/filename="?([^"]+)"?/i);
  const filename = match ? match[1] : fallbackFilename;
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

const DIRECT_UPLOAD_THRESHOLD_BYTES = 3_500_000; // 3.5 MB (margem segura abaixo do limite de 4.5 MB da Vercel)

export const api = {
  publicConfig: () => request<PublicConfig>('/public/config'),
  publicHealth: () => request<PublicHealth>('/public/health'),
  health: () => request<HealthInfo>('/health'),

  listTeamMembers: () => request<TeamMember[]>('/team/members'),
  addTeamMember: (data: { email: string; full_name: string; role: string; password?: string }) =>
    request<TeamMember>('/team/members', { method: 'POST', body: JSON.stringify(data) }),
  updateTeamMember: (id: string, data: { is_active?: boolean; role?: string; full_name?: string }) =>
    request<TeamMember>(`/team/members/${id}`, { method: 'PATCH', body: JSON.stringify(data) }),
  deleteTeamMember: (id: string) => request<void>(`/team/members/${id}`, { method: 'DELETE' }),
  listAuditLogs: (clientId?: string) =>
    request<AuditLogItem[]>(`/audit-logs${clientId ? `?client_id=${encodeURIComponent(clientId)}` : ''}`),

  seedEliteRodasDemo: (month: string) =>
    request<Record<string, unknown>>(`/demo/seed-elite-rodas?competence_month=${encodeURIComponent(month)}`, {
      method: 'POST',
    }),

  listClients: () => request<Client[]>('/clients'),
  createClient: (data: { name: string; cnpj: string; erp_type: string; notes?: string }) =>
    request<Client>('/clients', { method: 'POST', body: JSON.stringify(data) }),
  deleteClient: (clientId: string) => request<void>(`/clients/${clientId}`, { method: 'DELETE' }),
  createBankAccount: (
    clientId: string,
    data: { bank_name: string; agency: string; account_number: string; initial_balance: number },
  ) => request<BankAccount>(`/clients/${clientId}/accounts`, { method: 'POST', body: JSON.stringify(data) }),

  listCategories: (clientId: string) => request<Category[]>(`/clients/${clientId}/categories`),
  createCategory: (
    clientId: string,
    data: { name: string; type: 'income' | 'expense'; dre_group: string; color?: string },
  ) => request<Category>(`/clients/${clientId}/categories`, { method: 'POST', body: JSON.stringify(data) }),

  ingestFiles: (
    clientId: string,
    competenceMonth: string,
    files: File[],
    bankAccountId?: string,
    docTypeHint?: string,
  ) => {
    const form = new FormData();
    form.append('competence_month', competenceMonth);
    if (bankAccountId) form.append('bank_account_id', bankAccountId);
    if (docTypeHint) form.append('doc_type_hint', docTypeHint);
    files.forEach((f) => form.append('files', f));
    return request<IngestBatchResponse>(`/clients/${clientId}/inbox/ingest`, {
      method: 'POST',
      body: form,
    });
  },

  createInboxUploadUrl: (clientId: string, filename: string, contentType: string, sizeBytes: number) =>
    request<SignedUploadOut>(`/clients/${clientId}/inbox/upload-url`, {
      method: 'POST',
      body: JSON.stringify({
        filename,
        content_type: contentType || 'application/octet-stream',
        size_bytes: sizeBytes,
      }),
    }),

  ingestUploadedFromStorage: (
    clientId: string,
    data: {
      competence_month: string;
      bank_account_id?: string;
      doc_type_hint?: string;
      uploaded_items: Array<{ storage_key: string; filename: string; mime_type: string }>;
    },
  ) =>
    request<IngestBatchResponse>(`/clients/${clientId}/inbox/ingest-uploaded`, {
      method: 'POST',
      body: JSON.stringify(data),
    }),

  ingestFilesSmart: async (
    clientId: string,
    competenceMonth: string,
    files: File[],
    bankAccountId?: string,
    docTypeHint?: string,
    onProgress?: (statusText: string) => void,
  ): Promise<IngestBatchResponse> => {
    const totalBytes = files.reduce((acc, f) => acc + f.size, 0);
    const hasLargePayload =
      totalBytes > DIRECT_UPLOAD_THRESHOLD_BYTES ||
      files.some((f) => f.size > DIRECT_UPLOAD_THRESHOLD_BYTES);

    if (hasLargePayload && files.length > 0) {
      onProgress?.(`Preparando upload direto ao Cofre Cloud (${(totalBytes / (1024 * 1024)).toFixed(1)} MB)...`);
      const firstProbe = await api.createInboxUploadUrl(
        clientId,
        files[0].name,
        files[0].type || 'application/octet-stream',
        files[0].size,
      );

      if (firstProbe.direct_upload_supported) {
        const uploadedItems: Array<{ storage_key: string; filename: string; mime_type: string }> = [];
        for (let i = 0; i < files.length; i += 1) {
          const file = files[i];
          const slot =
            i === 0
              ? firstProbe
              : await api.createInboxUploadUrl(
                  clientId,
                  file.name,
                  file.type || 'application/octet-stream',
                  file.size,
                );
          onProgress?.(`Enviando direto ao Supabase Storage (${i + 1}/${files.length}): ${file.name}`);
          const putRes = await fetch(slot.signed_url, {
            method: 'PUT',
            headers: {
              'Content-Type': file.type || 'application/octet-stream',
              'x-upsert': 'true',
            },
            body: file,
          });
          if (!putRes.ok) {
            throw new Error(`Falha no upload direto de '${file.name}' (HTTP ${putRes.status}).`);
          }
          uploadedItems.push({
            storage_key: slot.storage_key,
            filename: file.name,
            mime_type: file.type || 'application/octet-stream',
          });
        }

        onProgress?.('Descompactando e processando parsers/OCR no servidor...');
        return api.ingestUploadedFromStorage(clientId, {
          competence_month: competenceMonth,
          bank_account_id: bankAccountId,
          doc_type_hint: docTypeHint,
          uploaded_items: uploadedItems,
        });
      }
    }

    onProgress?.('Processando lote, pacotes ZIP, parsers e OCR...');
    return api.ingestFiles(clientId, competenceMonth, files, bankAccountId, docTypeHint);
  },

  listDocuments: (clientId: string, month?: string) =>
    request<DocumentItem[]>(
      `/clients/${clientId}/documents${month ? `?competence_month=${encodeURIComponent(month)}` : ''}`,
    ),
  downloadDocument: (docId: string, filename: string) =>
    downloadAuthenticatedFile(`/documents/${docId}/download`, filename),
  openDocumentLocal: (docId: string) =>
    request<{ opened: boolean; path: string }>(`/documents/${docId}/open-local`, { method: 'POST' }),

  listTransactions: (clientId: string, month: string, unclassifiedOnly = false) =>
    request<BankTransaction[]>(
      `/clients/${clientId}/transactions?competence_month=${encodeURIComponent(month)}&unclassified_only=${unclassifiedOnly}`,
    ),
  updateTransactionCategory: (
    txId: string,
    data: { category_id: string | null; memorize_rule: boolean; apply_retroactive: boolean },
  ) =>
    request<{ updated: boolean; rule_saved: boolean; retroactive_updated: number }>(
      `/transactions/${txId}/category`,
      { method: 'PATCH', body: JSON.stringify(data) },
    ),
  listCategoryRules: (clientId: string) => request<CategoryRule[]>(`/clients/${clientId}/category-rules`),
  deleteCategoryRule: (ruleId: string) => request<void>(`/category-rules/${ruleId}`, { method: 'DELETE' }),

  // Hub ERP Bidirecional
  listErpConnections: (clientId: string) => request<ErpConnectionStatus[]>(`/clients/${clientId}/erp/connections`),
  saveErpConnection: (clientId: string, data: Record<string, unknown>) =>
    request<ErpConnectionStatus[]>(`/clients/${clientId}/erp/connections`, {
      method: 'POST',
      body: JSON.stringify(data),
    }),
  fetchErpCatalog: (clientId: string, provider = 'auto') =>
    request<{ provider: string; accounts: Array<{ id: string; name: string }>; categories: Array<{ id: string; name: string }> }>(
      `/clients/${clientId}/erp/catalog?provider=${encodeURIComponent(provider)}`,
    ),
  listErpMappings: (clientId: string) => request<ErpMapping[]>(`/clients/${clientId}/erp/mappings`),
  saveErpMapping: (
    clientId: string,
    data: { erp_provider: string; mapping_type: 'bank_account' | 'category'; local_id: string; remote_id: string; remote_name?: string },
  ) => request<ErpMapping>(`/clients/${clientId}/erp/mappings`, { method: 'POST', body: JSON.stringify(data) }),

  listErpEntries: (clientId: string, month: string) =>
    request<ErpEntry[]>(`/clients/${clientId}/erp/entries?competence_month=${encodeURIComponent(month)}`),

  syncAndReconcileErp: (
    clientId: string,
    data: {
      provider: string;
      competence_month: string;
      dry_run: boolean;
      auto_reconcile: boolean;
      tolerance_amount: number;
      tolerance_days: number;
    },
  ) =>
    request<{
      provider_used: string;
      dry_run: boolean;
      fetched_payables: number;
      fetched_receivables: number;
      imported_count: number;
      duplicate_count: number;
      reconciled: boolean;
      message: string;
    }>(`/clients/${clientId}/erp/sync-and-reconcile`, { method: 'POST', body: JSON.stringify(data) }),

  pushToErp: (
    clientId: string,
    data: {
      provider: string;
      competence_month: string;
      dry_run: boolean;
      allow_create_missing_entries: boolean;
      match_ids?: string[];
    },
  ) => request<ErpPushResponse>(`/clients/${clientId}/erp/push`, { method: 'POST', body: JSON.stringify(data) }),

  runReconciliation: (
    clientId: string,
    data: {
      competence_month: string;
      tolerance_amount: number;
      tolerance_days: number;
      receipt_required_min_amount: number;
    },
  ) =>
    request<ReconciliationSummary>(`/clients/${clientId}/reconciliation/run`, {
      method: 'POST',
      body: JSON.stringify(data),
    }),
  groupMatchNTo1: (
    clientId: string,
    data: { competence_month: string; bank_transaction_id: string; erp_entry_ids: string[]; notes?: string },
  ) =>
    request<ReconciliationSummary>(`/clients/${clientId}/reconciliation/group-match`, {
      method: 'POST',
      body: JSON.stringify(data),
    }),
  getReconciliation: (clientId: string, month: string) =>
    request<ReconciliationSummary>(
      `/clients/${clientId}/reconciliation?competence_month=${encodeURIComponent(month)}`,
    ),
  approveAllMatched: (clientId: string, month: string, minConfidence = 0) =>
    request<{ approved_now: number }>(
      `/clients/${clientId}/reconciliation/approve-matched?competence_month=${encodeURIComponent(month)}&min_confidence=${minConfidence}`,
      { method: 'POST' },
    ),
  updateReconciliationItem: (
    matchId: string,
    data: { status?: string; approved?: boolean; notes?: string },
  ) => request(`/reconciliation/${matchId}`, { method: 'PATCH', body: JSON.stringify(data) }),

  setMonthLock: (clientId: string, data: { competence_month: string; lock: boolean; notes?: string }) =>
    request<{ is_locked: boolean; closed_by_email: string }>(
      `/clients/${clientId}/month-lock`,
      { method: 'POST', body: JSON.stringify(data) },
    ),

  getDashboard: (clientId: string, month: string) =>
    request<DashboardSummary>(
      `/clients/${clientId}/dashboard?competence_month=${encodeURIComponent(month)}`,
    ),
  downloadReportPdf: (clientId: string, month: string) =>
    downloadAuthenticatedFile(
      `/clients/${clientId}/reports/pdf?competence_month=${encodeURIComponent(month)}`,
      `Fechamento_ZweiBPO_${month}.pdf`,
    ),
  downloadReportExcel: (clientId: string, month: string) =>
    downloadAuthenticatedFile(
      `/clients/${clientId}/reports/excel?competence_month=${encodeURIComponent(month)}`,
      `Fechamento_ZweiBPO_${month}.xlsx`,
    ),

  vaultSearch: (data: {
    client_id: string;
    query: string;
    operator: 'AND' | 'OR';
    doc_type?: string;
    competence_month?: string;
  }) => request<VaultSearchResponse>('/vault/search', { method: 'POST', body: JSON.stringify(data) }),
};
