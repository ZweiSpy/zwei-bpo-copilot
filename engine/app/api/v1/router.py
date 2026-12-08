"""Rotas REST API v1 — Zwei BPO Copilot Online (Auth Restrito + Hub ERP Bidirecional + Evoluções BPO)."""

from __future__ import annotations

import os
from typing import Any

import httpx
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile
from fastapi.responses import FileResponse, RedirectResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.auth import (
    RequestContext,
    get_current_context,
    require_owner_role,
    require_write_role,
)
from app.core.config import settings
from app.core.crypto import decrypt_credentials, encrypt_credentials
from app.core.database import check_database_connectivity, get_db
from app.core.storage import storage_adapter
from app.models.entities import (
    AuditLog,
    BankAccount,
    BankTransaction,
    Category,
    CategoryRule,
    Client,
    ClientErpConnection,
    Document,
    ErpAccountMapping,
    ErpEntry,
    ReconciliationMatch,
    Workspace,
    WorkspaceMember,
)
from app.models.schemas import (
    AuditLogOut,
    BankAccountCreate,
    BankAccountOut,
    BankTransactionOut,
    CategoryCreate,
    CategoryOut,
    CategoryRuleOut,
    ClientCreate,
    ClientOut,
    ClientUpdate,
    DashboardSummaryOut,
    DocumentOut,
    ErpConnectionSaveRequest,
    ErpConnectionStatusOut,
    ErpEntryOut,
    ErpMappingOut,
    ErpMappingUpsert,
    ErpPushExecuteRequest,
    ErpPushResponse,
    ErpSyncRequest,
    ErpSyncResponse,
    GroupMatchRequest,
    IngestBatchResponse,
    IngestUploadedBatchRequest,
    ManualMatchUpdate,
    MemberCreate,
    MemberOut,
    MemberUpdate,
    MonthLockOut,
    MonthLockRequest,
    OlistSyncRequest,
    OlistSyncResponse,
    ReconciliationRunRequest,
    ReconciliationSummaryOut,
    SignedUploadOut,
    SignedUploadRequest,
    TransactionCategoryUpdate,
    VaultSearchRequest,
    VaultSearchResponse,
)
from app.services.categorization.rule_engine import learn_category_rule, seed_default_categories
from app.services.erp.olist_client import OlistReadOnlyClient, sync_olist_entries
from app.services.erp.olist_connector import exchange_olist_code_for_tokens, verify_oauth_state
from app.services.erp.sync_orchestrator import (
    get_client_erp_statuses,
    preview_or_execute_erp_push,
    pull_and_reconcile_erp,
    resolve_connector,
    save_client_erp_connection,
)
from app.services.governance_service import (
    assert_month_unlocked,
    get_month_lock_record,
    is_month_locked,
    record_audit_log,
    set_month_lock,
)
from app.services.inbox_service import ingest_files_batch
from app.services.reconciliation.matcher import (
    build_reconciliation_summary,
    create_grouped_match,
    run_reconciliation,
)
from app.services.reports.dashboard_service import build_dashboard_summary
from app.services.vault.search_engine import search_vault

router = APIRouter(prefix="/api/v1")


def _ensure_workspace(db: Session, ctx: RequestContext) -> Workspace:
    ws = db.scalar(select(Workspace).where(Workspace.id == ctx.workspace_id))
    if not ws:
        ws = Workspace(
            id=ctx.workspace_id,
            name=settings.local_workspace_name,
            plan_tier="local_mvp" if ctx.mode == "desktop" else "saas_office",
        )
        db.add(ws)
        db.commit()
    return ws


def _require_client(db: Session, ctx: RequestContext, client_id: str) -> Client:
    client = db.scalar(select(Client).where(Client.id == client_id, Client.workspace_id == ctx.workspace_id))
    if not client:
        raise HTTPException(status_code=404, detail="Empresa-cliente não encontrada neste workspace.")
    return client


# ==============================================================================
# Sistema, Config Pública & Perfil Autenticado
# ==============================================================================

@router.get("/public/config")
@router.get("/auth/config")
def public_config() -> dict[str, Any]:
    """Retorna apenas metadados públicos seguros para inicializar a tela de Login."""
    return {
        "app": settings.app_name,
        "version": settings.app_version,
        "mode": settings.app_mode,
        "auth_required": settings.app_mode == "saas",
        "supabase_url": settings.supabase_url,
        "supabase_anon_key": settings.supabase_anon_key,
        "direct_upload_enabled": bool(
            settings.app_mode == "saas"
            and settings.supabase_url.strip()
            and settings.supabase_service_role_key.strip()
        ),
    }


@router.get("/public/health")
def public_health() -> dict[str, Any]:
    """Diagnóstico público sem segredos para validar deploy Vercel + Supabase."""
    db_diag = check_database_connectivity()
    return {
        "status": "ok" if db_diag.get("reachable") else "degraded",
        "app": settings.app_name,
        "version": settings.app_version,
        "mode": settings.app_mode,
        "auth_required": settings.app_mode == "saas",
        "supabase_auth_configured": bool(settings.supabase_url.strip() and settings.supabase_anon_key.strip()),
        "storage_cloud_configured": bool(settings.supabase_url.strip() and settings.supabase_service_role_key.strip()),
        "db_reachable": bool(db_diag.get("reachable")),
        "db_backend": db_diag.get("backend"),
        "db_schema_ready": bool(db_diag.get("schema_ready")),
        "warning": str(db_diag.get("warning") or ""),
    }


@router.get("/health")
def health(ctx: RequestContext = Depends(get_current_context)) -> dict[str, Any]:
    olist = OlistReadOnlyClient()
    return {
        "status": "ok",
        "app": settings.app_name,
        "version": settings.app_version,
        "mode": ctx.mode,
        "workspace_id": ctx.workspace_id,
        "user_email": ctx.email,
        "user_role": ctx.role,
        "olist_configured": olist.is_configured,
        "olist_dry_run_default": settings.olist_dry_run,
        "olist_redirect_uri": settings.resolved_olist_redirect_uri,
    }


