"""Parser OFX (SGML 1.x e XML 2.x) otimizado para bancos brasileiros."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass


@dataclass(frozen=True)
class ParsedBankTx:
    date: str  # YYYY-MM-DD
    amount: float  # sempre positivo
    direction: str  # credit | debit
    raw_description: str
    fitid: str
    fingerprint_hash: str


def build_tx_fingerprint(
    bank_account_id: str,
    date: str,
    amount: float,
    direction: str,
    raw_description: str,
    fitid: str = "",
) -> str:
    """Gera assinatura determinística para anti-duplicidade de lançamentos bancários."""
    norm_desc = re.sub(r"\s+", " ", (raw_description or "").strip().upper())
    key = (
        f"{bank_account_id}|FITID:{fitid.strip()}"
        if fitid.strip()
        else f"{bank_account_id}|{date}|{amount:.2f}|{direction}|{norm_desc}"
    )
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


def _decode_bytes(raw: bytes) -> str:
    for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("latin-1", errors="replace")


def _extract_tag(block: str, tag: str) -> str:
    # Suporta tanto XML (<TAG>valor</TAG>) quanto SGML (<TAG>valor\n)
    xml_match = re.search(rf"<{tag}>(.*?)</{tag}>", block, re.IGNORECASE | re.DOTALL)
    if xml_match:
        return xml_match.group(1).strip()
    sgml_match = re.search(rf"<{tag}>\s*([^\r\n<]+)", block, re.IGNORECASE)
    if sgml_match:
        return sgml_match.group(1).strip()
    return ""


def _parse_ofx_date(raw_date: str) -> str:
    digits = re.sub(r"\D", "", raw_date or "")
    if len(digits) >= 8:
        return f"{digits[0:4]}-{digits[4:6]}-{digits[6:8]}"
    return "1970-01-01"


def _parse_amount(raw_amt: str) -> float:
    cleaned = (raw_amt or "").strip().replace(" ", "")
    if "," in cleaned and "." in cleaned:
        if cleaned.rfind(",") > cleaned.rfind("."):
            cleaned = cleaned.replace(".", "").replace(",", ".")
        else:
            cleaned = cleaned.replace(",", "")
    elif "," in cleaned:
        cleaned = cleaned.replace(",", ".")
    return float(cleaned)


def parse_ofx(content: bytes, bank_account_id: str) -> tuple[list[ParsedBankTx], str]:
    """Extrai lançamentos de um arquivo OFX e retorna (transacoes, texto_indexavel)."""
    text = _decode_bytes(content)
    blocks = re.findall(r"<STMTTRN>(.*?)</STMTTRN>", text, re.IGNORECASE | re.DOTALL)
    if not blocks:
        # Fallback SGML sem tag de fechamento </STMTTRN>
        parts = re.split(r"<STMTTRN>", text, flags=re.IGNORECASE)[1:]
        blocks = [re.split(r"</BANKTRANLIST>|</STMTTRN>", p, maxsplit=1, flags=re.IGNORECASE)[0] for p in parts]

    transactions: list[ParsedBankTx] = []
    index_lines: list[str] = []

    for block in blocks:
        raw_amt = _extract_tag(block, "TRNAMT")
        if not raw_amt:
            continue
        try:
            signed_val = _parse_amount(raw_amt)
        except ValueError:
            continue
        if abs(signed_val) < 1e-9:
            continue

        trntype = _extract_tag(block, "TRNTYPE").upper()
        direction = "credit" if signed_val > 0 else "debit"
        if signed_val == 0 and trntype in ("CREDIT", "DEP", "DIRECTDEP"):
            direction = "credit"

        amount = round(abs(signed_val), 2)
        tx_date = _parse_ofx_date(_extract_tag(block, "DTPOSTED"))
        fitid = _extract_tag(block, "FITID")
        memo = _extract_tag(block, "MEMO")
        name = _extract_tag(block, "NAME")
        if name and memo and name.upper() not in memo.upper():
            raw_desc = f"{name} - {memo}"
        else:
            raw_desc = memo or name or trntype or "Lançamento Bancário"
        raw_desc = re.sub(r"\s+", " ", raw_desc).strip()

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

    return transactions, "\n".join(index_lines)
