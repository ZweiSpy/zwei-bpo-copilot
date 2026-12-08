"""Parser de extratos bancários CSV para bancos brasileiros."""

from __future__ import annotations

import csv
import io
import re
import unicodedata

from app.services.parsers.ofx_parser import ParsedBankTx, build_tx_fingerprint


def _decode(raw: bytes) -> str:
    for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("latin-1", errors="replace")


def _norm_header(value: str) -> str:
    txt = unicodedata.normalize("NFD", (value or "").strip().lower())
    txt = "".join(ch for ch in txt if unicodedata.category(ch) != "Mn")
    return re.sub(r"[^a-z0-9]+", " ", txt).strip()


def parse_br_date(raw: str) -> str | None:
    s = (raw or "").strip()
    m_iso = re.search(r"(\d{4})[-/](\d{1,2})[-/](\d{1,2})", s)
    if m_iso:
        return f"{int(m_iso.group(1)):04d}-{int(m_iso.group(2)):02d}-{int(m_iso.group(3)):02d}"
    m_br = re.search(r"(\d{1,2})[-/](\d{1,2})[-/](\d{2,4})", s)
    if m_br:
        y = int(m_br.group(3))
        if y < 100:
            y += 2000
        return f"{y:04d}-{int(m_br.group(2)):02d}-{int(m_br.group(1)):02d}"
    return None


def parse_br_money(raw: str) -> float | None:
    s = (raw or "").strip()
    if not s:
        return None
    negative = False
    if s.startswith("(") and s.endswith(")"):
        negative = True
        s = s[1:-1]
    if s.endswith("-") or s.upper().endswith("D"):
        negative = True
    s = re.sub(r"[R$\s]", "", s, flags=re.IGNORECASE)
    s = re.sub(r"[CD]$", "", s, flags=re.IGNORECASE)
    if s.startswith("-"):
        negative = True
        s = s[1:]
    elif s.endswith("-"):
        negative = True
        s = s[:-1]
    s = s.replace("+", "")
    if not re.search(r"\d", s):
        return None
    if "," in s and "." in s:
        if s.rfind(",") > s.rfind("."):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    elif "," in s:
        s = s.replace(",", ".")
    try:
        val = float(s)
    except ValueError:
        return None
    return -abs(val) if negative else val


def parse_csv_statement(content: bytes, bank_account_id: str) -> tuple[list[ParsedBankTx], str]:
    """Lê extratos bancários CSV com detecção automática de delimitador e colunas."""
    text = _decode(content)
    lines = [ln for ln in text.splitlines() if ln.strip()]
    if len(lines) < 2:
        return [], text

    # Detecta delimitador dominante
    sample = "\n".join(lines[:10])
    delimiter = ";" if sample.count(";") >= sample.count(",") else ","

    # Encontra linha de cabeçalho
    header_idx = 0
    for idx, ln in enumerate(lines[:15]):
        norm = _norm_header(ln)
        if any(k in norm for k in ("data", "date")) and any(
            k in norm for k in ("valor", "amount", "credito", "debito", "lancamento", "descricao", "historico")
        ):
            header_idx = idx
            break

    reader = csv.DictReader(io.StringIO("\n".join(lines[header_idx:])), delimiter=delimiter)
    if not reader.fieldnames:
        return [], text

    col_map = {_norm_header(c): c for c in reader.fieldnames if c}

    def find_col(candidates: tuple[str, ...]) -> str | None:
        for cand in candidates:
            for norm, orig in col_map.items():
                if cand == norm or cand in norm:
                    return orig
        return None

    date_col = find_col(("data lancamento", "data movimento", "data", "date", "dt"))
    desc_col = find_col(("descricao", "historico", "lancamento", "detalhes", "memo", "title", "estabelecimento"))
    amt_col = find_col(("valor", "amount", "vlr", "quantia"))
    credit_col = find_col(("credito", "entrada", "receita"))
    debit_col = find_col(("debito", "saida", "despesa"))
    type_col = find_col(("tipo", "natureza", "dc", "d c"))
    id_col = find_col(("identificador", "id", "fitid", "documento", "doc"))

    transactions: list[ParsedBankTx] = []
    index_lines: list[str] = []

    for row in reader:
        tx_date = parse_br_date(str(row.get(date_col, "") if date_col else ""))
        if not tx_date:
            continue

        raw_desc = str(row.get(desc_col, "") if desc_col else "").strip() or "Lançamento CSV"
        raw_desc = re.sub(r"\s+", " ", raw_desc)

        signed_val: float | None = None
        if amt_col and row.get(amt_col):
            signed_val = parse_br_money(str(row.get(amt_col, "")))
            if signed_val is not None and type_col and row.get(type_col):
                t_val = _norm_header(str(row.get(type_col, "")))
                if t_val in ("d", "debito", "saida", "debit"):
                    signed_val = -abs(signed_val)
                elif t_val in ("c", "credito", "entrada", "credit"):
                    signed_val = abs(signed_val)
        else:
            c_val = parse_br_money(str(row.get(credit_col, ""))) if credit_col else None
            d_val = parse_br_money(str(row.get(debit_col, ""))) if debit_col else None
            if c_val and abs(c_val) > 0:
                signed_val = abs(c_val)
            elif d_val and abs(d_val) > 0:
                signed_val = -abs(d_val)

        if signed_val is None or abs(signed_val) < 1e-9:
            continue

        direction = "credit" if signed_val > 0 else "debit"
        amount = round(abs(signed_val), 2)
        fitid = str(row.get(id_col, "") if id_col else "").strip()

        fp = build_tx_fingerprint(
            bank_account_id=bank_account_id,
            date=tx_date,
            amount=amount,
            direction=direction,
            raw_description=raw_desc,
            fitid=fitid,
        )
        transactions.append(
            ParsedBankTx(
                date=tx_date,
                amount=amount,
                direction=direction,
                raw_description=raw_desc,
                fitid=fitid,
                fingerprint_hash=fp,
            )
        )
        index_lines.append(f"{tx_date} | {direction.upper()} | R$ {amount:.2f} | {raw_desc}")

    return transactions, "\n".join(index_lines) or text