# ==============================================================================
# Equipe & Acessos (Allowlist Fechada + Criação de Senha no Supabase Auth)
# ==============================================================================

@router.get("/team/members", response_model=list[MemberOut])
def list_team_members(
    db: Session = Depends(get_db),
    ctx: RequestContext = Depends(get_current_context),
) -> list[WorkspaceMember]:
    _ensure_workspace(db, ctx)
    return list(
        db.scalars(
            select(WorkspaceMember)
            .where(WorkspaceMember.workspace_id == ctx.workspace_id)
            .order_by(WorkspaceMember.created_at.asc())
        ).all()
    )


@router.post("/team/members", response_model=MemberOut, status_code=201)
def add_team_member(
    payload: MemberCreate,
    db: Session = Depends(get_db),
    ctx: RequestContext = Depends(get_current_context),
) -> WorkspaceMember:
    require_owner_role(ctx)
    _ensure_workspace(db, ctx)
    email = payload.email.strip().lower()

    existing = db.scalar(
        select(WorkspaceMember).where(
            WorkspaceMember.workspace_id == ctx.workspace_id,
            func.lower(WorkspaceMember.email) == email,
        )
    )
    if existing:
        raise HTTPException(status_code=409, detail="Este e-mail já faz parte da equipe do escritório.")

    created_uid: str | None = None
    # Se estiver em modo SaaS com SUPABASE_SERVICE_ROLE_KEY e senha informada, já cria a conta no Supabase Auth!
    if payload.password and settings.supabase_url.strip() and settings.supabase_service_role_key.strip():
        admin_url = f"{settings.supabase_url.rstrip('/')}/auth/v1/admin/users"
        headers = {
            "apikey": settings.supabase_service_role_key.strip(),
            "Authorization": f"Bearer {settings.supabase_service_role_key.strip()}",
            "Content-Type": "application/json",
        }
        body = {
            "email": email,
            "password": payload.password,
            "email_confirm": True,
            "user_metadata": {"full_name": payload.full_name.strip()},
        }
        with httpx.Client(timeout=15.0) as client:
            resp = client.post(admin_url, headers=headers, json=body)
            if resp.status_code in (200, 201):
                created_uid = str(resp.json().get("id") or "") or None
            elif resp.status_code != 422:
                raise HTTPException(status_code=400, detail=f"Erro ao criar senha no Supabase Auth: {resp.text}")

    member = WorkspaceMember(
        workspace_id=ctx.workspace_id,
        user_id=created_uid,
        email=email,
        full_name=payload.full_name.strip(),
        role=payload.role,
        is_active=True,
    )
    db.add(member)
    record_audit_log(
        db,
        ctx.workspace_id,
        ctx.email,
        "team_member_added",
        "workspace_member",
        email,
        {"role": payload.role},
    )
    db.commit()
    db.refresh(member)
    return member


@router.patch("/team/members/{member_id}", response_model=MemberOut)
def update_team_member(
    member_id: str,
    payload: MemberUpdate,
    db: Session = Depends(get_db),
    ctx: RequestContext = Depends(get_current_context),
) -> WorkspaceMember:
    require_owner_role(ctx)
    member = db.scalar(
        select(WorkspaceMember).where(
            WorkspaceMember.id == member_id,
            WorkspaceMember.workspace_id == ctx.workspace_id,
        )
    )
    if not member:
        raise HTTPException(status_code=404, detail="Membro não encontrado.")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(member, k, v)
    record_audit_log(db, ctx.workspace_id, ctx.email, "team_member_updated", "workspace_member", member.email, payload.model_dump(exclude_unset=True))
    db.commit()
    db.refresh(member)
    return member


@router.delete("/team/members/{member_id}", status_code=204)
def delete_team_member(
    member_id: str,
    db: Session = Depends(get_db),
    ctx: RequestContext = Depends(get_current_context),
) -> Response:
    require_owner_role(ctx)
    member = db.scalar(
        select(WorkspaceMember).where(
            WorkspaceMember.id == member_id,
            WorkspaceMember.workspace_id == ctx.workspace_id,
        )
    )
    if not member:
        raise HTTPException(status_code=404, detail="Membro não encontrado.")
    if member.email.lower() == ctx.email.lower():
        raise HTTPException(status_code=400, detail="Você não pode remover seu próprio usuário Owner.")
    db.delete(member)
    record_audit_log(db, ctx.workspace_id, ctx.email, "team_member_deleted", "workspace_member", member.email)
    db.commit()
    return Response(status_code=204)


# ==============================================================================
# Demo Piloto Elite Rodas
# ==============================================================================

@router.post("/demo/seed-elite-rodas")
def seed_demo(
    competence_month: str = Query(default="2026-11", pattern=r"^\d{4}-\d{2}$"),
    db: Session = Depends(get_db),
    ctx: RequestContext = Depends(get_current_context),
) -> dict[str, Any]:
    require_write_role(ctx)
    _ensure_workspace(db, ctx)
    from app.services.demo_seed import seed_elite_rodas_demo

    res = seed_elite_rodas_demo(db, storage_adapter, ctx.workspace_id, competence_month)
    record_audit_log(db, ctx.workspace_id, ctx.email, "demo_seeded", "client", str(res.get("client_id", "")), res, commit=True)
    return res


# ==============================================================================
# Módulo 1 — Carteira Multi-Cliente, Contas Bancárias & Plano de Contas
# ==============================================================================

@router.get("/clients", response_model=list[ClientOut])
def list_clients(
    db: Session = Depends(get_db),
    ctx: RequestContext = Depends(get_current_context),
) -> list[Client]:
    _ensure_workspace(db, ctx)
    return list(
        db.scalars(select(Client).where(Client.workspace_id == ctx.workspace_id).order_by(Client.name.asc())).all()
    )


