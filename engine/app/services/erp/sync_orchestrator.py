"""Orquestrador do Hub ERP Bidirecional:
- Gestão de conexões criptografadas por empresa (Olist OAuth 2.0 + VHSYS API v2)
- Pull + Conciliação 1-Clique ("Atualizar do ERP & Conciliar")
- Push Seguro com Prévia Obrigatória (Dry-Run Visual), De/Para e Trava Anti-Duplicidade (erp_sync_logs)
"""

from __future__ import annotations

import calendar
import json
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.crypto import decrypt_credentials, encrypt_credentials
from app.models.entities import (
    BankTransaction,
    Client,
    ClientErpConnection,
    ErpAccountMapping,
    ErpEntry,
    ErpSyncLog,
    ReconciliationMatch,
)
from app.models.schemas import (
    ErpConnectionSaveRequest,
    ErpConnectionStatusOut,
    ErpPushPreviewItem,
    ErpPushResponse,
    ErpSyncResponse,
)
from app.services.erp.base import BaseERPConnector, NormalizedErpEntry
from app.services.erp.olist_connector import OlistConnector, build_olist_authorize_url
from app.services.erp.vhsys_connector import VhsysConnector
from app.services.parsers.spreadsheet_parser import build_erp_fingerprint
from app.services.reconciliation.matcher import run_reconciliation


def _month_bounds(competence_month: str) -> tuple[str, str]:
    year, month = map(int, competence_month.split("-"))
    last_day = calendar.monthrange(year, month)[1]
    return f"{year:04d}-{month:02d}-01", f"{year:04d}-{month:02d}-{last_day:02d}"


class DemoErpConnector:
    """Conector sintético realista para testes e validação sem tocar no ERP de produção."""

    provider_name = "demo"

    @property
    def is_configured(self) -> bool:
        return True

    def pull_entries(self, data_inicial: str, _data_final: str) -> tuple[list[NormalizedErpEntry], list[NormalizedErpEntry]]:
        ym = data_inicial[:7]
        payables = [
            NormalizedErpEntry(
                external_id=f"OL-PAG-{ym.replace('-', '')}-001",
                entry_type="payable",
                due_date=f"{ym}-05",
                payment_date=f"{ym}-05",
                amount=4850.00,
                counterparty="Baterias Volt Brasil Distribuidora LTDA",
                cpf_cnpj="12.345.678/0001-90",
                description="Compra lote baterias litio 60V",
                status="paid",
                document_number="NF-4081",
            ),
            NormalizedErpEntry(
                external_id=f"OL-PAG-{ym.replace('-', '')}-002",
                entry_type="payable",
                due_date=f"{ym}-10",
                payment_date=None,
                amount=842.30,
                counterparty="Light Servicos de Eletricidade SA",
                cpf_cnpj="60.444.437/0001-46",
                description="Conta de energia loja showroom",
                status="open",
                document_number="FAT-1029",
            ),
            NormalizedErpEntry(
                external_id=f"OL-PAG-{ym.replace('-', '')}-003",
                entry_type="payable",
                due_date=f"{ym}-14",
                payment_date=None,
                amount=1200.00,
                counterparty="Transportadora Expresso Sul LTDA",
                cpf_cnpj="23.456.789/0001-12",
                description="Frete scooters eletricas lote 09",
                status="open",
                document_number="CTE-889",
            ),
            NormalizedErpEntry(
                external_id=f"OL-PAG-{ym.replace('-', '')}-004",
                entry_type="payable",
                due_date=f"{ym}-20",
                payment_date=None,
                amount=1650.00,
                counterparty="Fornecedor Pneus Mobilidade EPP",
                cpf_cnpj="34.567.890/0001-55",
                description="Pneus aro 10 reposicao oficina",
                status="open",
                document_number="NF-5112",
            ),
        ]
        receivables = [
            NormalizedErpEntry(
                external_id=f"OL-REC-{ym.replace('-', '')}-001",
                entry_type="receivable",
                due_date=f"{ym}-07",
                payment_date=f"{ym}-07",
                amount=7990.00,
                counterparty="Cliente Exemplo Joao Silva",
                cpf_cnpj="111.222.333-44",
                description="Venda Scooter X13 Preto Brilhoso",
                status="paid",
                document_number="PED-901",
            ),
            NormalizedErpEntry(
                external_id=f"OL-REC-{ym.replace('-', '')}-002",
                entry_type="receivable",
                due_date=f"{ym}-12",
                payment_date=None,
                amount=6490.00,
                counterparty="Cliente Exemplo Maria Souza",
                cpf_cnpj="222.333.444-55",
                description="Venda Scooter DOT Cinza",
                status="open",
                document_number="PED-904",
            ),
        ]
        return payables, receivables

    def fetch_remote_catalog(self) -> dict[str, list[dict[str, str]]]:
        return {
            "accounts": [
                {"id": "DEMO-ACC-INTER", "name": "Banco Inter PJ (Demo ERP)"},
                {"id": "DEMO-ACC-CAIXA", "name": "Caixa Loja Física (Demo ERP)"},
            ],
            "categories": [
                {"id": "DEMO-CAT-ENERGIA", "name": "Energia Elétrica"},
                {"id": "DEMO-CAT-TARIFA", "name": "Tarifas Bancárias"},
                {"id": "DEMO-CAT-FORN", "name": "Fornecedores Revenda"},
            ],
        }

    def settle_entry(self, entry_type: str, remote_entry_id: str, payment_date: str, paid_amount: float, fee_or_diff: float = 0.0, remote_account_id: str = "") -> dict[str, Any]:
        return {
            "id": remote_entry_id,
            "simulated": True,
            "entry_type": entry_type,
            "payment_date": payment_date,
            "paid_amount": paid_amount,
            "fee_or_diff": fee_or_diff,
            "remote_account_id": remote_account_id,
        }

    def create_entry(self, entry_type: str, date: str, amount: float, description: str, counterparty: str = "", remote_account_id: str = "", remote_category_id: str = "") -> dict[str, Any]:
        return {
            "id": f"DEMO-NEW-{int(datetime.now(timezone.utc).timestamp())}",
            "simulated": True,
            "entry_type": entry_type,
            "date": date,
            "amount": amount,
            "description": description,
        }


