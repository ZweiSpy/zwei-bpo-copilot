"""Gerador de Relatório Executivo Mensal em PDF com a Logo Oficial '>Z<' do Zwei Finance."""

from __future__ import annotations

from datetime import datetime
from fpdf import FPDF
from sqlalchemy.orm import Session

from app.core.config import settings
from app.services.reconciliation.matcher import build_reconciliation_summary
from app.services.reports.dashboard_service import build_dashboard_summary


def _brl(val: float) -> str:
    return f"R$ {val:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _safe_latin(text: str) -> str:
    return (text or "").encode("latin-1", errors="replace").decode("latin-1")


def generate_executive_pdf(
    db: Session,
    workspace_id: str,
    client_id: str,
    competence_month: str,
) -> bytes:
    summary = build_dashboard_summary(db, workspace_id, client_id, competence_month)
    recon = build_reconciliation_summary(db, workspace_id, client_id, competence_month)

    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()

    # Cabeçalho Corporativo Zwei Dark Navy + Logo >Z< Oficial
    pdf.set_fill_color(2, 6, 23)
    pdf.rect(0, 0, 210, 36, style="F")

    logo_path = settings.logo_asset_path
    text_offset_x = 14
    if logo_path.exists():
        try:
            pdf.image(str(logo_path), x=12, y=6, w=24, h=24)
            text_offset_x = 40
        except Exception:
            text_offset_x = 14

    pdf.set_text_color(34, 211, 238)
    pdf.set_font("Helvetica", "B", 15)
    pdf.set_xy(text_offset_x, 9)
    pdf.cell(0, 8, "ZWEI BPO COPILOT | RELATORIO EXECUTIVO MENSAL")

    pdf.set_text_color(226, 232, 240)
    pdf.set_font("Helvetica", "", 9.5)
    pdf.set_xy(text_offset_x, 19)
    lock_tag = "FECHADO" if summary.is_month_locked else "EM ABERTO"
    pdf.cell(
        0,
        6,
        _safe_latin(
            f"Cliente: {summary.client_name}  |  Competencia: {competence_month} ({lock_tag})  |  "
            f"Emitido: {datetime.now().strftime('%d/%m/%Y %H:%M')}"
        ),
    )

    pdf.set_y(44)
    pdf.set_text_color(15, 23, 42)

    # 1. KPIs Principais
    pdf.set_x(pdf.l_margin)
    pdf.set_font("Helvetica", "B", 12)
    pdf.cell(0, 8, "1. Radar de Caixa & Indicadores do Periodo", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(2)

    kpis = [
        ("Receitas Totais", _brl(summary.total_income), (22, 163, 74)),
        ("Despesas Totais", _brl(summary.total_expense), (220, 38, 38)),
        ("Resultado Liquido", _brl(summary.net_result), (8, 145, 178)),
        ("Conciliacao", f"{summary.reconciliation_rate:.1f}%", (15, 23, 42)),
    ]
    start_x = 14
    card_w = 43
    y_top = pdf.get_y()
    for idx, (label, val, rgb) in enumerate(kpis):
        x = start_x + idx * (card_w + 3)
        pdf.set_fill_color(241, 245, 249)
        pdf.rect(x, y_top, card_w, 20, style="F")
        pdf.set_xy(x + 2, y_top + 3)
        pdf.set_font("Helvetica", "", 8)
        pdf.set_text_color(100, 116, 139)
        pdf.cell(card_w - 4, 5, _safe_latin(label))
        pdf.set_xy(x + 2, y_top + 10)
        pdf.set_font("Helvetica", "B", 11)
        pdf.set_text_color(*rgb)
        pdf.cell(card_w - 4, 7, _safe_latin(val))

    pdf.set_y(y_top + 27)
    pdf.set_x(pdf.l_margin)
    pdf.set_text_color(15, 23, 42)

    # 2. DRE Gerencial
    pdf.set_font("Helvetica", "B", 12)
    pdf.cell(0, 8, "2. DRE Gerencial Simplificada", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "B", 9)
    pdf.set_fill_color(226, 232, 240)
    pdf.cell(130, 7, "Grupo DRE", border=1, fill=True)
    pdf.cell(52, 7, "Valor Consolidado", border=1, fill=True, align="R", new_x="LMARGIN", new_y="NEXT")

    pdf.set_font("Helvetica", "", 9)
    if summary.dre_groups:
        for grp, val in summary.dre_groups.items():
            pdf.cell(130, 7, _safe_latin(grp), border=1)
            pdf.cell(52, 7, _brl(val), border=1, align="R", new_x="LMARGIN", new_y="NEXT")
    else:
        pdf.cell(182, 7, "Sem lancamentos no periodo.", border=1, new_x="LMARGIN", new_y="NEXT")

    pdf.set_font("Helvetica", "B", 9)
    pdf.set_fill_color(241, 245, 249)
    pdf.cell(130, 8, "RESULTADO OPERACIONAL LIQUIDO", border=1, fill=True)
    pdf.cell(52, 8, _brl(summary.net_result), border=1, fill=True, align="R", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(6)

    # 3. Semáforo de Conciliação
    pdf.set_x(pdf.l_margin)
    pdf.set_font("Helvetica", "B", 12)
    pdf.cell(0, 8, "3. Status da Conciliacao & Sincronizacao ERP", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 10)
    pdf.set_x(pdf.l_margin)
    pdf.multi_cell(
        pdf.epw,
        6,
        _safe_latin(
            f"Conciliados (Verde): {recon.matched_count}  |  "
            f"Divergentes (Amarelo): {recon.divergent_count}  |  "
            f"Orfaos (Vermelho): {recon.orphan_count}  |  "
            f"Aprovados: {recon.approved_count}  |  Enviados ao ERP: {recon.synced_count}"
        ),
        new_x="LMARGIN",
        new_y="NEXT",
    )
    pdf.ln(4)

    # 4. Pendências em Aberto
    pdf.set_x(pdf.l_margin)
    pdf.set_font("Helvetica", "B", 12)
    pdf.cell(0, 8, "4. Pendencias de Documentos / Revisao", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 9)
    pending_items = [it for it in recon.items if it.status in ("orphan", "divergent") and not it.approved]
    if not pending_items:
        pdf.set_x(pdf.l_margin)
        pdf.cell(0, 7, "Nenhuma pendencia em aberto neste periodo. Parabens!", new_x="LMARGIN", new_y="NEXT")
    else:
        for it in pending_items[:25]:
            if it.bank_transaction:
                line = f"[{it.status.upper()}] {it.bank_transaction.date} | {_brl(it.bank_transaction.amount)} | {it.bank_transaction.clean_description} - {it.notes}"
            elif it.erp_entry:
                line = f"[{it.status.upper()}] ERP {it.erp_entry.due_date} | {_brl(it.erp_entry.amount)} | {it.erp_entry.counterparty} - {it.notes}"
            else:
                line = f"[{it.status.upper()}] {it.notes}"
            pdf.set_x(pdf.l_margin)
            pdf.multi_cell(pdf.epw, 5.5, _safe_latin(f"- {line}"), new_x="LMARGIN", new_y="NEXT")

    pdf.ln(8)
    pdf.set_x(pdf.l_margin)
    pdf.set_font("Helvetica", "I", 8)
    pdf.set_text_color(100, 116, 139)
    pdf.cell(0, 6, "Gerado automaticamente pelo Zwei BPO Copilot - Zwei Coorporacoes LTDA")

    return bytes(pdf.output())