@router.post("/clients", response_model=ClientOut, status_code=201)
def create_client(
    payload: ClientCreate,
    db: Session = Depends(get_db),
    ctx: RequestContext = Depends(get_current_context),
) -> Client:
    require_write_role(ctx)
    _ensure_workspace(db, ctx)
    client = Client(
        workspace_id=ctx.workspace_id,
        name=payload.name.strip(),
        cnpj=payload.cnpj.strip(),
        erp_type=payload.erp_type,
        notes=payload.notes.strip(),
    )
    db.add(client)
    db.flush()
    seed_default_categories(db, ctx.workspace_id, client.id)
    record_audit_log(db, ctx.workspace_id, ctx.email, "client_created", "client", client.id, {"name": client.name}, client_id=client.id)
    db.commit()
    db.refresh(client)
    return client


@router.patch("/clients/{client_id}", response_model=ClientOut)
def update_client(
    client_id: str,
    payload: ClientUpdate,
    db: Session = Depends(get_db),
    ctx: RequestContext = Depends(get_current_context),
) -> Client:
    require_write_role(ctx)
    client = _require_client(db, ctx, client_id)
    for field, val in payload.model_dump(exclude_unset=True).items():
        setattr(client, field, val)
    db.commit()
    db.refresh(client)
    return client


@router.delete("/clients/{client_id}", status_code=204)
def delete_client(
    client_id: str,
    db: Session = Depends(get_db),
    ctx: RequestContext = Depends(get_current_context),
) -> Response:
    require_owner_role(ctx)
    client = _require_client(db, ctx, client_id)
    record_audit_log(db, ctx.workspace_id, ctx.email, "client_deleted", "client", client.id, {"name": client.name})
    db.delete(client)
    db.commit()
    return Response(status_code=204)


@router.post("/clients/{client_id}/accounts", response_model=BankAccountOut, status_code=201)
def create_bank_account(
    client_id: str,
    payload: BankAccountCreate,
    db: Session = Depends(get_db),
    ctx: RequestContext = Depends(get_current_context),
) -> BankAccount:
    require_write_role(ctx)
    _require_client(db, ctx, client_id)
    acc = BankAccount(
        workspace_id=ctx.workspace_id,
        client_id=client_id,
        bank_name=payload.bank_name.strip(),
        agency=payload.agency.strip(),
        account_number=payload.account_number.strip(),
        initial_balance=payload.initial_balance,
    )
    db.add(acc)
    db.commit()
    db.refresh(acc)
    return acc


@router.get("/clients/{client_id}/categories", response_model=list[CategoryOut])
def list_categories(
    client_id: str,
    db: Session = Depends(get_db),
    ctx: RequestContext = Depends(get_current_context),
) -> list[Category]:
    _require_client(db, ctx, client_id)
    cats = seed_default_categories(db, ctx.workspace_id, client_id)
    db.commit()
    return sorted(cats, key=lambda c: (c.type, c.dre_group, c.name))


@router.post("/clients/{client_id}/categories", response_model=CategoryOut, status_code=201)
def create_category(
    client_id: str,
    payload: CategoryCreate,
    db: Session = Depends(get_db),
    ctx: RequestContext = Depends(get_current_context),
) -> Category:
    require_write_role(ctx)
    _require_client(db, ctx, client_id)
    cat = Category(
        workspace_id=ctx.workspace_id,
        client_id=client_id,
        name=payload.name.strip(),
        type=payload.type,
        dre_group=payload.dre_group.strip(),
        color=payload.color.strip(),
    )
    db.add(cat)
    db.commit()
    db.refresh(cat)
    return cat


# ==============================================================================
# Módulo 2 — Caixa de Entrada Universal & Documentos
# ==============================================================================

@router.post("/clients/{client_id}/inbox/ingest", response_model=IngestBatchResponse)
async def ingest_inbox(
    client_id: str,
    competence_month: str = Form(..., pattern=r"^\d{4}-\d{2}$"),
    bank_account_id: str | None = Form(default=None),
    doc_type_hint: str | None = Form(default=None),
    files: list[UploadFile] = File(...),
    db: Session = Depends(get_db),
    ctx: RequestContext = Depends(get_current_context),
) -> IngestBatchResponse:
    require_write_role(ctx)
    _require_client(db, ctx, client_id)
    assert_month_unlocked(db, ctx.workspace_id, client_id, competence_month)
    seed_default_categories(db, ctx.workspace_id, client_id)
    db.commit()

    file_tuples: list[tuple[str, str, bytes]] = []
    for f in files:
        content = await f.read()
        file_tuples.append((f.filename or "arquivo", f.content_type or "application/octet-stream", content))

    res = ingest_files_batch(
        db=db,
        storage=storage_adapter,
        workspace_id=ctx.workspace_id,
        client_id=client_id,
        competence_month=competence_month,
        files=file_tuples,
        bank_account_id=bank_account_id or None,
        doc_type_hint=doc_type_hint or None,
    )
    record_audit_log(
        db,
        ctx.workspace_id,
        ctx.email,
        "inbox_batch_ingested",
        "client",
        client_id,
        {"month": competence_month, "imported": res.imported_count, "duplicates": res.duplicate_count},
        client_id=client_id,
        commit=True,
    )
    return res


@router.post("/clients/{client_id}/inbox/upload-url", response_model=SignedUploadOut)
def create_inbox_signed_upload_url(
    client_id: str,
    payload: SignedUploadRequest,
    db: Session = Depends(get_db),
    ctx: RequestContext = Depends(get_current_context),
) -> SignedUploadOut:
    """Gera Signed Upload URL no Supabase Storage para contornar o limite HTTP de 4.5 MB da Vercel."""
    require_write_role(ctx)
    _require_client(db, ctx, client_id)
    try:
        signed = storage_adapter.create_signed_upload_url(ctx.workspace_id, client_id, payload.filename)
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Não foi possível gerar URL de upload direto no Supabase Storage: {exc}",
        ) from exc

    if not signed:
        return SignedUploadOut(direct_upload_supported=False)
    return SignedUploadOut(
        direct_upload_supported=True,
        storage_key=signed["storage_key"],
        signed_url=signed["signed_url"],
        token=signed.get("token", ""),
    )