def save_client_erp_connection(
    db: Session,
    workspace_id: str,
    client_id: str,
    payload: ErpConnectionSaveRequest,
) -> ClientErpConnection:
    conn = db.scalar(
        select(ClientErpConnection).where(
            ClientErpConnection.workspace_id == workspace_id,
            ClientErpConnection.client_id == client_id,
            ClientErpConnection.provider == payload.provider,
        )
    )
    existing_creds = decrypt_credentials(conn.encrypted_credentials) if conn else {}

    if payload.provider == "olist":
        new_creds = {
            "client_id": payload.client_id_oauth.strip() or existing_creds.get("client_id", ""),
            "client_secret": payload.client_secret_oauth.strip() or existing_creds.get("client_secret", ""),
            "access_token": payload.access_token.strip() or existing_creds.get("access_token", ""),
            "refresh_token": payload.refresh_token.strip() or existing_creds.get("refresh_token", ""),
        }
        auth_mode = "oauth2"
    else:
        new_creds = {
            "vhsys_access_token": payload.vhsys_access_token.strip() or existing_creds.get("vhsys_access_token", ""),
            "vhsys_secret_token": payload.vhsys_secret_token.strip() or existing_creds.get("vhsys_secret_token", ""),
        }
        auth_mode = "token_pair"

    enc = encrypt_credentials(new_creds)
    if not conn:
        conn = ClientErpConnection(
            workspace_id=workspace_id,
            client_id=client_id,
            provider=payload.provider,
            auth_mode=auth_mode,
            is_active=True,
            encrypted_credentials=enc,
            default_erp_account_id=payload.default_erp_account_id.strip(),
            default_erp_account_name=payload.default_erp_account_name.strip(),
            status_message="Credenciais salvas e criptografadas.",
        )
        db.add(conn)
    else:
        conn.encrypted_credentials = enc
        conn.is_active = True
        if payload.default_erp_account_id:
            conn.default_erp_account_id = payload.default_erp_account_id.strip()
        if payload.default_erp_account_name:
            conn.default_erp_account_name = payload.default_erp_account_name.strip()
        conn.status_message = "Credenciais atualizadas."
    db.commit()
    db.refresh(conn)
    return conn


