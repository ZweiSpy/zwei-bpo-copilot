"""Parser de planilhas financeiras / ERP (VHSYS, Olist CSV/XLSX, planilhas BPO)."""

from __future__ import annotations

import csv
import hashlib
import io
import re
import unicodedata
from dataclasses import dataclass

from openpyxl import load_workbook

from app.services.parsers.csv_parser import parse_br_date, parse_br_money


@dataclass(frozen=True)
class ParsedErpRow:
    external_id: str
    entry_type: str  # payable | receivable
    due_date: str
    payment_date: str | None
    amount: float
    counterparty: str
    cpf_cnpj: str
    description: str
    status: str  # open | paid | canceled
    document_number: str
    fingerprint_hash: str


def _norm(value: str) -> str:
    txt = unicodedata.normalize("NFD", str(value or "").strip().lower())
    txt = "".join(ch for ch in txt if unicodedata.category(ch) != "Mn")
    return re.sub(r"[^a-z0-9]+", " ", txt).strip()


def build_erp_fingerprint(
    source: str,
    entry_type: str,
    due_date: str,
    amount: float,
    counterparty: str,
    external_id: str = "",
    document_number: str = "",
) -> str:
    if external_id.strip():
        key = f"{source}|EXT:{external_id.strip()}"
    else:
        cp = re.sub(r"\s+", " ", counterparty.strip().upper())
        key = f"{source}|{entry_type}|{due_date}|{amount:.2f}|{cp}|{document_number.strip()}"
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


def _rows_from_xlsx(content: bytes) -> list[dict[str, str]]:
    wb = load_workbook(io.BytesIO(content), data_only=True, read_only=True)
    results: list[dict[str, str]] = []
    for sheet in wb.worksheets:
        raw_rows = list(sheet.iter_rows(values_only=True))
        if len(raw_rows) < 2:
            continue
        header_idx = 0
        for i, r in enumerate(raw_rows[:12]):
            joined = " ".join(_norm(str(c or "")) for c in r)
            if any(k in joined for k in ("vencimento", "data", "valor", "fornecedor", "cliente", "favorecido")):
                header_idx = i
                break
        headers = [str(c or f"col_{idx}").strip() for idx, c in enumerate(raw_rows[header_idx])]
        for r in raw_rows[header_idx + 1 :]:
            if not any(c is not None and str(c).strip() for c in r):
                continue
            results.append({headers[i]: ("" if i >= len(r) or r[i] is None else str(r[i])) for i in range(len(headers))})
    wb.close()
    return results


def _rows_from_csv(content: bytes) -> list[dict[str, str]]:
    text = ""
    for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            text = content.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    lines = [ln for ln in text.splitlines() if ln.strip()]
    if len(lines) < 2:
        return []
    delim = ";" if "\n".join(lines[:10]).count(";") >= "\n".join(lines[:10]).count(",") else ","
    reader = csv.DictReader(io.StringIO("\n".join(lines)), delimiter=delim)
    return [dict(r) for r in reader]


def parse_erp_spreadsheet(
    content: bytes,
    filename: str,
    source: str = "vhsys_sheet",
) -> tuple[list[ParsedErpRow], str]:
    """Extrai títulos a pagar/receber de planilhas .xlsx ou .csv (VHSYS / Olist / BPO)."""
    lower = filename.lower()
    rows = _rows_from_xlsx(content) if lower.endswith((".xlsx", ".xlsm")) else _rows_from_csv(content)
    if not rows:
        return [], ""

    sample_keys = list(rows[0].keys())
    col_map = {_norm(k): k for k in sample_keys}

    def find_col(cands: tuple[str, ...]) -> str | None:
        for cand in cands:
            for norm, orig in col_map.items():
                if cand == norm or cand in norm:
                    return orig
        return None

    due_col = find_col(("vencimento", "data vencimento", "data", "dt venc", "emissao"))
    pay_col = find_col(("pagamento", "data pagamento", "liquidacao", "baixa"))
    amt_col = find_col(("valor", "valor total", "valor liquido", "total", "vlr"))
    cp_col = find_col(("fornecedor", "cliente", "favorecido", "contato", "razao social", "nome"))
    cpf_col = find_col(("cpf cnpj", "cnpj", "cpf", "documento fiscal"))
    desc_col = find_col(("descricao", "historico", "observacao", "categoria", "referencia"))
    type_col = find_col(("tipo", "natureza", "operacao", "carteira"))
    status_col = find_col(("status", "situacao", "estado"))
    doc_col = find_col(("numero", "n doc", "nota", "nf", "documento", "boleto"))
    id_col = find_col(("id", "codigo", "id externo"))

    default_type = "receivable" if any(k in _norm(filename) for k in ("receber", "receita", "vendas")) else "payable"

    parsed: list[ParsedErpRow] = []
    index_lines: list[str] = []

    for row in rows:
        due = parse_br_date(row.get(due_col, "") if due_col else "")
        pay = parse_br_date(row.get(pay_col, "") if pay_col else "")
        due_date = due or pay
        if not due_date:
            continue

        val = parse_br_money(row.get(amt_col, "") if amt_col else "")
        if val is None or abs(val) < 1e-9:
            continue

        entry_type = default_type
        if type_col and row.get(type_col):
            tnorm = _norm(row.get(type_col, ""))
            if any(k in tnorm for k in ("receber", "receita", "entrada", "credito", "receivable")):
                entry_type = "receivable"
            elif any(k in tnorm for k in ("pagar", "despesa", "saida", "debito", "payable")):
                entry_type = "payable"
        elif val < 0:
            entry_type = "payable"

        amount = round(abs(val), 2)
        counterparty = (row.get(cp_col, "") if cp_col else "").strip() or "Contraparte ERP"
        cpf_cnpj = (row.get(cpf_col, "") if cpf_col else "").strip()
        description = (row.get(desc_col, "") if desc_col else "").strip() or counterparty
        doc_num = (row.get(doc_col, "") if doc_col else "").strip()
        ext_id = (row.get(id_col, "") if id_col else "").strip()

        raw_status = _norm(row.get(status_col, "") if status_col else "")
        if any(k in raw_status for k in ("pago", "liquidado", "recebido", "baixado", "paid")):
            status = "paid"
        elif any(k in raw_status for k in ("cancel", "estorn")):
            status = "canceled"
        else:
            status = "paid" if pay else "open"

        fp = build_erp_fingerprint(
            source=source,
            entry_type=entry_type,
            due_date=due_date,
            amount=amount,
            counterparty=counterparty,
            external_id=ext_id,
            document_number=doc_num,
        )
        parsed.append(
            ParsedErpRow(
                external_id=ext_id,
                entry_type=entry_type,
                due_date=due_date,
                payment_date=pay,
                amount=amount,
                counterparty=counterparty,
                cpf_cnpj=cpf_cnpj,
                description=description,
                status=status,
                document_number=doc_num,
                fingerprint_hash=fp,
            )
        )
        index_lines.append(
            f"{due_date} | {entry_type.upper()} | R$ {amount:.2f} | {counterparty} | {cpf_cnpj} | {description}"
        )

    return parsed, "\n".join(index_lines)