@router.post("/clients/{client_id}/inbox/ingest-uploaded", response_model=IngestBatchResponse)
def ingest_uploaded_from_storage(
    client_id: str,
    payload: IngestUploadedBatchRequest,
    db: Session = Depends(get_db),
    ctx: RequestContext = Depends(get_current_context),
) -> IngestBatchResponse:
    """Processa arquivos (ou pacotes .ZIP) enviados diretamente ao bucket privado via Signed URL."""
    require_write_role(ctx)
    _require_client(db, ctx, client_id)
    assert_month_unlocked(db, ctx.workspace_id, client_id, payload.competence_month)
    seed_default_categories(db, ctx.workspace_id, client_id)
    db.commit()

    allowed_prefix = f"{ctx.workspace_id}/{client_id}/"
    file_tuples: list[tuple[str, str, bytes]] = []
    staging_keys_to_cleanup: list[str] = []

    for item in payload.uploaded_items:
        if not item.storage_key.startswith(allowed_prefix) or ".." in item.storage_key:
            raise HTTPException(status_code=403, detail="Chave de storage inválida para este cliente.")
        try:
            raw_bytes = storage_adapter.read_bytes(item.storage_key)
        except Exception as exc:
            raise HTTPException(
                status_code=400,
                detail=f"Não foi possível ler '{item.filename}' do Storage ({exc}).",
            ) from exc
        file_tuples.append((item.filename, item.mime_type, raw_bytes))
        if "/uploads/" in item.storage_key:
            staging_keys_to_cleanup.append(item.storage_key)

    res = ingest_files_batch(
        db=db,
        storage=storage_adapter,
        workspace_id=ctx.workspace_id,
        client_id=client_id,
        competence_month=payload.competence_month,
        files=file_tuples,
        bank_account_id=payload.bank_account_id or None,
        doc_type_hint=payload.doc_type_hint or None,
    )

    for temp_key in staging_keys_to_cleanup:
        try:
            storage_adapter.delete(temp_key)
        except Exception:
            pass

    record_audit_log(
        db,
        ctx.workspace_id,
        ctx.email,
        "inbox_direct_storage_ingested",
        "client",
        client_id,
        {"month": payload.competence_month, "imported": res.imported_count, "duplicates": res.duplicate_count},
        client_id=client_id,
        commit=True,
    )
    return res


@router.get("/clients/{client_id}/documents", response_model=list[DocumentOut])
def list_documents(
    client_id: str,
    competence_month: str | None = Query(default=None),
    doc_type: str | None = Query(default=None),
    db: Session = Depends(get_db),
    ctx: RequestContext = Depends(get_current_context),
) -> list[Document]:
    _require_client(db, ctx, client_id)
    stmt = select(Document).where(Document.workspace_id == ctx.workspace_id, Document.client_id == client_id)
    if competence_month and competence_month != "all":
        stmt = stmt.where(Document.competence_month == competence_month)
    if doc_type and doc_type != "all":
        stmt = stmt.where(Document.doc_type == doc_type)
    return list(db.scalars(stmt.order_by(Document.created_at.desc())).all())


@router.get("/documents/{document_id}/download")
def download_document(
    document_id: str,
    db: Session = Depends(get_db),
    ctx: RequestContext = Depends(get_current_context),
):
    doc = db.scalar(select(Document).where(Document.id == document_id, Document.workspace_id == ctx.workspace_id))
    if not doc:
        raise HTTPException(status_code=404, detail="Documento não encontrado.")
    local_path = storage_adapter.resolve_local_path(doc.storage_key)
    if local_path:
        return FileResponse(path=str(local_path), filename=doc.filename, media_type=doc.mime_type)
    raw = storage_adapter.read_bytes(doc.storage_key)
    return Response(
        content=raw,
        media_type=doc.mime_type,
        headers={"Content-Disposition": f'attachment; filename="{doc.filename}"'},
    )


@router.post("/documents/{document_id}/open-local")
def open_document_local(
    document_id: str,
    db: Session = Depends(get_db),
    ctx: RequestContext = Depends(get_current_context),
) -> dict[str, Any]:
    doc = db.scalar(select(Document).where(Document.id == document_id, Document.workspace_id == ctx.workspace_id))
    if not doc:
        raise HTTPException(status_code=404, detail="Documento não encontrado.")
    local_path = storage_adapter.resolve_local_path(doc.storage_key)
    if not local_path:
        raise HTTPException(status_code=400, detail="Abertura nativa disponível apenas no modo Desktop. Use o botão Download.")
    if hasattr(os, "startfile"):
        os.startfile(str(local_path))  # type: ignore[attr-defined]
        return {"opened": True, "path": str(local_path)}
    return {"opened": False, "path": str(local_path)}


# ==============================================================================
# Módulo 3 — Lançamentos & Cérebro de Categorias
# ==============================================================================

@router.get("/clients/{client_id}/transactions", response_model=list[BankTransactionOut])
def list_transactions(
    client_id: str,
    competence_month: str | None = Query(default=None),
    direction: str | None = Query(default=None),
    unclassified_only: bool = Query(default=False),
    db: Session = Depends(get_db),
    ctx: RequestContext = Depends(get_current_context),
) -> list[BankTransactionOut]:
    _require_client(db, ctx, client_id)
    stmt = select(BankTransaction).where(
        BankTransaction.workspace_id == ctx.workspace_id,
        BankTransaction.client_id == client_id,
    )
    if competence_month and competence_month != "all":
        stmt = stmt.where(BankTransaction.competence_month == competence_month)
    if direction in ("credit", "debit"):
        stmt = stmt.where(BankTransaction.direction == direction)
    if unclassified_only:
        stmt = stmt.where(BankTransaction.category_id.is_(None))

    txs = db.scalars(stmt.order_by(BankTransaction.date.desc())).all()
    cat_map = {
        c.id: c
        for c in db.scalars(
            select(Category).where(Category.workspace_id == ctx.workspace_id, Category.client_id == client_id)
        ).all()
    }
    return [
        BankTransactionOut(
            id=t.id,
            client_id=t.client_id,
            bank_account_id=t.bank_account_id,
            competence_month=t.competence_month,
            date=t.date,
            amount=t.amount,
            direction=t.direction,
            raw_description=t.raw_description,
            clean_description=t.clean_description,
            merchant_pattern=t.merchant_pattern,
            category_id=t.category_id,
            category_name=cat_map[t.category_id].name if t.category_id and t.category_id in cat_map else None,
            category_dre_group=cat_map[t.category_id].dre_group if t.category_id and t.category_id in cat_map else None,
            category_confidence=t.category_confidence,
            source_document_id=t.source_document_id,
        )
        for t in txs
    ]


