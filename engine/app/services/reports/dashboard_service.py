"""Serviço do Radar de Caixa, Agenda Matinal WhatsApp, DRE Gerencial e Termômetro da Carteira."""

from __future__ import annotations

from collections import defaultdict
from datetime import date as dt_date, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.entities import (
    BankAccount,
    BankTransaction,
    Category,
    Client,
    Document,
    ErpEntry,
    ReconciliationMatch,
)
from app.models.schemas import (
    CategorySummaryItem,
    DashboardSummaryOut,
    ErpEntryOut,
    UpcomingScheduleOut,
)
from app.services.governance_service import is_month_locked


def _brl(v: float) -> str:
    return f"R$ {v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _build_upcoming_schedule(client_name: str, erp_entries: list[ErpEntry]) -> UpcomingScheduleOut:
    today = dt_date.today()
    limit_7d = today + timedelta(days=7)

    open_entries = [e for e in erp_entries if e.status == "open"]
    overdue: list[ErpEntry] = []
    due_today: list[ErpEntry] = []
    next_7d: list[ErpEntry] = []

    for e in sorted(open_entries, key=lambda x: x.due_date):
        try:
            d = dt_date.fromisoformat(e.due_date[:10])
        except ValueError:
            continue
        if d < today:
            overdue.append(e)
        elif d == today:
            due_today.append(e)
        elif d <= limit_7d:
            next_7d.append(e)

    lines: list[str] = [f"Bom dia! Resumo da Agenda Financeira — *{client_name}* ({today.strftime('%d/%m/%Y')}):"]
    if due_today:
        lines.append("\n📌 *Vencendo Hoje:*")
        for e in due_today:
            tag = "Pagar" if e.entry_type == "payable" else "Receber"
            lines.append(f"• [{tag}] {_brl(e.amount)} — {e.counterparty}")
    if overdue:
        lines.append("\n⚠️ *Em Atraso / Pendentes no ERP:*")
        for e in overdue[:10]:
            tag = "Pagar" if e.entry_type == "payable" else "Receber"
            lines.append(f"• [{tag} | {e.due_date}] {_brl(e.amount)} — {e.counterparty}")
    if next_7d:
        lines.append("\n🗓️ *Próximos 7 dias:*")
        for e in next_7d[:10]:
            tag = "Pagar" if e.entry_type == "payable" else "Receber"
            lines.append(f"• [{tag} | {e.due_date}] {_brl(e.amount)} — {e.counterparty}")
    if not (due_today or overdue or next_7d):
        lines.append("\n✅ Nenhum título em aberto vencendo hoje ou atrasado no período.")
    lines.append("\n— *Zwei BPO Financeiro*")

    relevant = due_today + overdue + next_7d
    return UpcomingScheduleOut(
        overdue_count=len(overdue),
        overdue_total=round(sum(e.amount for e in overdue), 2),
        due_today_count=len(due_today),
        due_today_total=round(sum(e.amount for e in due_today), 2),
        next_7_days_count=len(next_7d),
        next_7_days_total=round(sum(e.amount for e in next_7d), 2),
        morning_whatsapp_text="\n".join(lines),
        items=[ErpEntryOut.model_validate(e) for e in relevant[:20]],
    )