def get_client_erp_statuses(db: Session, workspace_id: str, client_id: str) -> list[ErpConnectionStatusOut]:
    conns = {
        c.provider: c
        for c in db.scalars(
            select(ClientErpConnection).where(
                ClientErpConnection.workspace_id == workspace_id,
                ClientErpConnection.client_id == client_id,
            )
        ).all()
    }
    out: list[ErpConnectionStatusOut] = []
    for prov in ("olist", "vhsys"):
        conn = conns.get(prov)
        creds = decrypt_credentials(conn.encrypted_credentials) if conn else {}
        if prov == "olist":
            connector: BaseERPConnector = OlistConnector(creds)
            oauth_url = build_olist_authorize_url(workspace_id, client_id, creds.get("client_id", ""))
        else:
            connector = VhsysConnector(creds)
            oauth_url = ""
        out.append(
            ErpConnectionStatusOut(
                provider=prov,
                configured=connector.is_configured,
                auth_mode=conn.auth_mode if conn else ("oauth2" if prov == "olist" else "token_pair"),
                is_active=bool(conn.is_active) if conn else False,
                default_erp_account_id=conn.default_erp_account_id if conn else "",
                default_erp_account_name=conn.default_erp_account_name if conn else "",
                last_sync_at=conn.last_sync_at if conn else None,
                status_message=conn.status_message if conn else "",
                oauth_authorize_url=oauth_url,
            )
        )
    return out


def resolve_connector(
    db: Session,
    workspace_id: str,
    client: Client,
    requested_provider: str = "auto",
) -> tuple[str, BaseERPConnector, ClientErpConnection | None]:
    if requested_provider == "demo":
        return "demo", DemoErpConnector(), None

    provider = client.erp_type if requested_provider == "auto" else requested_provider
    if provider not in ("olist", "vhsys"):
        provider = "olist"

    conn = db.scalar(
        select(ClientErpConnection).where(
            ClientErpConnection.workspace_id == workspace_id,
            ClientErpConnection.client_id == client.id,
            ClientErpConnection.provider == provider,
        )
    )
    creds = decrypt_credentials(conn.encrypted_credentials) if conn else {}

    def _save_refreshed(new_access: str, new_refresh: str) -> None:
        if conn:
            creds["access_token"] = new_access
            creds["refresh_token"] = new_refresh
            conn.encrypted_credentials = encrypt_credentials(creds)
            db.commit()

    if provider == "olist":
        olist = OlistConnector(creds, on_token_refresh=_save_refreshed)
        if olist.is_configured:
            return "olist", olist, conn
        if requested_provider == "auto":
            return "demo", DemoErpConnector(), None
        raise ValueError("Conector Olist não configurado para esta empresa. Clique em 'Conexão ERP' para conectar via OAuth 2.0.")

    vhsys = VhsysConnector(creds)
    if vhsys.is_configured:
        return "vhsys", vhsys, conn
    if requested_provider == "auto":
        return "demo", DemoErpConnector(), None
    raise ValueError("Conector VHSYS API não configurado para esta empresa. Informe access-token e secret-access-token.")