@router.patch("/transactions/{tx_id}/category")
def update_transaction_category(
    tx_id: str,
    payload: TransactionCategoryUpdate,
    db: Session = Depends(get_db),
    ctx: RequestContext = Depends(get_current_context),
) -> dict[str, Any]:
    require_write_role(ctx)
    tx = db.scalar(select(BankTransaction).where(BankTransaction.id == tx_id, BankTransaction.workspace_id == ctx.workspace_id))
    if not tx:
        raise HTTPException(status_code=404, detail="Lançamento não encontrado.")
    assert_month_unlocked(db, ctx.workspace_id, tx.client_id, tx.competence_month)

    tx.category_id = payload.category_id
    tx.category_confidence = "manual" if payload.category_id else "unclassified"
    retroactive_count = 0
    rule_saved = False

    if payload.category_id and payload.memorize_rule and tx.merchant_pattern:
        _, retroactive_count = learn_category_rule(
            db=db,
            workspace_id=ctx.workspace_id,
            client_id=tx.client_id,
            merchant_pattern=tx.merchant_pattern,
            direction=tx.direction,
            category_id=payload.category_id,
            apply_retroactive=payload.apply_retroactive,
        )
        rule_saved = True

    db.commit()
    return {"updated": True, "rule_saved": rule_saved, "retroactive_updated": retroactive_count}


@router.get("/clients/{client_id}/category-rules", response_model=list[CategoryRuleOut])
def list_category_rules(
    client_id: str,
    db: Session = Depends(get_db),
    ctx: RequestContext = Depends(get_current_context),
) -> list[CategoryRuleOut]:
    _require_client(db, ctx, client_id)
    rules = db.scalars(
        select(CategoryRule)
        .where(CategoryRule.workspace_id == ctx.workspace_id, CategoryRule.client_id == client_id)
        .order_by(CategoryRule.hit_count.desc())
    ).all()
    cat_map = {
        c.id: c.name
        for c in db.scalars(
            select(Category).where(Category.workspace_id == ctx.workspace_id, Category.client_id == client_id)
        ).all()
    }
    return [
        CategoryRuleOut(
            id=r.id,
            client_id=r.client_id,
            merchant_pattern=r.merchant_pattern,
            direction=r.direction,
            category_id=r.category_id,
            source=r.source,
            hit_count=r.hit_count,
            category_name=cat_map.get(r.category_id),
        )
        for r in rules
    ]


@router.delete("/category-rules/{rule_id}", status_code=204)
def delete_category_rule(
    rule_id: str,
    db: Session = Depends(get_db),
    ctx: RequestContext = Depends(get_current_context),
) -> Response:
    require_write_role(ctx)
    rule = db.scalar(select(CategoryRule).where(CategoryRule.id == rule_id, CategoryRule.workspace_id == ctx.workspace_id))
    if not rule:
        raise HTTPException(status_code=404, detail="Regra não encontrada.")
    db.delete(rule)
    db.commit()
    return Response(status_code=204)


# ==============================================================================
# Módulo 4 — Hub ERP Bidirecional (Olist OAuth 2.0 + VHSYS API + De/Para + Push)
# ==============================================================================

@router.get("/clients/{client_id}/erp/connections", response_model=list[ErpConnectionStatusOut])
def list_erp_connections(
    client_id: str,
    db: Session = Depends(get_db),
    ctx: RequestContext = Depends(get_current_context),
) -> list[ErpConnectionStatusOut]:
    _require_client(db, ctx, client_id)
    return get_client_erp_statuses(db, ctx.workspace_id, client_id)


@router.post("/clients/{client_id}/erp/connections", response_model=list[ErpConnectionStatusOut])
def save_erp_connection_endpoint(
    client_id: str,
    payload: ErpConnectionSaveRequest,
    db: Session = Depends(get_db),
    ctx: RequestContext = Depends(get_current_context),
) -> list[ErpConnectionStatusOut]:
    require_write_role(ctx)
    _require_client(db, ctx, client_id)
    save_client_erp_connection(db, ctx.workspace_id, client_id, payload)
    record_audit_log(
        db,
        ctx.workspace_id,
        ctx.email,
        "erp_connection_saved",
        "client_erp_connection",
        f"{client_id}:{payload.provider}",
        {"provider": payload.provider},
        client_id=client_id,
        commit=True,
    )
    return get_client_erp_statuses(db, ctx.workspace_id, client_id)


