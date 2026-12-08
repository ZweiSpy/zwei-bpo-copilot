"""Schemas Pydantic v2 — Contratos REST da API v1 (SaaS + Hub ERP Bidirecional + Evoluções BPO)."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# --- Team & Access (Login Restrito) ---

class MemberCreate(BaseModel):
    email: str = Field(..., min_length=5, max_length=180)
    full_name: str = Field(default="", max_length=160)
    role: Literal["owner", "analyst", "viewer"] = "analyst"
    password: str | None = Field(default=None, min_length=8, max_length=128)


class MemberUpdate(BaseModel):
    full_name: str | None = None
    role: Literal["owner", "analyst", "viewer"] | None = None
    is_active: bool | None = None


class MemberOut(ORMModel):
    id: str
    workspace_id: str
    user_id: str | None
    email: str
    full_name: str
    role: str
    is_active: bool
    created_at: datetime


# --- Clients & Accounts ---

class ClientCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=180)
    cnpj: str = Field(default="", max_length=32)
    erp_type: Literal["olist", "vhsys", "vhsys_sheet", "none"] = "olist"
    notes: str = ""


class ClientUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=180)
    cnpj: str | None = Field(default=None, max_length=32)
    erp_type: Literal["olist", "vhsys", "vhsys_sheet", "none"] | None = None
    status: Literal["active", "inactive"] | None = None
    notes: str | None = None


class BankAccountCreate(BaseModel):
    bank_name: str = Field(..., min_length=2, max_length=120)
    agency: str = ""
    account_number: str = ""
    initial_balance: float = 0.0


class BankAccountOut(ORMModel):
    id: str
    client_id: str
    bank_name: str
    agency: str
    account_number: str
    initial_balance: float
    created_at: datetime


class ClientOut(ORMModel):
    id: str
    workspace_id: str
    name: str
    cnpj: str
    erp_type: str
    status: str
    notes: str
    created_at: datetime
    bank_accounts: list[BankAccountOut] = []


# --- Categories & Rules ---

class CategoryCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    type: Literal["income", "expense"]
    dre_group: str = "Despesas Operacionais"
    color: str = "#22D3EE"


class CategoryOut(ORMModel):
    id: str
    client_id: str
    name: str
    type: str
    dre_group: str
    color: str


class CategoryRuleOut(ORMModel):
    id: str
    client_id: str
    merchant_pattern: str
    direction: str
    category_id: str
    source: str
    hit_count: int
    category_name: str | None = None


class TransactionCategoryUpdate(BaseModel):
    category_id: str | None
    memorize_rule: bool = True
    apply_retroactive: bool = True


# --- Documents & Inbox ---

class DocumentOut(ORMModel):
    id: str
    client_id: str
    competence_month: str
    doc_type: str
    filename: str
    mime_type: str
    size_bytes: int
    sha256_hash: str
    parsed_amount: float | None
    parsed_date: str | None
    parsed_counterparty: str
    parsed_cpf_cnpj: str
    ocr_used: bool
    created_at: datetime


class IngestFileResult(BaseModel):
    filename: str
    status: Literal["imported", "duplicate", "error"]
    doc_type: str = ""
    document_id: str | None = None
    transactions_created: int = 0
    transactions_duplicated: int = 0
    erp_entries_created: int = 0
    ocr_used: bool = False
    message: str = ""


class IngestBatchResponse(BaseModel):
    client_id: str
    competence_month: str
    total_files: int
    imported_count: int
    duplicate_count: int
    error_count: int
    transactions_created: int
    erp_entries_created: int
    results: list[IngestFileResult]


class SignedUploadRequest(BaseModel):
    filename: str = Field(..., min_length=1, max_length=255)
    content_type: str = "application/octet-stream"
    size_bytes: int = Field(default=0, ge=0)


class SignedUploadOut(BaseModel):
    direct_upload_supported: bool
    storage_key: str = ""
    signed_url: str = ""
    token: str = ""


class UploadedStorageItem(BaseModel):
    storage_key: str = Field(..., min_length=3, max_length=512)
    filename: str = Field(..., min_length=1, max_length=255)
    mime_type: str = "application/octet-stream"


class IngestUploadedBatchRequest(BaseModel):
    competence_month: str = Field(..., pattern=r"^\d{4}-\d{2}$")
    bank_account_id: str | None = None
    doc_type_hint: str | None = None
    uploaded_items: list[UploadedStorageItem] = Field(..., min_length=1, max_length=100)


# --- Transactions ---

class BankTransactionOut(ORMModel):
    id: str
    client_id: str
    bank_account_id: str
    competence_month: str
    date: str
    amount: float
    direction: str
    raw_description: str
    clean_description: str
    merchant_pattern: str
    category_id: str | None
    category_name: str | None = None
    category_dre_group: str | None = None
    category_confidence: str
    source_document_id: str | None


# --- Hub ERP Bidirecional (Olist OAuth 2.0 + VHSYS API v2 + De/Para + Push) ---

class ErpEntryOut(ORMModel):
    id: str
    client_id: str
    competence_month: str
    source: str
    external_id: str
    entry_type: str
    due_date: str
    payment_date: str | None
    amount: float
    counterparty: str
    cpf_cnpj: str
    description: str
    status: str
    document_number: str


class ErpConnectionSaveRequest(BaseModel):
    provider: Literal["olist", "vhsys"]
    # Olist OAuth2 ou token manual
    client_id_oauth: str = ""
    client_secret_oauth: str = ""
    access_token: str = ""
    refresh_token: str = ""
    # VHSYS API v2
    vhsys_access_token: str = ""
    vhsys_secret_token: str = ""
    # Padrão de baixa
    default_erp_account_id: str = ""
    default_erp_account_name: str = ""


class ErpConnectionStatusOut(BaseModel):
    provider: str
    configured: bool
    auth_mode: str = ""
    is_active: bool = False
    default_erp_account_id: str = ""
    default_erp_account_name: str = ""
    last_sync_at: datetime | None = None
    status_message: str = ""
    oauth_authorize_url: str = ""


class ErpMappingUpsert(BaseModel):
    erp_provider: Literal["olist", "vhsys"]
    mapping_type: Literal["bank_account", "category"]
    local_id: str
    remote_id: str
    remote_name: str = ""


class ErpMappingOut(ORMModel):
    id: str
    client_id: str
    erp_provider: str
    mapping_type: str
    local_id: str
    remote_id: str
    remote_name: str


class OlistSyncRequest(BaseModel):
    competence_month: str = Field(..., pattern=r"^\d{4}-\d{2}$")
    mode: Literal["auto", "demo", "real"] = "auto"
    dry_run: bool = True


class OlistSyncResponse(BaseModel):
    mode_used: str
    dry_run: bool
    fetched_payables: int
    fetched_receivables: int
    imported_count: int
    duplicate_count: int
    message: str


class ErpSyncRequest(BaseModel):
    provider: Literal["auto", "olist", "vhsys", "demo"] = "auto"
    competence_month: str = Field(..., pattern=r"^\d{4}-\d{2}$")
    dry_run: bool = False
    auto_reconcile: bool = True
    tolerance_amount: float = 0.05
    tolerance_days: int = 2


class ErpSyncResponse(BaseModel):
    provider_used: str
    dry_run: bool
    fetched_payables: int
    fetched_receivables: int
    imported_count: int
    duplicate_count: int
    reconciled: bool = False
    message: str


class ErpPushPreviewItem(BaseModel):
    match_id: str
    action: Literal["settle_entry", "create_entry", "skip_already_synced", "skip_incomplete"]
    description: str
    amount: float
    date: str
    remote_entry_id: str = ""
    target_account_remote_id: str = ""
    target_category_remote_id: str = ""
    fee_or_diff: float = 0.0
    ready: bool = True
    reason: str = ""


class ErpPushResponse(BaseModel):
    provider: str
    dry_run: bool
    settle_ready_count: int
    create_ready_count: int
    skipped_count: int
    executed_success_count: int = 0
    executed_error_count: int = 0
    items: list[ErpPushPreviewItem]
    message: str


class ErpPushExecuteRequest(BaseModel):
    provider: Literal["auto", "olist", "vhsys", "demo"] = "auto"
    competence_month: str = Field(..., pattern=r"^\d{4}-\d{2}$")
    dry_run: bool = True
    allow_create_missing_entries: bool = True
    match_ids: list[str] | None = None


# --- Reconciliation & N:1 Grouping ---

class ReconciliationRunRequest(BaseModel):
    competence_month: str = Field(..., pattern=r"^\d{4}-\d{2}$")
    tolerance_amount: float = Field(default=0.05, ge=0.0, le=500.0)
    tolerance_days: int = Field(default=2, ge=0, le=30)
    receipt_required_min_amount: float = Field(default=250.0, ge=0.0)


class GroupMatchRequest(BaseModel):
    competence_month: str = Field(..., pattern=r"^\d{4}-\d{2}$")
    bank_transaction_id: str
    erp_entry_ids: list[str] = Field(..., min_length=1)
    notes: str = "Conciliação agrupada N:1 aprovada pelo analista."


class ReconciliationItemOut(BaseModel):
    id: str
    group_key: str = ""
    status: str
    match_type: str
    confidence: float
    diff_amount: float
    approved: bool
    synced_to_erp: bool = False
    notes: str
    bank_transaction: BankTransactionOut | None = None
    document: DocumentOut | None = None
    erp_entry: ErpEntryOut | None = None


class ReconciliationSummaryOut(BaseModel):
    client_id: str
    competence_month: str
    is_month_locked: bool = False
    matched_count: int
    divergent_count: int
    orphan_count: int
    approved_count: int
    synced_count: int = 0
    reconciliation_rate: float
    pendency_whatsapp_text: str
    items: list[ReconciliationItemOut]


class ManualMatchUpdate(BaseModel):
    status: Literal["matched", "divergent", "orphan"] | None = None
    document_id: str | None = None
    erp_entry_id: str | None = None
    approved: bool | None = None
    notes: str | None = None


# --- Month Lock & Audit Logs ---

class MonthLockRequest(BaseModel):
    competence_month: str = Field(..., pattern=r"^\d{4}-\d{2}$")
    lock: bool = True
    notes: str = ""


class MonthLockOut(BaseModel):
    client_id: str
    competence_month: str
    is_locked: bool
    closed_by_email: str = ""
    notes: str = ""


class AuditLogOut(ORMModel):
    id: str
    client_id: str | None
    actor_email: str
    action: str
    target_type: str
    target_id: str
    details_json: str
    created_at: datetime


# --- Vault Search ---

class VaultSearchRequest(BaseModel):
    client_id: str
    query: str = ""
    operator: Literal["AND", "OR"] = "AND"
    doc_type: str | None = None
    competence_month: str | None = None


class VaultSearchHit(BaseModel):
    document_id: str
    filename: str
    doc_type: str
    competence_month: str
    parsed_date: str | None
    parsed_amount: float | None
    parsed_counterparty: str
    parsed_cpf_cnpj: str
    ocr_used: bool
    matched_terms: list[str]
    snippet: str


class VaultSearchResponse(BaseModel):
    total_hits: int
    terms: list[str]
    operator: str
    hits: list[VaultSearchHit]


# --- Dashboard, Agenda Matinal & Reports ---

class CategorySummaryItem(BaseModel):
    category_id: str | None
    category_name: str
    dre_group: str
    type: str
    total: float
    count: int


class UpcomingScheduleOut(BaseModel):
    overdue_count: int
    overdue_total: float
    due_today_count: int
    due_today_total: float
    next_7_days_count: int
    next_7_days_total: float
    morning_whatsapp_text: str
    items: list[ErpEntryOut]


class DashboardSummaryOut(BaseModel):
    client_id: str
    client_name: str
    competence_month: str
    is_month_locked: bool = False
    total_income: float
    total_expense: float
    net_result: float
    margin_pct: float
    estimated_balance: float
    transactions_count: int
    unclassified_count: int
    documents_count: int
    erp_entries_count: int
    matched_count: int
    divergent_count: int
    orphan_count: int
    reconciliation_rate: float
    dre_groups: dict[str, float]
    by_category: list[CategorySummaryItem]
    upcoming_schedule: UpcomingScheduleOut | None = None
    portfolio_thermometer: list[dict[str, Any]]
