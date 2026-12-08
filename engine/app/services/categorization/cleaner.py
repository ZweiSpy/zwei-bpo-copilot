"""Limpeza e normalização de descrições bancárias brasileiras.

Evolução em Python da lógica validada no Zwei Finance (categoryRuleEngine.ts).
"""

from __future__ import annotations

import re
import unicodedata


def clean_statement_description(raw: str) -> str:
    """Remove ruídos repetitivos de extratos bancários mantendo leitura humana limpa."""
    if not raw or not raw.strip():
        return "Lançamento Importado"

    cleaned = re.sub(r"\r?\n", " ", raw)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()

    cleaned = re.sub(r"^(COMPRA\s+CARTAO\s+(DEB|CRED|DEBITO|CREDITO)\s*[-:]?\s*)", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"^(COMPRA\s+NO\s+DEBITO\s*[-:]?\s*)", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"^(PAGAMENTO\s+EFETUADO\s*[-:]?\s*)", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"^(PAGTO\s+BOLETO\s*[-:]?\s*)", "Boleto - ", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(
        r"^(TRANSFERENCIA\s+PIX\s+(ENVIADA|RECEBIDA)\s*[-:]?\s*)",
        "Pix - ",
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(r"^(PIX\s+(ENVIADO|RECEBIDO)\s*[-:]?\s*)", "Pix - ", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s+\d{2}/\d{2}(/\d{2,4})?$", "", cleaned).strip()

    return cleaned or raw.strip()


def normalize_merchant_pattern(raw: str) -> str:
    """Extrai padrão estável de fornecedor/estabelecimento para memória de categorias.

    Ex.:
      'PIX ENVIADO 05/11 LIGHT SERVICOS DE ELETRICIDADE S A CNPJ 60.444.437/0001-46'
      -> 'LIGHT ELETRICIDADE'
    """
    if not raw or not raw.strip():
        return ""

    norm = unicodedata.normalize("NFD", raw.upper())
    norm = "".join(ch for ch in norm if unicodedata.category(ch) != "Mn")

    # Remove prefixos e termos genéricos bancários
    norm = re.sub(
        r"\b(COMPRA|CARTAO|DEBITO|CREDITO|DEB|CRED|PIX|ENVIADO|ENVIADA|RECEBIDO|RECEBIDA|"
        r"TRANSF|TRANSFERENCIA|TED|DOC|PAGAMENTO|PAGTO|BOLETO|TITULO|SISDEB|EFETUADO|"
        r"DA|DE|DO|DOS|DAS|NO|NA|EM|PARA|POR|COM|SEM|CNPJ|CPF)\b",
        " ",
        norm,
    )
    norm = re.sub(r"\b(PAG|IFD|MP|PG|EBN|UBER|DL|GOOGLE)\s*\*", r"\1 ", norm)
    norm = re.sub(r"\b(LTDA|MEI|EPP|S/A|SA|S A|EIRELI|COMERCIO|SERVICOS|SERVICO|IMPORTACAO|EXPORTACAO)\b", " ", norm)
    # Remove datas e parcelas
    norm = re.sub(r"\b\d{1,2}/\d{1,2}(/\d{2,4})?\b", " ", norm)
    norm = re.sub(r"\b\d{4}-\d{2}-\d{2}\b", " ", norm)
    # Remove sequências numéricas longas / documentos mascarados
    norm = re.sub(r"[\d.*\-/]{5,}", " ", norm)
    norm = re.sub(r"[^A-Z0-9\s]", " ", norm)
    norm = re.sub(r"\b\d+\b", " ", norm)
    norm = re.sub(r"\s+", " ", norm).strip()

    words = [w for w in norm.split(" ") if len(w) >= 2]
    if not words:
        fallback = re.sub(r"[^A-Z0-9]", "", raw.upper())
        return fallback[:24]
    return " ".join(words[:4])
