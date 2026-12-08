"""Wrapper de compatibilidade para sync_olist_entries delegando ao novo Hub ERP Bidirecional."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.entities import Client
from app.models.schemas import OlistSyncResponse
from app.services.erp.olist_connector import OlistConnector as OlistReadOnlyClient
from app.services.erp.sync_orchestrator import pull_and_reconcile_erp

__all__ = ["OlistReadOnlyClient", "sync_olist_entries"]


def sync_olist_entries(
    db: Session,
    workspace_id: str,
    client_id: str,
    competence_month: str,
    mode: str = "auto",
    dry_run: bool = True,
) -> OlistSyncResponse:
    client = db.scalar(select(Client).where(Client.id == client_id, Client.workspace_id == workspace_id))
    if not client:
        raise ValueError("Cliente não encontrado.")
    prov = "demo" if mode == "demo" else ("olist" if mode == "real" else "auto")
    res = pull_and_reconcile_erp(
        db=db,
        workspace_id=workspace_id,
        client=client,
        competence_month=competence_month,
        provider=prov,
        dry_run=dry_run,
        auto_reconcile=False,
    )
    return OlistSyncResponse(
        mode_used="demo" if res.provider_used == "demo" else "real",
        dry_run=res.dry_run,
        fetched_payables=res.fetched_payables,
        fetched_receivables=res.fetched_receivables,
        imported_count=res.imported_count,
        duplicate_count=res.duplicate_count,
        message=res.message,
    )
