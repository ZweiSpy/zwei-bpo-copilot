"""Gerador de Relatório Completo de Fechamento em Excel (.xlsx)."""

from __future__ import annotations

import io

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.entities import BankTransaction, Category, Document
from app.services.reconciliation.matcher import build_reconciliation_summary
from app.services.reports.dashboard_service import build_dashboard_summary


def generate_executive_excel(
    db: Session,
    workspace_id: str,
    client_id: str,
    competence_month: str,
) -> bytes:
    summary = build_dashboard_summary(db, workspace_id, client_id, competence_month)
    recon = build_reconciliation_summary(db, workspace_id, client_id, competence_month)

    txs = db.scalars(
        select(BankTransaction)
        .where(
            BankTransaction.workspace_id == workspace_id,
            BankTransaction.client_id == client_id,
            BankTransaction.competence_month == competence_month,
        )
        .order_by(BankTransaction.date.asc())
    ).all()
    cat_map = {
        c.id: c
        for c in db.scalars(
            select(Category).where(Category.workspace_id == workspace_id, Category.client_id == client_id)
        ).all()
    }
    docs = db.scalars(
        select(Document)
        .where(
            Document.workspace_id == workspace_id,
            Document.client_id == client_id,
            Document.competence_month == competence_month,
        )
        .order_by(Document.created_at.desc())
    ).all()

    wb = Workbook()
    header_fill = PatternFill(start_color="0F172A", end_color="0F172A", fill_type="solid")
    header_font = Font(color="22D3EE", bold=True)

    def style_header(ws, cols: list[str]) -> None:
        ws.append(cols)
        for cell in ws[1]:
            cell.fill = header_fill
            cell.font = header_font

    # Aba 1: Resumo_DRE
    ws_dre = wb.active
    ws_dre.title = "Resumo_DRE"
    style_header(ws_dre, ["Indicador / Grupo DRE", "Valor (R$)"])
    ws_dre.append(["Cliente", summary.client_name])
    ws_dre.append(["Competência", competence_month])
    ws_dre.append(["Receitas Totais", summary.total_income])
    ws_dre.append(["Despesas Totais", summary.total_expense])
    ws_dre.append(["Resultado Líquido", summary.net_result])
    ws_dre.append(["Margem (%)", summary.margin_pct])
    ws_dre.append(["Taxa Conciliação (%)", summary.reconciliation_rate])
    ws_dre.append(["", ""])
    for grp, val in summary.dre_groups.items():
        ws_dre.append([grp, val])

    # Aba 2: Extrato_Categorizado
    ws_tx = wb.create_sheet("Extrato_Categorizado")
    style_header(
        ws_tx,
        ["Data", "Tipo", "Valor (R$)", "Descrição Limpa", "Categoria", "Grupo DRE", "Confiança", "Descrição Original"],
    )
    for t in txs:
        cat = cat_map.get(t.category_id) if t.category_id else None
        ws_tx.append(
            [
                t.date,
                "Crédito" if t.direction == "credit" else "Débito",
                t.amount,
                t.clean_description,
                cat.name if cat else "Sem Categoria",
                cat.dre_group if cat else "",
                t.category_confidence,
                t.raw_description,
            ]
        )

    # Aba 3: Conciliacao
    ws_rec = wb.create_sheet("Conciliacao")
    style_header(
        ws_rec,
        ["Status", "Aprovado", "Confiança", "Diferença (R$)", "Lançamento Bancário", "Título ERP", "Documento", "Observação"],
    )
    for it in recon.items:
        tx_str = (
            f"{it.bank_transaction.date} | R$ {it.bank_transaction.amount:.2f} | {it.bank_transaction.clean_description}"
            if it.bank_transaction
            else "-"
        )
        erp_str = (
            f"{it.erp_entry.due_date} | R$ {it.erp_entry.amount:.2f} | {it.erp_entry.counterparty}"
            if it.erp_entry
            else "-"
        )
        doc_str = it.document.filename if it.document else "-"
        ws_rec.append(
            [
                it.status.upper(),
                "SIM" if it.approved else "NÃO",
                it.confidence,
                it.diff_amount,
                tx_str,
                erp_str,
                doc_str,
                it.notes,
            ]
        )

    # Aba 4: Pendencias
    ws_pen = wb.create_sheet("Pendencias")
    style_header(ws_pen, ["Status", "Origem", "Data", "Valor (R$)", "Descrição / Contraparte", "Motivo"])
    for it in recon.items:
        if it.status in ("orphan", "divergent") and not it.approved:
            if it.bank_transaction:
                ws_pen.append(
                    [
                        it.status.upper(),
                        "BANCO",
                        it.bank_transaction.date,
                        it.bank_transaction.amount,
                        it.bank_transaction.clean_description,
                        it.notes,
                    ]
                )
            elif it.erp_entry:
                ws_pen.append(
                    [
                        it.status.upper(),
                        "ERP",
                        it.erp_entry.due_date,
                        it.erp_entry.amount,
                        it.erp_entry.counterparty,
                        it.notes,
                    ]
                )

    # Aba 5: Documentos_Cofre
    ws_doc = wb.create_sheet("Documentos_Cofre")
    style_header(ws_doc, ["Arquivo", "Tipo", "Data Extraída", "Valor (R$)", "Contraparte", "CPF/CNPJ", "OCR", "SHA-256"])
    for d in docs:
        ws_doc.append(
            [
                d.filename,
                d.doc_type,
                d.parsed_date or "",
                d.parsed_amount if d.parsed_amount is not None else "",
                d.parsed_counterparty,
                d.parsed_cpf_cnpj,
                "SIM" if d.ocr_used else "NÃO",
                d.sha256_hash[:16],
            ]
        )

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
