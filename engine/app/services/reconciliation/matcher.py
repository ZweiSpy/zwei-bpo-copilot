"""Motor de Conciliação Cruzada v2 (Semáforo + Agrupamento N:1 + Detecção de Taxa de Maquininha)."""

from __future__ import annotations

import itertools
import re
import uuid
from datetime import date as dt_date
from difflib import SequenceMatcher

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models.entities import (
    BankTransaction,
    Category,
    Client,
    Document,
    ErpEntry,
    ReconciliationMatch,
)
from app.models.schemas import (
    BankTransactionOut,
    DocumentOut,
    ErpEntryOut,
    ReconciliationItemOut,
    ReconciliationSummaryOut,
)
from app.services.governance_service import is_month_locked

CARD_ACQUIRERS = ("STONE", "CIELO", "REDE", "PAGSEGURO", "PAGBANK", "GETNET", "SUMUP", "INFINITEPAY", "MERCADO PAGO", "TON")


def _parse_iso(d: str | None) -> dt_date | None:
    if not d or len(d) < 10:
        return None
    try:
        return dt_date.fromisoformat(d[:10])
    except ValueError:
        return None


def _digits(s: str) -> str:
    return re.sub(r"\D", "", s or "")


def _text_similarity(a: str, b: str) -> float:
    na = re.sub(r"[^A-Z0-9\s]", "", (a or "").upper()).strip()
    nb = re.sub(r"[^A-Z0-9\s]", "", (b or "").upper()).strip()
    if not na or not nb:
        return 0.0
    if na in nb or nb in na:
        return 0.9
    return SequenceMatcher(None, na, nb).ratio()


def _date_diff_days(d1: str | None, d2: str | None) -> int:
    p1, p2 = _parse_iso(d1), _parse_iso(d2)
    if not p1 or not p2:
        return 999
    return abs((p1 - p2).days)


def _format_brl(value: float) -> str:
    return f"R$ {value:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def create_grouped_match(
    db: Session,
    workspace_id: str,
    client_id: str,
    competence_month: str,
    bank_transaction_id: str,
    erp_entry_ids: list[str],
    notes: str = "",
) -> list[ReconciliationMatch]:
    """Vincula 1 transação bancária a múltiplos títulos do ERP (Conciliação N:1)."""
    tx = db.scalar(
        select(BankTransaction).where(
            BankTransaction.id == bank_transaction_id,
            BankTransaction.workspace_id == workspace_id,
            BankTransaction.client_id == client_id,
        )
    )
    if not tx:
        raise ValueError("Transação bancária não encontrada.")

    erps = list(
        db.scalars(
            select(ErpEntry).where(
                ErpEntry.id.in_(erp_entry_ids),
                ErpEntry.workspace_id == workspace_id,
                ErpEntry.client_id == client_id,
            )
        ).all()
    )
    if not erps:
        raise ValueError("Nenhum título ERP válido selecionado para agrupamento.")

    # Remove vínculos anteriores não sincronizados desses itens
    db.execute(
        delete(ReconciliationMatch).where(
            ReconciliationMatch.workspace_id == workspace_id,
            ReconciliationMatch.client_id == client_id,
            ReconciliationMatch.synced_to_erp.is_(False),
            (ReconciliationMatch.bank_transaction_id == tx.id) | (ReconciliationMatch.erp_entry_id.in_([e.id for e in erps])),
        )
    )
    db.flush()

    total_erp = round(sum(e.amount for e in erps), 2)
    total_diff = round(tx.amount - total_erp, 2)
    grp_key = f"GRP-{uuid.uuid4().hex[:8].upper()}"
    status = "matched" if abs(total_diff) <= 0.10 else "divergent"
    created: list[ReconciliationMatch] = []

    for idx, erp in enumerate(erps):
        m = ReconciliationMatch(
            workspace_id=workspace_id,
            client_id=client_id,
            competence_month=competence_month,
            bank_transaction_id=tx.id,
            erp_entry_id=erp.id,
            group_key=grp_key,
            status=status,
            match_type="manual_group_n_to_1",
            confidence=1.0 if status == "matched" else 0.85,
            diff_amount=total_diff if idx == 0 else 0.0,
            approved=True,
            notes=notes or f"Agrupamento N:1 ({len(erps)} títulos = {_format_brl(total_erp)} vs Banco {_format_brl(tx.amount)}).",
        )
        db.add(m)
        created.append(m)

    db.commit()
    return created