@router.get("/erp/olist/callback", include_in_schema=False)
def olist_oauth_callback(
    code: str = Query(default=""),
    state: str = Query(default=""),
    error: str = Query(default=""),
    db: Session = Depends(get_db),
):
    """Callback HTTPS público para concluir OAuth 2.0 do Olist/Tiny e salvar tokens criptografados."""
    if error or not code:
        return RedirectResponse(url=f"/?olist_error={error or 'missing_code'}")
    try:
        workspace_id, client_id = verify_oauth_state(state)
        conn = db.scalar(
            select(ClientErpConnection).where(
                ClientErpConnection.workspace_id == workspace_id,
                ClientErpConnection.client_id == client_id,
                ClientErpConnection.provider == "olist",
            )
        )
        existing = decrypt_credentials(conn.encrypted_credentials) if conn else {}
        tokens = exchange_olist_code_for_tokens(
            code=code,
            client_id_oauth=str(existing.get("client_id") or ""),
            client_secret_oauth=str(existing.get("client_secret") or ""),
        )
        merged = {
            **existing,
            "access_token": str(tokens.get("access_token") or ""),
            "refresh_token": str(tokens.get("refresh_token") or existing.get("refresh_token") or ""),
        }
        enc = encrypt_credentials(merged)
        if not conn:
            conn = ClientErpConnection(
                workspace_id=workspace_id,
                client_id=client_id,
                provider="olist",
                auth_mode="oauth2",
                is_active=True,
                encrypted_credentials=enc,
                status_message="Conectado via OAuth 2.0 com sucesso!",
            )
            db.add(conn)
        else:
            conn.encrypted_credentials = enc
            conn.is_active = True
            conn.status_message = "Conectado via OAuth 2.0 com sucesso!"
        record_audit_log(db, workspace_id, "oauth-callback", "olist_oauth_connected", "client", client_id, client_id=client_id)
        db.commit()
        return RedirectResponse(url=f"/?olist_connected=1&client_id={client_id}")
    except Exception as exc:
        return RedirectResponse(url=f"/?olist_error={str(exc)[:120]}")


@router.get("/clients/{client_id}/erp/catalog")
def fetch_erp_catalog(
    client_id: str,
    provider: str = Query(default="auto"),
    db: Session = Depends(get_db),
    ctx: RequestContext = Depends(get_current_context),
) -> dict[str, Any]:
    client = _require_client(db, ctx, client_id)
    prov_used, connector, _ = resolve_connector(db, ctx.workspace_id, client, provider)
    return {"provider": prov_used, **connector.fetch_remote_catalog()}


@router.get("/clients/{client_id}/erp/mappings", response_model=list[ErpMappingOut])
def list_erp_mappings(
    client_id: str,
    db: Session = Depends(get_db),
    ctx: RequestContext = Depends(get_current_context),
) -> list[ErpAccountMapping]:
    _require_client(db, ctx, client_id)
    return list(
        db.scalars(
            select(ErpAccountMapping).where(
                ErpAccountMapping.workspace_id == ctx.workspace_id,
                ErpAccountMapping.client_id == client_id,
            )
        ).all()
    )


@router.post("/clients/{client_id}/erp/mappings", response_model=ErpMappingOut)
def upsert_erp_mapping(
    client_id: str,
    payload: ErpMappingUpsert,
    db: Session = Depends(get_db),
    ctx: RequestContext = Depends(get_current_context),
) -> ErpAccountMapping:
    require_write_role(ctx)
    _require_client(db, ctx, client_id)
    existing = db.scalar(
        select(ErpAccountMapping).where(
            ErpAccountMapping.workspace_id == ctx.workspace_id,
            ErpAccountMapping.client_id == client_id,
            ErpAccountMapping.erp_provider == payload.erp_provider,
            ErpAccountMapping.mapping_type == payload.mapping_type,
            ErpAccountMapping.local_id == payload.local_id,
        )
    )
    if existing:
        existing.remote_id = payload.remote_id.strip()
        existing.remote_name = payload.remote_name.strip()
        m = existing
    else:
        m = ErpAccountMapping(
            workspace_id=ctx.workspace_id,
            client_id=client_id,
            erp_provider=payload.erp_provider,
            mapping_type=payload.mapping_type,
            local_id=payload.local_id,
            remote_id=payload.remote_id.strip(),
            remote_name=payload.remote_name.strip(),
        )
        db.add(m)
    db.commit()
    db.refresh(m)
    return m


@router.get("/clients/{client_id}/erp/entries", response_model=list[ErpEntryOut])
def list_erp_entries(
    client_id: str,
    competence_month: str | None = Query(default=None),
    db: Session = Depends(get_db),
    ctx: RequestContext = Depends(get_current_context),
) -> list[ErpEntry]:
    _require_client(db, ctx, client_id)
    stmt = select(ErpEntry).where(ErpEntry.workspace_id == ctx.workspace_id, ErpEntry.client_id == client_id)
    if competence_month and competence_month != "all":
        stmt = stmt.where(ErpEntry.competence_month == competence_month)
    return list(db.scalars(stmt.order_by(ErpEntry.due_date.asc())).all())


