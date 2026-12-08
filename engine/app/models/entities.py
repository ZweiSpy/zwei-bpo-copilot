"""Entidades ORM — Modelo Multi-Tenant Completo (Desktop SQLite ⇄ Supabase PostgreSQL RLS)."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


def _uuid() -> str:
    return str(uuid.uuid4())


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )


class Workspace(Base, TimestampMixin):
    __tablename__ = "workspaces"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_uuid)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    plan_tier: Mapped[str] = mapped_column(String(32), default="saas_office", nullable=False)


class WorkspaceMember(Base, TimestampMixin):
    __tablename__ = "workspace_members"
    __table_args__ = (
        UniqueConstraint("workspace_id", "email", name="uq_ws_member_email"),
        Index("ix_ws_members_email", "email"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_uuid)
    workspace_id: Mapped[str] = mapped_column(String(64), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False)
    user_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    email: Mapped[str] = mapped_column(String(180), nullable=False)
    full_name: Mapped[str] = mapped_column(String(160), default="", nullable=False)
    role: Mapped[str] = mapped_column(String(24), default="analyst", nullable=False)  # owner | analyst | viewer
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class Client(Base, TimestampMixin):
    __tablename__ = "clients"
    __table_args__ = (Index("ix_clients_workspace", "workspace_id"),)

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_uuid)
    workspace_id: Mapped[str] = mapped_column(String(64), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False)
    name: Mapped[str] = mapped_column(String(180), nullable=False)
    cnpj: Mapped[str] = mapped_column(String(32), default="", nullable=False)
    erp_type: Mapped[str] = mapped_column(String(32), default="olist", nullable=False)  # olist | vhsys | vhsys_sheet | none
    status: Mapped[str] = mapped_column(String(24), default="active", nullable=False)
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)

    bank_accounts: Mapped[list["BankAccount"]] = relationship(
        back_populates="client", cascade="all, delete-orphan"
    )
    categories: Mapped[list["Category"]] = relationship(
        back_populates="client", cascade="all, delete-orphan"
    )


class ClientErpConnection(Base, TimestampMixin):
    __tablename__ = "client_erp_connections"
    __table_args__ = (UniqueConstraint("client_id", "provider", name="uq_client_erp_provider"),)

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_uuid)
    workspace_id: Mapped[str] = mapped_column(String(64), nullable=False)
    client_id: Mapped[str] = mapped_column(String(64), ForeignKey("clients.id", ondelete="CASCADE"), nullable=False)
    provider: Mapped[str] = mapped_column(String(32), nullable=False)  # olist | vhsys
    auth_mode: Mapped[str] = mapped_column(String(32), default="oauth2", nullable=False)  # oauth2 | token_pair
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    encrypted_credentials: Mapped[str] = mapped_column(Text, default="", nullable=False)
    token_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    default_erp_account_id: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    default_erp_account_name: Mapped[str] = mapped_column(String(160), default="", nullable=False)
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status_message: Mapped[str] = mapped_column(Text, default="", nullable=False)


class ErpAccountMapping(Base, TimestampMixin):
    __tablename__ = "erp_account_mappings"
    __table_args__ = (
        UniqueConstraint("client_id", "erp_provider", "mapping_type", "local_id", name="uq_erp_mapping_local"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_uuid)
    workspace_id: Mapped[str] = mapped_column(String(64), nullable=False)
    client_id: Mapped[str] = mapped_column(String(64), ForeignKey("clients.id", ondelete="CASCADE"), nullable=False)
    erp_provider: Mapped[str] = mapped_column(String(32), nullable=False)
    mapping_type: Mapped[str] = mapped_column(String(32), nullable=False)  # bank_account | category
    local_id: Mapped[str] = mapped_column(String(64), nullable=False)
    remote_id: Mapped[str] = mapped_column(String(120), nullable=False)
    remote_name: Mapped[str] = mapped_column(String(180), default="", nullable=False)


class BankAccount(Base, TimestampMixin):
    __tablename__ = "bank_accounts"
    __table_args__ = (Index("ix_bank_accounts_ws_client", "workspace_id", "client_id"),)

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_uuid)
    workspace_id: Mapped[str] = mapped_column(String(64), nullable=False)
    client_id: Mapped[str] = mapped_column(String(64), ForeignKey("clients.id", ondelete="CASCADE"), nullable=False)
    bank_name: Mapped[str] = mapped_column(String(120), nullable=False)
    agency: Mapped[str] = mapped_column(String(32), default="", nullable=False)
    account_number: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    initial_balance: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)

    client: Mapped["Client"] = relationship(back_populates="bank_accounts")


class Category(Base, TimestampMixin):
    __tablename__ = "categories"
    __table_args__ = (
        Index("ix_categories_ws_client", "workspace_id", "client_id"),
        UniqueConstraint("client_id", "name", "type", name="uq_category_client_name_type"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_uuid)
    workspace_id: Mapped[str] = mapped_column(String(64), nullable=False)
    client_id: Mapped[str] = mapped_column(String(64), ForeignKey("clients.id", ondelete="CASCADE"), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    type: Mapped[str] = mapped_column(String(16), nullable=False)
    dre_group: Mapped[str] = mapped_column(String(64), default="Despesas Operacionais", nullable=False)
    color: Mapped[str] = mapped_column(String(24), default="#22D3EE", nullable=False)

    client: Mapped["Client"] = relationship(back_populates="categories")


class CategoryRule(Base, TimestampMixin):
    __tablename__ = "category_rules"
    __table_args__ = (
        Index("ix_category_rules_ws_client", "workspace_id", "client_id"),
        UniqueConstraint("client_id", "merchant_pattern", "direction", name="uq_rule_client_pattern_dir"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_uuid)
    workspace_id: Mapped[str] = mapped_column(String(64), nullable=False)
    client_id: Mapped[str] = mapped_column(String(64), ForeignKey("clients.id", ondelete="CASCADE"), nullable=False)
    merchant_pattern: Mapped[str] = mapped_column(String(180), nullable=False)
    direction: Mapped[str] = mapped_column(String(16), default="debit", nullable=False)
    category_id: Mapped[str] = mapped_column(String(64), ForeignKey("categories.id", ondelete="CASCADE"), nullable=False)
    source: Mapped[str] = mapped_column(String(24), default="learned", nullable=False)
    hit_count: Mapped[int] = mapped_column(Integer, default=1, nullable=False)


class Document(Base, TimestampMixin):
    __tablename__ = "documents"
    __table_args__ = (
        Index("ix_documents_ws_client_month", "workspace_id", "client_id", "competence_month"),
        UniqueConstraint("client_id", "sha256_hash", name="uq_documents_client_sha256"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_uuid)
    workspace_id: Mapped[str] = mapped_column(String(64), nullable=False)
    client_id: Mapped[str] = mapped_column(String(64), ForeignKey("clients.id", ondelete="CASCADE"), nullable=False)
    competence_month: Mapped[str] = mapped_column(String(7), nullable=False)
    doc_type: Mapped[str] = mapped_column(String(32), nullable=False)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(120), default="application/octet-stream", nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    sha256_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    storage_key: Mapped[str] = mapped_column(String(512), nullable=False)
    extracted_text: Mapped[str] = mapped_column(Text, default="", nullable=False)
    extracted_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    parsed_amount: Mapped[float | None] = mapped_column(Float, nullable=True)
    parsed_date: Mapped[str | None] = mapped_column(String(10), nullable=True)
    parsed_counterparty: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    parsed_cpf_cnpj: Mapped[str] = mapped_column(String(32), default="", nullable=False)
    ocr_used: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class BankTransaction(Base, TimestampMixin):
    __tablename__ = "bank_transactions"
    __table_args__ = (
        Index("ix_bank_tx_ws_client_month", "workspace_id", "client_id", "competence_month"),
        UniqueConstraint("bank_account_id", "fingerprint_hash", name="uq_tx_account_fingerprint"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_uuid)
    workspace_id: Mapped[str] = mapped_column(String(64), nullable=False)
    client_id: Mapped[str] = mapped_column(String(64), ForeignKey("clients.id", ondelete="CASCADE"), nullable=False)
    bank_account_id: Mapped[str] = mapped_column(String(64), ForeignKey("bank_accounts.id", ondelete="CASCADE"), nullable=False)
    competence_month: Mapped[str] = mapped_column(String(7), nullable=False)
    date: Mapped[str] = mapped_column(String(10), nullable=False)
    amount: Mapped[float] = mapped_column(Float, nullable=False)
    direction: Mapped[str] = mapped_column(String(16), nullable=False)
    raw_description: Mapped[str] = mapped_column(Text, nullable=False)
    clean_description: Mapped[str] = mapped_column(String(255), nullable=False)
    merchant_pattern: Mapped[str] = mapped_column(String(180), default="", nullable=False)
    category_id: Mapped[str | None] = mapped_column(String(64), ForeignKey("categories.id", ondelete="SET NULL"), nullable=True)
    category_confidence: Mapped[str] = mapped_column(String(24), default="unclassified", nullable=False)
    fitid: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    fingerprint_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    source_document_id: Mapped[str | None] = mapped_column(String(64), ForeignKey("documents.id", ondelete="SET NULL"), nullable=True)


class ErpEntry(Base, TimestampMixin):
    __tablename__ = "erp_entries"
    __table_args__ = (
        Index("ix_erp_entries_ws_client_month", "workspace_id", "client_id", "competence_month"),
        UniqueConstraint("client_id", "source", "fingerprint_hash", name="uq_erp_client_source_fp"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_uuid)
    workspace_id: Mapped[str] = mapped_column(String(64), nullable=False)
    client_id: Mapped[str] = mapped_column(String(64), ForeignKey("clients.id", ondelete="CASCADE"), nullable=False)
    competence_month: Mapped[str] = mapped_column(String(7), nullable=False)
    source: Mapped[str] = mapped_column(String(32), default="olist_api", nullable=False)
    external_id: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    entry_type: Mapped[str] = mapped_column(String(16), nullable=False)
    due_date: Mapped[str] = mapped_column(String(10), nullable=False)
    payment_date: Mapped[str | None] = mapped_column(String(10), nullable=True)
    amount: Mapped[float] = mapped_column(Float, nullable=False)
    counterparty: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    cpf_cnpj: Mapped[str] = mapped_column(String(32), default="", nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="open", nullable=False)
    document_number: Mapped[str] = mapped_column(String(80), default="", nullable=False)
    fingerprint_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    raw_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)


class ReconciliationMatch(Base, TimestampMixin):
    __tablename__ = "reconciliation_matches"
    __table_args__ = (Index("ix_recon_ws_client_month", "workspace_id", "client_id", "competence_month"),)

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_uuid)
    workspace_id: Mapped[str] = mapped_column(String(64), nullable=False)
    client_id: Mapped[str] = mapped_column(String(64), ForeignKey("clients.id", ondelete="CASCADE"), nullable=False)
    competence_month: Mapped[str] = mapped_column(String(7), nullable=False)
    bank_transaction_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("bank_transactions.id", ondelete="CASCADE"), nullable=True
    )
    document_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("documents.id", ondelete="SET NULL"), nullable=True
    )
    erp_entry_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("erp_entries.id", ondelete="SET NULL"), nullable=True
    )
    group_key: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    match_type: Mapped[str] = mapped_column(String(32), default="auto_exact", nullable=False)
    confidence: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    diff_amount: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    approved: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    synced_to_erp: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)


class ErpSyncLog(Base, TimestampMixin):
    __tablename__ = "erp_sync_logs"
    __table_args__ = (Index("ix_erp_sync_logs_match", "reconciliation_match_id", "status"),)

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_uuid)
    workspace_id: Mapped[str] = mapped_column(String(64), nullable=False)
    client_id: Mapped[str] = mapped_column(String(64), ForeignKey("clients.id", ondelete="CASCADE"), nullable=False)
    competence_month: Mapped[str] = mapped_column(String(7), nullable=False)
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    action: Mapped[str] = mapped_column(String(32), nullable=False)  # settle_entry | create_entry
    reconciliation_match_id: Mapped[str] = mapped_column(String(64), nullable=False)
    remote_entry_id: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False)  # success | error | dry_run
    payload_summary: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    response_summary: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    actor_email: Mapped[str] = mapped_column(String(180), default="", nullable=False)


class ClosedMonth(Base, TimestampMixin):
    __tablename__ = "closed_months"
    __table_args__ = (UniqueConstraint("client_id", "competence_month", name="uq_closed_client_month"),)

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_uuid)
    workspace_id: Mapped[str] = mapped_column(String(64), nullable=False)
    client_id: Mapped[str] = mapped_column(String(64), ForeignKey("clients.id", ondelete="CASCADE"), nullable=False)
    competence_month: Mapped[str] = mapped_column(String(7), nullable=False)
    is_locked: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    closed_by_email: Mapped[str] = mapped_column(String(180), default="", nullable=False)
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)


class AuditLog(Base, TimestampMixin):
    __tablename__ = "audit_logs"
    __table_args__ = (Index("ix_audit_logs_ws_created", "workspace_id", "created_at"),)

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_uuid)
    workspace_id: Mapped[str] = mapped_column(String(64), nullable=False)
    client_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    actor_email: Mapped[str] = mapped_column(String(180), default="", nullable=False)
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    target_type: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    target_id: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    details_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