def run_reconciliation(
    db: Session,
    workspace_id: str,
    client_id: str,
    competence_month: str,
    tolerance_amount: float = 0.05,
    tolerance_days: int = 2,
    receipt_required_min_amount: float = 250.0,
) -> list[ReconciliationMatch]:
    """Executa conciliação automática (1:1, taxa de maquininha e sugestão automática N:1)."""
    approved_existing = db.scalars(
        select(ReconciliationMatch).where(
            ReconciliationMatch.workspace_id == workspace_id,
            ReconciliationMatch.client_id == client_id,
            ReconciliationMatch.competence_month == competence_month,
            (ReconciliationMatch.approved.is_(True)) | (ReconciliationMatch.synced_to_erp.is_(True)),
        )
    ).all()
    locked_tx_ids = {m.bank_transaction_id for m in approved_existing if m.bank_transaction_id}
    locked_erp_ids = {m.erp_entry_id for m in approved_existing if m.erp_entry_id}
    locked_doc_ids = {m.document_id for m in approved_existing if m.document_id}

    db.execute(
        delete(ReconciliationMatch).where(
            ReconciliationMatch.workspace_id == workspace_id,
            ReconciliationMatch.client_id == client_id,
            ReconciliationMatch.competence_month == competence_month,
            ReconciliationMatch.approved.is_(False),
            ReconciliationMatch.synced_to_erp.is_(False),
        )
    )
    db.flush()

    txs = db.scalars(
        select(BankTransaction)
        .where(
            BankTransaction.workspace_id == workspace_id,
            BankTransaction.client_id == client_id,
            BankTransaction.competence_month == competence_month,
        )
        .order_by(BankTransaction.date.asc())
    ).all()

    erps = db.scalars(
        select(ErpEntry).where(
            ErpEntry.workspace_id == workspace_id,
            ErpEntry.client_id == client_id,
            ErpEntry.competence_month == competence_month,
            ErpEntry.status != "canceled",
        )
    ).all()

    docs = db.scalars(
        select(Document).where(
            Document.workspace_id == workspace_id,
            Document.client_id == client_id,
            Document.competence_month == competence_month,
            Document.doc_type.in_(("receipt", "nfe")),
        )
    ).all()

    used_erp_ids: set[str] = set(locked_erp_ids)
    used_doc_ids: set[str] = set(locked_doc_ids)
    created: list[ReconciliationMatch] = []

    max_divergent_diff = max(15.0, tolerance_amount * 20)
    max_divergent_days = max(7, tolerance_days + 5)

    for tx in txs:
        if tx.id in locked_tx_ids:
            continue

        expected_erp_type = "receivable" if tx.direction == "credit" else "payable"
        is_card_acquirer = tx.direction == "credit" and any(acq in tx.raw_description.upper() for acq in CARD_ACQUIRERS)

        # 1) Procura melhor candidato 1:1 no ERP
        best_erp: ErpEntry | None = None
        best_erp_score = -1.0
        best_erp_diff = 0.0
        best_erp_days = 999

        for erp in erps:
            if erp.id in used_erp_ids or erp.entry_type != expected_erp_type:
                continue
            amt_diff = round(abs(tx.amount - erp.amount), 2)
            ref_date = erp.payment_date or erp.due_date
            days_diff = _date_diff_days(tx.date, ref_date)
            sim = max(
                _text_similarity(tx.clean_description, erp.counterparty),
                _text_similarity(tx.raw_description, erp.description),
                _text_similarity(tx.merchant_pattern, erp.counterparty),
            )
            doc_digits_match = bool(
                _digits(erp.cpf_cnpj) and len(_digits(erp.cpf_cnpj)) >= 11 and _digits(erp.cpf_cnpj) in _digits(tx.raw_description)
            )
            # Se for recebimento de maquininha, aceita líquido até 6.5% menor que o bruto do ERP
            allowed_pct = 0.065 if is_card_acquirer and tx.amount < erp.amount else 0.06
            if amt_diff > max(max_divergent_diff, erp.amount * allowed_pct) and not doc_digits_match:
                continue
            if days_diff > max_divergent_days:
                continue

            score = 0.0
            if amt_diff <= tolerance_amount:
                score += 60.0
            elif amt_diff <= max(max_divergent_diff, erp.amount * allowed_pct):
                score += max(15.0, 45.0 - min(30.0, amt_diff))
            if days_diff <= tolerance_days:
                score += 25.0
            elif days_diff <= max_divergent_days:
                score += 10.0
            score += sim * 15.0
            if doc_digits_match:
                score += 20.0

            if score > best_erp_score:
                best_erp_score = score
                best_erp = erp
                best_erp_diff = round(tx.amount - erp.amount, 2)
                best_erp_days = days_diff

        # 1.b) Se não achou 1:1, tenta sugestão automática N:1 (2 ou 3 títulos do ERP somando exato o valor do banco!)
        if best_erp is None:
            cand_erps = [
                e for e in erps
                if e.id not in used_erp_ids
                and e.entry_type == expected_erp_type
                and e.amount < tx.amount
                and _date_diff_days(tx.date, e.payment_date or e.due_date) <= max_divergent_days
            ][:12]
            grouped_pair: tuple[ErpEntry, ...] | None = None
            for r_len in (2, 3):
                for combo in itertools.combinations(cand_erps, r_len):
                    combo_sum = round(sum(x.amount for x in combo), 2)
                    if abs(combo_sum - tx.amount) <= tolerance_amount:
                        grouped_pair = combo
                        break
                if grouped_pair:
                    break

            if grouped_pair:
                grp_key = f"AUTO-{uuid.uuid4().hex[:6].upper()}"
                for idx, g_erp in enumerate(grouped_pair):
                    used_erp_ids.add(g_erp.id)
                    m = ReconciliationMatch(
                        workspace_id=workspace_id,
                        client_id=client_id,
                        competence_month=competence_month,
                        bank_transaction_id=tx.id,
                        erp_entry_id=g_erp.id,
                        group_key=grp_key,
                        status="matched",
                        match_type="auto_group_n_to_1",
                        confidence=0.92,
                        diff_amount=0.0,
                        approved=False,
                        notes=f"Sugestão N:1 [{grp_key}]: 1 movimento bancário ({_format_brl(tx.amount)}) soma {len(grouped_pair)} títulos no ERP.",
                    )
                    db.add(m)
                    created.append(m)
                continue

        # 2) Procura Comprovante / XML NF-e
        best_doc: Document | None = None
        best_doc_score = -1.0
        best_doc_diff = 0.0

        for doc in docs:
            if doc.id in used_doc_ids or doc.parsed_amount is None:
                continue
            amt_diff = round(abs(tx.amount - doc.parsed_amount), 2)
            days_diff = _date_diff_days(tx.date, doc.parsed_date)
            if amt_diff > max(max_divergent_diff, tx.amount * 0.05):
                continue
            if doc.parsed_date and days_diff > max_divergent_days:
                continue
            sim = _text_similarity(tx.clean_description, doc.parsed_counterparty or doc.extracted_text[:120])
            score = (60.0 if amt_diff <= tolerance_amount else 25.0) + (20.0 if days_diff <= tolerance_days else 5.0) + sim * 15.0
            if score > best_doc_score:
                best_doc_score = score
                best_doc = doc
                best_doc_diff = round(tx.amount - doc.parsed_amount, 2)

        # 3) Classificação Semáforo
        if best_erp:
            used_erp_ids.add(best_erp.id)
            if best_doc:
                used_doc_ids.add(best_doc.id)

            exact_amt = abs(best_erp_diff) <= tolerance_amount
            exact_date = best_erp_days <= tolerance_days

            if exact_amt and exact_date:
                status = "matched"
                match_type = "auto_exact" if abs(best_erp_diff) < 0.005 else "auto_tolerance"
                confidence = min(1.0, round(best_erp_score / 100.0, 2))
                notes = f"Conciliado com ERP ({best_erp.counterparty})" + (f" + {best_doc.filename}" if best_doc else "")
            else:
                status = "divergent"
                match_type = "auto_card_fee" if (is_card_acquirer and best_erp_diff < 0) else "auto_fuzzy"
                confidence = min(0.88, round(best_erp_score / 100.0, 2))
                reasons = []
                if not exact_amt:
                    if is_card_acquirer and best_erp_diff < 0:
                        fee_pct = abs(best_erp_diff) / best_erp.amount * 100.0
                        reasons.append(f"possível taxa de maquininha {_format_brl(abs(best_erp_diff))} ({fee_pct:.2f}%)")
                    else:
                        reasons.append(f"diferença de {_format_brl(best_erp_diff)} (juros/taxa/multa?)")
                if not exact_date:
                    reasons.append(f"data deslocada em {best_erp_days} dia(s)")
                notes = f"Divergência com ERP ({best_erp.counterparty}): " + "; ".join(reasons)

            match = ReconciliationMatch(
                workspace_id=workspace_id,
                client_id=client_id,
                competence_month=competence_month,
                bank_transaction_id=tx.id,
                document_id=best_doc.id if best_doc else None,
                erp_entry_id=best_erp.id,
                status=status,
                match_type=match_type,
                confidence=confidence,
                diff_amount=best_erp_diff,
                approved=False,
                notes=notes,
            )
            db.add(match)
            created.append(match)

        elif best_doc:
            used_doc_ids.add(best_doc.id)
            exact_amt = abs(best_doc_diff) <= tolerance_amount
            status = "matched" if exact_amt else "divergent"
            notes = (
                f"Comprovado por documento ({best_doc.filename}), sem lançamento correspondente no ERP."
                if exact_amt
                else f"Documento ({best_doc.filename}) com diferença de {_format_brl(best_doc_diff)}."
            )
            match = ReconciliationMatch(
                workspace_id=workspace_id,
                client_id=client_id,
                competence_month=competence_month,
                bank_transaction_id=tx.id,
                document_id=best_doc.id,
                erp_entry_id=None,
                status=status,
                match_type="auto_document_only",
                confidence=0.82 if exact_amt else 0.6,
                diff_amount=best_doc_diff,
                approved=False,
                notes=notes,
            )
            db.add(match)
            created.append(match)

        else:
            is_small_fee = tx.direction == "debit" and tx.amount < receipt_required_min_amount
            status = "divergent" if is_small_fee else "orphan"
            notes = (
                "Débito de baixo valor sem comprovante ou registro no ERP (aprovar para lançar tarifa/despesa no ERP)."
                if is_small_fee
                else "Lançamento bancário sem comprovante/NF-e e sem título correspondente no ERP."
            )
            match = ReconciliationMatch(
                workspace_id=workspace_id,
                client_id=client_id,
                competence_month=competence_month,
                bank_transaction_id=tx.id,
                document_id=None,
                erp_entry_id=None,
                status=status,
                match_type="unmatched_bank",
                confidence=0.0,
                diff_amount=tx.amount,
                approved=False,
                notes=notes,
            )
            db.add(match)
            created.append(match)

    # 4) Títulos ERP órfãos
    for erp in erps:
        if erp.id in used_erp_ids:
            continue
        match = ReconciliationMatch(
            workspace_id=workspace_id,
            client_id=client_id,
            competence_month=competence_month,
            bank_transaction_id=None,
            document_id=None,
            erp_entry_id=erp.id,
            status="orphan",
            match_type="unmatched_erp",
            confidence=0.0,
            diff_amount=erp.amount,
            approved=False,
            notes=f"Título no ERP ({erp.counterparty} — {erp.status}) sem movimentação localizada no extrato.",
        )
        db.add(match)
        created.append(match)

    db.commit()
    return approved_existing + created