def pull_and_reconcile_erp(
    db: Session,
    workspace_id: str,
    client: Client,
    competence_month: str,
    provider: str = "auto",
    dry_run: bool = False,
    auto_reconcile: bool = True,
    tolerance_amount: float = 0.05,
    tolerance_days: int = 2,
) -> ErpSyncResponse:
    prov_used, connector, conn = resolve_connector(db, workspace_id, client, provider)
    d_ini, d_fim = _month_bounds(competence_month)
    payables, receivables = connector.pull_entries(d_ini, d_fim)

    source_tag = f"{prov_used}_api" if prov_used != "demo" else "olist_demo"
    imported = 0
    duplicates = 0

    for item in payables + receivables:
        if item.amount <= 0:
            continue
        fp = build_erp_fingerprint(
            source=source_tag,
            entry_type=item.entry_type,
            due_date=item.due_date,
            amount=item.amount,
            counterparty=item.counterparty,
            external_id=item.external_id,
            document_number=item.document_number,
        )
        existing = db.scalar(
            select(ErpEntry).where(
                ErpEntry.client_id == client.id,
                ErpEntry.source == source_tag,
                ErpEntry.fingerprint_hash == fp,
            )
        )
        if existing:
            duplicates += 1
            if not dry_run and existing.status != item.status:
                existing.status = item.status
                existing.payment_date = item.payment_date
            continue

        if not dry_run:
            db.add(
                ErpEntry(
                    workspace_id=workspace_id,
                    client_id=client.id,
                    competence_month=competence_month,
                    source=source_tag,
                    external_id=item.external_id,
                    entry_type=item.entry_type,
                    due_date=item.due_date,
                    payment_date=item.payment_date,
                    amount=item.amount,
                    counterparty=item.counterparty,
                    cpf_cnpj=item.cpf_cnpj,
                    description=item.description,
                    status=item.status,
                    document_number=item.document_number,
                    fingerprint_hash=fp,
                    raw_json=json.dumps(item.raw_data, ensure_ascii=False),
                )
            )
        imported += 1

    if conn and not dry_run:
        conn.last_sync_at = datetime.now(timezone.utc)
        conn.status_message = f"Último pull ({competence_month}): {imported} novos, {duplicates} existentes."

    if not dry_run:
        db.commit()

    reconciled_flag = False
    if auto_reconcile and not dry_run:
        run_reconciliation(
            db=db,
            workspace_id=workspace_id,
            client_id=client.id,
            competence_month=competence_month,
            tolerance_amount=tolerance_amount,
            tolerance_days=tolerance_days,
        )
        reconciled_flag = True

    prefix = "Simulação (Dry-Run)" if dry_run else "Atualizado e conciliado"
    return ErpSyncResponse(
        provider_used=prov_used,
        dry_run=dry_run,
        fetched_payables=len(payables),
        fetched_receivables=len(receivables),
        imported_count=imported,
        duplicate_count=duplicates,
        reconciled=reconciled_flag,
        message=(
            f"{prefix} via {prov_used.upper()}: {len(payables)} contas a pagar e {len(receivables)} a receber "
            f"({imported} novas, {duplicates} já cadastradas)."
        ),
    )