@router.post("/clients/{client_id}/erp/olist/sync", response_model=OlistSyncResponse)
def sync_olist_legacy(
    client_id: str,
    payload: OlistSyncRequest,
    db: Session = Depends(get_db),
    ctx: RequestContext = Depends(get_current_context),
) -> OlistSyncResponse:
    require_write_role(ctx)
    _require_client(db, ctx, client_id)
    assert_month_unlocked(db, ctx.workspace_id, client_id, payload.competence_month)
    try:
        return sync_olist_entries(
            db=db,
            workspace_id=ctx.workspace_id,
            client_id=client_id,
            competence_month=payload.competence_month,
            mode=payload.mode,
            dry_run=payload.dry_run,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Erro ao conectar na API Olist: {exc}") from exc


@router.post("/clients/{client_id}/erp/sync-and-reconcile", response_model=ErpSyncResponse)
def sync_and_reconcile_endpoint(
    client_id: str,
    payload: ErpSyncRequest,
    db: Session = Depends(get_db),
    ctx: RequestContext = Depends(get_current_context),
) -> ErpSyncResponse:
    """Botão 1-Clique: Puxa títulos atualizados do ERP (Olist/VHSYS/Demo) e já executa a conciliação."""
    require_write_role(ctx)
    client = _require_client(db, ctx, client_id)
    assert_month_unlocked(db, ctx.workspace_id, client_id, payload.competence_month)
    try:
        res = pull_and_reconcile_erp(
            db=db,
            workspace_id=ctx.workspace_id,
            client=client,
            competence_month=payload.competence_month,
            provider=payload.provider,
            dry_run=payload.dry_run,
            auto_reconcile=payload.auto_reconcile,
            tolerance_amount=payload.tolerance_amount,
            tolerance_days=payload.tolerance_days,
        )
        record_audit_log(
            db,
            ctx.workspace_id,
            ctx.email,
            "erp_sync_and_reconcile",
            "client",
            client_id,
            {"provider": res.provider_used, "month": payload.competence_month, "imported": res.imported_count},
            client_id=client_id,
            commit=True,
        )
        return res
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Erro na comunicação com o ERP: {exc}") from exc


@router.post("/clients/{client_id}/erp/push", response_model=ErpPushResponse)
def push_approved_to_erp_endpoint(
    client_id: str,
    payload: ErpPushExecuteRequest,
    db: Session = Depends(get_db),
    ctx: RequestContext = Depends(get_current_context),
) -> ErpPushResponse:
    """Botão Enviar Aprovados para o ERP (dry_run=true gera prévia visual; dry_run=false grava com idempotência)."""
    require_write_role(ctx)
    client = _require_client(db, ctx, client_id)
    if not payload.dry_run:
        assert_month_unlocked(db, ctx.workspace_id, client_id, payload.competence_month)
    try:
        res = preview_or_execute_erp_push(
            db=db,
            workspace_id=ctx.workspace_id,
            client=client,
            competence_month=payload.competence_month,
            actor_email=ctx.email,
            provider=payload.provider,
            dry_run=payload.dry_run,
            allow_create_missing_entries=payload.allow_create_missing_entries,
            match_ids=payload.match_ids,
        )
        if not payload.dry_run:
            record_audit_log(
                db,
                ctx.workspace_id,
                ctx.email,
                "erp_push_executed",
                "client",
                client_id,
                {"provider": res.provider, "month": payload.competence_month, "ok": res.executed_success_count, "err": res.executed_error_count},
                client_id=client_id,
                commit=True,
            )
        return res
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Falha ao enviar para o ERP: {exc}") from exc


# ==============================================================================
# Conciliação, Agrupamento N:1 & Trava de Competência
# ==============================================================================

@router.post("/clients/{client_id}/reconciliation/run", response_model=ReconciliationSummaryOut)
def run_reconciliation_endpoint(
    client_id: str,
    payload: ReconciliationRunRequest,
    db: Session = Depends(get_db),
    ctx: RequestContext = Depends(get_current_context),
) -> ReconciliationSummaryOut:
    require_write_role(ctx)
    _require_client(db, ctx, client_id)
    assert_month_unlocked(db, ctx.workspace_id, client_id, payload.competence_month)
    run_reconciliation(
        db=db,
        workspace_id=ctx.workspace_id,
        client_id=client_id,
        competence_month=payload.competence_month,
        tolerance_amount=payload.tolerance_amount,
        tolerance_days=payload.tolerance_days,
        receipt_required_min_amount=payload.receipt_required_min_amount,
    )
    return build_reconciliation_summary(db, ctx.workspace_id, client_id, payload.competence_month)


@router.post("/clients/{client_id}/reconciliation/group-match", response_model=ReconciliationSummaryOut)
def group_match_endpoint(
    client_id: str,
    payload: GroupMatchRequest,
    db: Session = Depends(get_db),
    ctx: RequestContext = Depends(get_current_context),
) -> ReconciliationSummaryOut:
    require_write_role(ctx)
    _require_client(db, ctx, client_id)
    assert_month_unlocked(db, ctx.workspace_id, client_id, payload.competence_month)
    try:
        create_grouped_match(
            db=db,
            workspace_id=ctx.workspace_id,
            client_id=client_id,
            competence_month=payload.competence_month,
            bank_transaction_id=payload.bank_transaction_id,
            erp_entry_ids=payload.erp_entry_ids,
            notes=payload.notes,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    record_audit_log(
        db,
        ctx.workspace_id,
        ctx.email,
        "reconciliation_group_n_to_1",
        "bank_transaction",
        payload.bank_transaction_id,
        {"erp_entry_ids": payload.erp_entry_ids},
        client_id=client_id,
        commit=True,
    )
    return build_reconciliation_summary(db, ctx.workspace_id, client_id, payload.competence_month)


@router.get("/clients/{client_id}/reconciliation", response_model=ReconciliationSummaryOut)
def get_reconciliation(
    client_id: str,
    competence_month: str = Query(..., pattern=r"^\d{4}-\d{2}$"),
    db: Session = Depends(get_db),
    ctx: RequestContext = Depends(get_current_context),
) -> ReconciliationSummaryOut:
    _require_client(db, ctx, client_id)
    return build_reconciliation_summary(db, ctx.workspace_id, client_id, competence_month)


@router.post("/clients/{client_id}/reconciliation/approve-matched")
def approve_all_matched(
    client_id: str,
    competence_month: str = Query(..., pattern=r"^\d{4}-\d{2}$"),
    min_confidence: float = Query(default=0.0, ge=0.0, le=1.0),
    db: Session = Depends(get_db),
    ctx: RequestContext = Depends(get_current_context),
) -> dict[str, int]:
    require_write_role(ctx)
    _require_client(db, ctx, client_id)
    assert_month_unlocked(db, ctx.workspace_id, client_id, competence_month)
    stmt = select(ReconciliationMatch).where(
        ReconciliationMatch.workspace_id == ctx.workspace_id,
        ReconciliationMatch.client_id == client_id,
        ReconciliationMatch.competence_month == competence_month,
        ReconciliationMatch.status == "matched",
        ReconciliationMatch.approved.is_(False),
    )
    if min_confidence > 0:
        stmt = stmt.where(ReconciliationMatch.confidence >= min_confidence)
    rows = db.scalars(stmt).all()
    for r in rows:
        r.approved = True
    record_audit_log(
        db,
        ctx.workspace_id,
        ctx.email,
        "approve_all_matched",
        "client",
        client_id,
        {"count": len(rows), "month": competence_month, "min_confidence": min_confidence},
        client_id=client_id,
    )
    db.commit()
    return {"approved_now": len(rows)}


@router.patch("/reconciliation/{match_id}")
def update_reconciliation_item(
    match_id: str,
    payload: ManualMatchUpdate,
    db: Session = Depends(get_db),
    ctx: RequestContext = Depends(get_current_context),
) -> dict[str, Any]:
    require_write_role(ctx)
    item = db.scalar(
        select(ReconciliationMatch).where(
            ReconciliationMatch.id == match_id,
            ReconciliationMatch.workspace_id == ctx.workspace_id,
        )
    )
    if not item:
        raise HTTPException(status_code=404, detail="Item de conciliação não encontrado.")
    assert_month_unlocked(db, ctx.workspace_id, item.client_id, item.competence_month)
    data = payload.model_dump(exclude_unset=True)
    for k, v in data.items():
        setattr(item, k, v)
    if "document_id" in data or "erp_entry_id" in data:
        item.match_type = "manual"
    db.commit()
    return {"updated": True, "id": item.id, "status": item.status, "approved": item.approved}


@router.get("/clients/{client_id}/month-lock", response_model=MonthLockOut)
def get_month_lock_endpoint(
    client_id: str,
    competence_month: str = Query(..., pattern=r"^\d{4}-\d{2}$"),
    db: Session = Depends(get_db),
    ctx: RequestContext = Depends(get_current_context),
) -> MonthLockOut:
    _require_client(db, ctx, client_id)
    rec = get_month_lock_record(db, ctx.workspace_id, client_id, competence_month)
    return MonthLockOut(
        client_id=client_id,
        competence_month=competence_month,
        is_locked=bool(rec and rec.is_locked),
        closed_by_email=rec.closed_by_email if rec else "",
        notes=rec.notes if rec else "",
    )


@router.post("/clients/{client_id}/month-lock", response_model=MonthLockOut)
def set_month_lock_endpoint(
    client_id: str,
    payload: MonthLockRequest,
    db: Session = Depends(get_db),
    ctx: RequestContext = Depends(get_current_context),
) -> MonthLockOut:
    if not payload.lock:
        require_owner_role(ctx)
    else:
        require_write_role(ctx)
    _require_client(db, ctx, client_id)
    rec = set_month_lock(
        db=db,
        workspace_id=ctx.workspace_id,
        client_id=client_id,
        competence_month=payload.competence_month,
        lock=payload.lock,
        actor_email=ctx.email,
        notes=payload.notes,
    )
    return MonthLockOut(
        client_id=client_id,
        competence_month=payload.competence_month,
        is_locked=rec.is_locked,
        closed_by_email=rec.closed_by_email,
        notes=rec.notes,
    )


# ==============================================================================
# Módulo 5 — Radar de Caixa, Relatórios (PDF/Excel), Cofre Ninja & Auditoria
# ==============================================================================

@router.get("/clients/{client_id}/dashboard", response_model=DashboardSummaryOut)
def get_dashboard(
    client_id: str,
    competence_month: str = Query(..., pattern=r"^\d{4}-\d{2}$"),
    db: Session = Depends(get_db),
    ctx: RequestContext = Depends(get_current_context),
) -> DashboardSummaryOut:
    _require_client(db, ctx, client_id)
    return build_dashboard_summary(db, ctx.workspace_id, client_id, competence_month)


@router.get("/clients/{client_id}/reports/pdf")
def export_report_pdf(
    client_id: str,
    competence_month: str = Query(..., pattern=r"^\d{4}-\d{2}$"),
    db: Session = Depends(get_db),
    ctx: RequestContext = Depends(get_current_context),
) -> Response:
    client = _require_client(db, ctx, client_id)
    from app.services.reports.pdf_report import generate_executive_pdf

    pdf_bytes = generate_executive_pdf(db, ctx.workspace_id, client_id, competence_month)
    safe_client = "".join(c if c.isalnum() else "_" for c in client.name).strip("_")
    filename = f"Fechamento_ZweiBPO_{safe_client}_{competence_month}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/clients/{client_id}/reports/excel")
def export_report_excel(
    client_id: str,
    competence_month: str = Query(..., pattern=r"^\d{4}-\d{2}$"),
    db: Session = Depends(get_db),
    ctx: RequestContext = Depends(get_current_context),
) -> Response:
    client = _require_client(db, ctx, client_id)
    from app.services.reports.excel_report import generate_executive_excel

    xlsx_bytes = generate_executive_excel(db, ctx.workspace_id, client_id, competence_month)
    safe_client = "".join(c if c.isalnum() else "_" for c in client.name).strip("_")
    filename = f"Fechamento_ZweiBPO_{safe_client}_{competence_month}.xlsx"
    return Response(
        content=xlsx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("/vault/search", response_model=VaultSearchResponse)
def vault_search_endpoint(
    payload: VaultSearchRequest,
    db: Session = Depends(get_db),
    ctx: RequestContext = Depends(get_current_context),
) -> VaultSearchResponse:
    _require_client(db, ctx, payload.client_id)
    return search_vault(
        db=db,
        workspace_id=ctx.workspace_id,
        client_id=payload.client_id,
        query=payload.query,
        operator=payload.operator,
        doc_type=payload.doc_type,
        competence_month=payload.competence_month,
    )


@router.get("/audit-logs", response_model=list[AuditLogOut])
def list_audit_logs(
    client_id: str | None = Query(default=None),
    limit: int = Query(default=60, ge=1, le=200),
    db: Session = Depends(get_db),
    ctx: RequestContext = Depends(get_current_context),
) -> list[AuditLog]:
    stmt = select(AuditLog).where(AuditLog.workspace_id == ctx.workspace_id)
    if client_id:
        stmt = stmt.where(AuditLog.client_id == client_id)
    return list(db.scalars(stmt.order_by(AuditLog.created_at.desc()).limit(limit)).all())
