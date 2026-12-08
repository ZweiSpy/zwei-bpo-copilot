"""Cofre & Busca Fiscal Ninja (evolução do ZBot Pesquisa Avançada).

Suporta:
- Operadores booleanos AND (E) / OR (OU) para múltiplos termos (separados por vírgula ou ';')
- Busca Regex imune a pontuação/formatação para CNPJs, CPFs, chaves NF-e e valores
- Geração de snippet contextual destacado
"""

from __future__ import annotations

import re
import unicodedata

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.entities import Document
from app.models.schemas import VaultSearchHit, VaultSearchResponse


def _strip_accents(text: str) -> str:
    norm = unicodedata.normalize("NFD", text or "")
    return "".join(ch for ch in norm if unicodedata.category(ch) != "Mn")


def _split_terms(query: str) -> list[str]:
    if not query or not query.strip():
        return []
    if "," in query or ";" in query:
        raw = re.split(r"[,;]+", query)
    else:
        raw = [query]
    return [t.strip() for t in raw if t.strip()]


def _build_flexible_pattern(term: str) -> re.Pattern[str]:
    """Cria Regex imune a pontuação/quebra de linha para CNPJs, CPFs e códigos numéricos."""
    digits_only = re.sub(r"\D", "", term)
    # Se termo for majoritariamente numérico (ex: CNPJ, CPF, chave NF-e, valor)
    if len(digits_only) >= 5 and len(digits_only) >= len(term.replace(" ", "")) * 0.65:
        pattern = r"[\.\-/\s,]*".join(re.escape(ch) for ch in digits_only)
        return re.compile(pattern, re.IGNORECASE)
    escaped = re.escape(_strip_accents(term))
    escaped = re.sub(r"\\\s+", r"\\s+", escaped)
    return re.compile(escaped, re.IGNORECASE)


def _extract_snippet(original_text: str, patterns: list[re.Pattern[str]], radius: int = 90) -> str:
    clean_orig = re.sub(r"\s+", " ", original_text or "").strip()
    if not clean_orig:
        return "(Sem texto extraído — arquivo binário ou aguardando OCR)"
    norm_orig = _strip_accents(clean_orig)
    for pat in patterns:
        m = pat.search(norm_orig)
        if m:
            start = max(0, m.start() - radius)
            end = min(len(clean_orig), m.end() + radius)
            prefix = "..." if start > 0 else ""
            suffix = "..." if end < len(clean_orig) else ""
            return f"{prefix}{clean_orig[start:end]}{suffix}"
    return clean_orig[: radius * 2] + ("..." if len(clean_orig) > radius * 2 else "")


def search_vault(
    db: Session,
    workspace_id: str,
    client_id: str,
    query: str = "",
    operator: str = "AND",
    doc_type: str | None = None,
    competence_month: str | None = None,
) -> VaultSearchResponse:
    """Pesquisa em todos os documentos arquivados do cliente com lógica E/OU e Regex flexível."""
    stmt = select(Document).where(
        Document.workspace_id == workspace_id,
        Document.client_id == client_id,
    )
    if doc_type and doc_type != "all":
        stmt = stmt.where(Document.doc_type == doc_type)
    if competence_month and competence_month != "all":
        stmt = stmt.where(Document.competence_month == competence_month)

    docs = db.scalars(stmt.order_by(Document.created_at.desc())).all()
    terms = _split_terms(query)
    compiled = [(t, _build_flexible_pattern(t)) for t in terms]

    hits: list[VaultSearchHit] = []
    for doc in docs:
        searchable_raw = " | ".join(
            [
                doc.filename or "",
                doc.parsed_counterparty or "",
                doc.parsed_cpf_cnpj or "",
                doc.parsed_date or "",
                f"{doc.parsed_amount:.2f}" if doc.parsed_amount is not None else "",
                doc.extracted_text or "",
            ]
        )
        searchable_norm = _strip_accents(searchable_raw)

        if not compiled:
            matched_terms: list[str] = []
            is_match = True
        else:
            matched_terms = [t for t, pat in compiled if pat.search(searchable_norm)]
            if operator.upper() == "OR":
                is_match = len(matched_terms) > 0
            else:
                is_match = len(matched_terms) == len(compiled)

        if not is_match:
            continue

        matched_patterns = [pat for t, pat in compiled if t in matched_terms]
        snippet = _extract_snippet(doc.extracted_text or doc.filename, matched_patterns)

        hits.append(
            VaultSearchHit(
                document_id=doc.id,
                filename=doc.filename,
                doc_type=doc.doc_type,
                competence_month=doc.competence_month,
                parsed_date=doc.parsed_date,
                parsed_amount=doc.parsed_amount,
                parsed_counterparty=doc.parsed_counterparty,
                parsed_cpf_cnpj=doc.parsed_cpf_cnpj,
                ocr_used=doc.ocr_used,
                matched_terms=matched_terms,
                snippet=snippet,
            )
        )

    return VaultSearchResponse(
        total_hits=len(hits),
        terms=terms,
        operator=operator.upper(),
        hits=hits,
    )