def preview_or_execute_erp_push(
    db: Session,
    workspace_id: str,
    client: Client,
    competence_month: str,
    actor_email: str,
    provider: str = "auto",
    dry_run: bool = True,
    allow_create_missing_entries: bool = True,
    match_ids: list[str] | None = None,
) -> ErpPushResponse:
    """Prepara (dry_run=True) ou executa (dry_run=False) baixas e lançamentos dos itens APROVADOS."""
    prov_used, connector, conn = resolve_connector(db, workspace_id, client, provider)
    default_remote_acc = conn.default_erp_account_id if conn else ""

    mappings = db.scalars(
        select(ErpAccountMapping).where(
            ErpAccountMapping.workspace_id == workspace_id,
            ErpAccountMapping.client_id == client.id,
            ErpAccountMapping.erp_provider == ("olist" if prov_used == "demo" else prov_used),
        )
    ).all()
    acc_map = {m.local_id: m.remote_id for m in mappings if m.mapping_type == "bank_account"}
    cat_map = {m.local_id: m.remote_id for m in mappings if m.mapping_type == "category"}

    stmt = select(ReconciliationMatch).where(
        ReconciliationMatch.workspace_id == workspace_id,
        ReconciliationMatch.client_id == client.id,
        ReconciliationMatch.competence_month == competence_month,
        ReconciliationMatch.approved.is_(True),
    )
    if match_ids:
        stmt = stmt.where(ReconciliationMatch.id.in_(match_ids))
    matches = db.scalars(stmt).all()

    tx_by_id = {
        t.id: t
        for t in db.scalars(
            select(BankTransaction).where(
                BankTransaction.workspace_id == workspace_id,
                BankTransaction.client_id == client.id,
                BankTransaction.competence_month == competence_month,
            )
        ).all()
    }
    erp_by_id = {
        e.id: e
        for e in db.scalars(
            select(ErpEntry).where(
                ErpEntry.workspace_id == workspace_id,
                ErpEntry.client_id == client.id,
                ErpEntry.competence_month == competence_month,
            )
        ).all()
    }
    synced_match_ids = set(
        db.scalars(
            select(ErpSyncLog.reconciliation_match_id).where(
                ErpSyncLog.workspace_id == workspace_id,
                ErpSyncLog.client_id == client.id,
                ErpSyncLog.status == "success",
            )
        ).all()
    )

    preview_items: list[ErpPushPreviewItem] = []
    settle_ready = create_ready = skipped = exec_ok = exec_err = 0

    for m in matches:
        tx = tx_by_id.get(m.bank_transaction_id) if m.bank_transaction_id else None
        erp = erp_by_id.get(m.erp_entry_id) if m.erp_entry_id else None

        if m.synced_to_erp or m.id in synced_match_ids:
            skipped += 1
            preview_items.append(
                ErpPushPreviewItem(
                    match_id=m.id,
                    action="skip_already_synced",
                    description=tx.clean_description if tx else (erp.counterparty if erp else "Item"),
                    amount=tx.amount if tx else (erp.amount if erp else 0.0),
                    date=tx.date if tx else (erp.due_date if erp else competence_month + "-01"),
                    remote_entry_id=erp.external_id if erp else "",
                    ready=False,
                    reason="Já sincronizado anteriormente (protegido contra duplicidade).",
                )
            )
            continue

        # Caso 1: Dar baixa em título existente no ERP
        if erp and tx:
            if erp.status == "paid":
                skipped += 1
                preview_items.append(
                    ErpPushPreviewItem(
                        match_id=m.id,
                        action="skip_already_synced",
                        description=f"{erp.counterparty} ({erp.document_number or erp.external_id})",
                        amount=tx.amount,
                        date=tx.date,
                        remote_entry_id=erp.external_id,
                        ready=False,
                        reason="Título já consta como pago/liquidado no ERP.",
                    )
                )
                continue

            if not erp.external_id:
                skipped += 1
                preview_items.append(
                    ErpPushPreviewItem(
                        match_id=m.id,
                        action="skip_incomplete",
                        description=erp.counterparty,
                        amount=tx.amount,
                        date=tx.date,
                        ready=False,
                        reason="Título veio de planilha sem ID externo da API.",
                    )
                )
                continue

            remote_acc = acc_map.get(tx.bank_account_id, default_remote_acc)
            fee_diff = round(tx.amount - erp.amount, 2)
            item_out = ErpPushPreviewItem(
                match_id=m.id,
                action="settle_entry",
                description=f"Baixar {erp.entry_type}: {erp.counterparty}",
                amount=tx.amount,
                date=tx.date,
                remote_entry_id=erp.external_id,
                target_account_remote_id=remote_acc,
                fee_or_diff=fee_diff,
                ready=True,
                reason="Pronto para liquidar no ERP.",
            )
            preview_items.append(item_out)
            settle_ready += 1

            if not dry_run:
                try:
                    resp = connector.settle_entry(
                        entry_type=erp.entry_type,
                        remote_entry_id=erp.external_id,
                        payment_date=tx.date,
                        paid_amount=tx.amount,
                        fee_or_diff=fee_diff,
                        remote_account_id=remote_acc,
                    )
                    erp.status = "paid"
                    erp.payment_date = tx.date
                    m.synced_to_erp = True
                    db.add(
                        ErpSyncLog(
                            workspace_id=workspace_id,
                            client_id=client.id,
                            competence_month=competence_month,
                            provider=prov_used,
                            action="settle_entry",
                            reconciliation_match_id=m.id,
                            remote_entry_id=erp.external_id,
                            status="success",
                            payload_summary=json.dumps({"amount": tx.amount, "date": tx.date, "diff": fee_diff}),
                            response_summary=json.dumps(resp, ensure_ascii=False)[:1000],
                            actor_email=actor_email,
                        )
                    )
                    exec_ok += 1
                except Exception as exc:
                    db.add(
                        ErpSyncLog(
                            workspace_id=workspace_id,
                            client_id=client.id,
                            competence_month=competence_month,
                            provider=prov_used,
                            action="settle_entry",
                            reconciliation_match_id=m.id,
                            remote_entry_id=erp.external_id,
                            status="error",
                            response_summary=str(exc)[:1000],
                            actor_email=actor_email,
                        )
                    )
                    item_out.reason = f"Erro no envio: {exc}"
                    exec_err += 1

        # Caso 2: Lançamento bancário aprovado sem título no ERP -> Criar já baixado
        elif tx and not erp and allow_create_missing_entries:
            remote_acc = acc_map.get(tx.bank_account_id, default_remote_acc)
            remote_cat = cat_map.get(tx.category_id or "", "")
            entry_type = "receivable" if tx.direction == "credit" else "payable"
            item_out = ErpPushPreviewItem(
                match_id=m.id,
                action="create_entry",
                description=f"Criar {entry_type} no ERP: {tx.clean_description}",
                amount=tx.amount,
                date=tx.date,
                target_account_remote_id=remote_acc,
                target_category_remote_id=remote_cat,
                ready=True,
                reason="Movimentação bancária aprovada sem registro prévio no ERP.",
            )
            preview_items.append(item_out)
            create_ready += 1

            if not dry_run:
                try:
                    resp = connector.create_entry(
                        entry_type=entry_type,
                        date=tx.date,
                        amount=tx.amount,
                        description=tx.clean_description,
                        counterparty=tx.merchant_pattern or tx.clean_description,
                        remote_account_id=remote_acc,
                        remote_category_id=remote_cat,
                    )
                    new_remote_id = str(resp.get("id") or "")
                    m.synced_to_erp = True
                    db.add(
                        ErpSyncLog(
                            workspace_id=workspace_id,
                            client_id=client.id,
                            competence_month=competence_month,
                            provider=prov_used,
                            action="create_entry",
                            reconciliation_match_id=m.id,
                            remote_entry_id=new_remote_id,
                            status="success",
                            payload_summary=json.dumps({"amount": tx.amount, "date": tx.date, "desc": tx.clean_description}),
                            response_summary=json.dumps(resp, ensure_ascii=False)[:1000],
                            actor_email=actor_email,
                        )
                    )
                    exec_ok += 1
                except Exception as exc:
                    db.add(
                        ErpSyncLog(
                            workspace_id=workspace_id,
                            client_id=client.id,
                            competence_month=competence_month,
                            provider=prov_used,
                            action="create_entry",
                            reconciliation_match_id=m.id,
                            status="error",
                            response_summary=str(exc)[:1000],
                            actor_email=actor_email,
                        )
                    )
                    item_out.reason = f"Erro ao criar no ERP: {exc}"
                    exec_err += 1
        else:
            skipped += 1

    if not dry_run:
        db.commit()

    if dry_run:
        msg = f"Prévia pronta ({prov_used.upper()}): {settle_ready} baixa(s) e {create_ready} novo(s) lançamento(s) prontos para envio ({skipped} ignorados)."
    else:
        msg = f"Envio ao {prov_used.upper()} finalizado: {exec_ok} operação(ões) concluída(s) com sucesso, {exec_err} erro(s)."

    return ErpPushResponse(
        provider=prov_used,
        dry_run=dry_run,
        settle_ready_count=settle_ready,
        create_ready_count=create_ready,
        skipped_count=skipped,
        executed_success_count=exec_ok,
        executed_error_count=exec_err,
        items=preview_items,
        message=msg,
    )