def build_dashboard_summary(
    db: Session,
    workspace_id: str,
    client_id: str,
    competence_month: str,
) -> DashboardSummaryOut:
    client = db.scalar(select(Client).where(Client.id == client_id, Client.workspace_id == workspace_id))
    if not client:
        raise ValueError("Cliente não encontrado.")

    locked = is_month_locked(db, workspace_id, client_id, competence_month)

    txs = db.scalars(
        select(BankTransaction).where(
            BankTransaction.workspace_id == workspace_id,
            BankTransaction.client_id == client_id,
            BankTransaction.competence_month == competence_month,
        )
    ).all()

    accounts = db.scalars(
        select(BankAccount).where(
            BankAccount.workspace_id == workspace_id,
            BankAccount.client_id == client_id,
        )
    ).all()
    initial_total = sum(a.initial_balance for a in accounts)

    cat_map = {
        c.id: c
        for c in db.scalars(
            select(Category).where(Category.workspace_id == workspace_id, Category.client_id == client_id)
        ).all()
    }

    total_income = round(sum(t.amount for t in txs if t.direction == "credit"), 2)
    total_expense = round(sum(t.amount for t in txs if t.direction == "debit"), 2)
    net_result = round(total_income - total_expense, 2)
    margin_pct = round((net_result / total_income) * 100.0, 1) if total_income > 0 else 0.0
    estimated_balance = round(initial_total + net_result, 2)
    unclassified_count = sum(1 for t in txs if not t.category_id)

    dre_groups: dict[str, float] = defaultdict(float)
    cat_agg: dict[tuple[str | None, str, str, str], dict] = {}

    for t in txs:
        cat = cat_map.get(t.category_id) if t.category_id else None
        cname = cat.name if cat else "Sem Categoria"
        cdre = cat.dre_group if cat else ("Receita Não Classificada" if t.direction == "credit" else "Despesa Não Classificada")
        ctype = "income" if t.direction == "credit" else "expense"
        signed = t.amount if t.direction == "credit" else -t.amount
        dre_groups[cdre] = round(dre_groups[cdre] + signed, 2)

        key = (t.category_id, cname, cdre, ctype)
        if key not in cat_agg:
            cat_agg[key] = {"total": 0.0, "count": 0}
        cat_agg[key]["total"] = round(cat_agg[key]["total"] + t.amount, 2)
        cat_agg[key]["count"] += 1

    by_category = [
        CategorySummaryItem(
            category_id=k[0],
            category_name=k[1],
            dre_group=k[2],
            type=k[3],
            total=v["total"],
            count=v["count"],
        )
        for k, v in sorted(cat_agg.items(), key=lambda kv: kv[1]["total"], reverse=True)
    ]

    docs_count = db.scalar(
        select(func.count(Document.id)).where(
            Document.workspace_id == workspace_id,
            Document.client_id == client_id,
            Document.competence_month == competence_month,
        )
    ) or 0

    erp_entries = list(
        db.scalars(
            select(ErpEntry).where(
                ErpEntry.workspace_id == workspace_id,
                ErpEntry.client_id == client_id,
                ErpEntry.competence_month == competence_month,
            )
        ).all()
    )

    matches = db.scalars(
        select(ReconciliationMatch).where(
            ReconciliationMatch.workspace_id == workspace_id,
            ReconciliationMatch.client_id == client_id,
            ReconciliationMatch.competence_month == competence_month,
        )
    ).all()
    matched_count = sum(1 for m in matches if m.status == "matched")
    divergent_count = sum(1 for m in matches if m.status == "divergent")
    orphan_count = sum(1 for m in matches if m.status == "orphan")
    recon_rate = round((matched_count / len(matches)) * 100.0, 1) if matches else 0.0

    schedule = _build_upcoming_schedule(client.name, erp_entries)

    all_clients = db.scalars(
        select(Client).where(Client.workspace_id == workspace_id).order_by(Client.name.asc())
    ).all()
    thermometer = []
    for cl in all_clients:
        cl_matches = db.scalars(
            select(ReconciliationMatch).where(
                ReconciliationMatch.workspace_id == workspace_id,
                ReconciliationMatch.client_id == cl.id,
                ReconciliationMatch.competence_month == competence_month,
            )
        ).all()
        cl_matched = sum(1 for m in cl_matches if m.status == "matched")
        cl_rate = round((cl_matched / len(cl_matches)) * 100.0, 1) if cl_matches else 0.0
        cl_tx_count = db.scalar(
            select(func.count(BankTransaction.id)).where(
                BankTransaction.workspace_id == workspace_id,
                BankTransaction.client_id == cl.id,
                BankTransaction.competence_month == competence_month,
            )
        ) or 0
        thermometer.append(
            {
                "client_id": cl.id,
                "client_name": cl.name,
                "erp_type": cl.erp_type,
                "is_locked": is_month_locked(db, workspace_id, cl.id, competence_month),
                "transactions_count": cl_tx_count,
                "reconciliation_rate": cl_rate,
                "pending_count": sum(1 for m in cl_matches if m.status != "matched" and not m.approved),
            }
        )

    return DashboardSummaryOut(
        client_id=client.id,
        client_name=client.name,
        competence_month=competence_month,
        is_month_locked=locked,
        total_income=total_income,
        total_expense=total_expense,
        net_result=net_result,
        margin_pct=margin_pct,
        estimated_balance=estimated_balance,
        transactions_count=len(txs),
        unclassified_count=unclassified_count,
        documents_count=int(docs_count),
        erp_entries_count=len(erp_entries),
        matched_count=matched_count,
        divergent_count=divergent_count,
        orphan_count=orphan_count,
        reconciliation_rate=recon_rate,
        dre_groups=dict(dre_groups),
        by_category=by_category,
        upcoming_schedule=schedule,
        portfolio_thermometer=thermometer,
    )