def build_reconciliation_summary(
    db: Session,
    workspace_id: str,
    client_id: str,
    competence_month: str,
) -> ReconciliationSummaryOut:
    client = db.scalar(select(Client).where(Client.id == client_id, Client.workspace_id == workspace_id))
    locked = is_month_locked(db, workspace_id, client_id, competence_month)
    matches = db.scalars(
        select(ReconciliationMatch).where(
            ReconciliationMatch.workspace_id == workspace_id,
            ReconciliationMatch.client_id == client_id,
            ReconciliationMatch.competence_month == competence_month,
        )
    ).all()

    tx_map = {
        t.id: t
        for t in db.scalars(
            select(BankTransaction).where(
                BankTransaction.workspace_id == workspace_id,
                BankTransaction.client_id == client_id,
                BankTransaction.competence_month == competence_month,
            )
        ).all()
    }
    doc_map = {
        d.id: d
        for d in db.scalars(
            select(Document).where(
                Document.workspace_id == workspace_id,
                Document.client_id == client_id,
                Document.competence_month == competence_month,
            )
        ).all()
    }
    erp_map = {
        e.id: e
        for e in db.scalars(
            select(ErpEntry).where(
                ErpEntry.workspace_id == workspace_id,
                ErpEntry.client_id == client_id,
                ErpEntry.competence_month == competence_month,
            )
        ).all()
    }
    cat_map = {
        c.id: c
        for c in db.scalars(
            select(Category).where(Category.workspace_id == workspace_id, Category.client_id == client_id)
        ).all()
    }

    items: list[ReconciliationItemOut] = []
    matched_count = divergent_count = orphan_count = approved_count = synced_count = 0
    pendency_lines: list[str] = []

    for m in matches:
        if m.status == "matched":
            matched_count += 1
        elif m.status == "divergent":
            divergent_count += 1
        else:
            orphan_count += 1
        if m.approved:
            approved_count += 1
        if m.synced_to_erp:
            synced_count += 1

        tx_out = None
        if m.bank_transaction_id and m.bank_transaction_id in tx_map:
            t = tx_map[m.bank_transaction_id]
            cat = cat_map.get(t.category_id) if t.category_id else None
            tx_out = BankTransactionOut(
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
                category_name=cat.name if cat else None,
                category_dre_group=cat.dre_group if cat else None,
                category_confidence=t.category_confidence,
                source_document_id=t.source_document_id,
            )

        doc_out = DocumentOut.model_validate(doc_map[m.document_id]) if m.document_id and m.document_id in doc_map else None
        erp_out = ErpEntryOut.model_validate(erp_map[m.erp_entry_id]) if m.erp_entry_id and m.erp_entry_id in erp_map else None

        items.append(
            ReconciliationItemOut(
                id=m.id,
                group_key=m.group_key or "",
                status=m.status,
                match_type=m.match_type,
                confidence=m.confidence,
                diff_amount=m.diff_amount,
                approved=m.approved,
                synced_to_erp=m.synced_to_erp,
                notes=m.notes,
                bank_transaction=tx_out,
                document=doc_out,
                erp_entry=erp_out,
            )
        )

        if m.status in ("orphan", "divergent") and not m.approved:
            if tx_out:
                sinal = "+" if tx_out.direction == "credit" else "-"
                pendency_lines.append(
                    f"• {tx_out.date} | {sinal}{_format_brl(tx_out.amount)} | {tx_out.clean_description} ({m.notes})"
                )
            elif erp_out:
                pendency_lines.append(
                    f"• ERP {erp_out.due_date} | {_format_brl(erp_out.amount)} | {erp_out.counterparty} ({m.notes})"
                )

    total = len(items)
    rate = round((matched_count / total) * 100.0, 1) if total > 0 else 0.0
    client_name = client.name if client else "Cliente"
    if pendency_lines:
        wa_text = (
            f"Olá! Segue a lista de pendências do fechamento *{competence_month}* ({client_name}) — Zwei BPO:\n\n"
            + "\n".join(pendency_lines)
            + "\n\nPor favor, poderia nos enviar os comprovantes/notas ou confirmar esses itens? Obrigado!"
        )
    else:
        wa_text = f"Fechamento *{competence_month}* ({client_name}) 100% conciliado sem pendências! — Zwei BPO"

    return ReconciliationSummaryOut(
        client_id=client_id,
        competence_month=competence_month,
        is_month_locked=locked,
        matched_count=matched_count,
        divergent_count=divergent_count,
        orphan_count=orphan_count,
        approved_count=approved_count,
        synced_count=synced_count,
        reconciliation_rate=rate,
        pendency_whatsapp_text=wa_text,
        items=items,
    )
