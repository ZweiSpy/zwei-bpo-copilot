"""Pipeline OCR Híbrido de Comprovantes (Local + Cloud Serverless):
1. PDF nativo via pdfplumber / pypdf (<15ms)
2. OCR Local via RapidOCR (quando instalado no Desktop)
3. OCR Cloud via Gemini Flash Vision (quando GEMINI_API_KEY está configurada na Vercel)
"""

from __future__ import annotations

import base64
import io
import re
from dataclasses import dataclass, field

import httpx
import pdfplumber
from pypdf import PdfReader

from app.core.config import settings
from app.services.parsers.csv_parser import parse_br_date, parse_br_money

MIN_NATIVE_TEXT_LEN = 40

BANCOS_BR = (
    ("Nubank", ("nubank", "nu pagamentos")),
    ("Itaú", ("itau", "itaú", "unibanco")),
    ("Bradesco", ("bradesco",)),
    ("Santander", ("santander",)),
    ("Banco do Brasil", ("banco do brasil", "bb s.a", "bb sa")),
    ("Caixa", ("caixa economica", "caixa econômica", "cef")),
    ("Inter", ("banco inter", "inter s.a")),
    ("Cora", ("cora scd", "cora pagamentos", "cora")),
    ("Sicredi", ("sicredi",)),
    ("Sicoob", ("sicoob",)),
    ("BTG Pactual", ("btg pactual", "btg")),
    ("Stone", ("stone pagamentos", "stone")),
    ("Mercado Pago", ("mercado pago",)),
    ("PagBank", ("pagbank", "pagseguro")),
    ("C6 Bank", ("c6 bank", "banco c6")),
)

_OCR_INSTANCE = None
_OCR_CHECKED = False


def _get_rapidocr():
    global _OCR_INSTANCE, _OCR_CHECKED
    if _OCR_CHECKED:
        return _OCR_INSTANCE
    _OCR_CHECKED = True
    try:
        from rapidocr_onnxruntime import RapidOCR  # type: ignore

        _OCR_INSTANCE = RapidOCR()
    except Exception:
        try:
            from rapidocr import RapidOCR  # type: ignore

            _OCR_INSTANCE = RapidOCR()
        except Exception:
            _OCR_INSTANCE = None
    return _OCR_INSTANCE


def _run_gemini_vision_ocr(file_bytes: bytes, mime_type: str) -> tuple[str, bool]:
    api_key = settings.gemini_api_key.strip()
    if not api_key:
        return "", False
    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={api_key}"
    prompt = (
        "Transcreva fielmente todo o texto visível deste comprovante financeiro brasileiro, "
        "incluindo Data do pagamento, Valor Pago (R$), Favorecido, Pagador, CPF/CNPJ e Banco."
    )
    body = {
        "contents": [
            {
                "parts": [
                    {"text": prompt},
                    {
                        "inline_data": {
                            "mime_type": mime_type,
                            "data": base64.b64encode(file_bytes).decode("ascii"),
                        }
                    },
                ]
            }
        ]
    }
    try:
        with httpx.Client(timeout=20.0) as client:
            resp = client.post(url, json=body)
            resp.raise_for_status()
            data = resp.json()
        candidates = data.get("candidates") or []
        if not candidates:
            return "", False
        parts = candidates[0].get("content", {}).get("parts") or []
        txt = "\n".join(str(p.get("text") or "") for p in parts).strip()
        return txt, bool(txt)
    except Exception:
        return "", False


@dataclass
class ParsedReceipt:
    extracted_text: str = ""
    ocr_used: bool = False
    amount: float | None = None
    date: str | None = None
    counterparty: str = ""
    cpf_cnpj: str = ""
    bank: str = ""
    payment_type: str = ""
    extra: dict[str, str] = field(default_factory=dict)


def _extract_pdf_native_text(content: bytes) -> str:
    parts: list[str] = []
    try:
        with pdfplumber.open(io.BytesIO(content)) as pdf:
            for page in pdf.pages:
                txt = page.extract_text() or ""
                if txt.strip():
                    parts.append(txt.strip())
    except Exception:
        pass
    joined = "\n".join(parts).strip()
    if len(joined) >= MIN_NATIVE_TEXT_LEN:
        return joined

    try:
        reader = PdfReader(io.BytesIO(content))
        pypdf_parts = [(p.extract_text() or "").strip() for p in reader.pages]
        alt = "\n".join(p for p in pypdf_parts if p).strip()
        if len(alt) > len(joined):
            return alt
    except Exception:
        pass
    return joined


def _run_ocr_on_image_bytes(image_bytes: bytes, mime_type: str = "image/png") -> tuple[str, bool]:
    ocr = _get_rapidocr()
    if ocr is not None:
        try:
            result, _ = ocr(image_bytes)
            if result:
                lines = [str(item[1]).strip() for item in result if len(item) >= 2 and item[1]]
                return "\n".join(lines), True
        except Exception:
            pass
    return _run_gemini_vision_ocr(image_bytes, mime_type)


def _extract_receipt_fields(text: str) -> ParsedReceipt:
    parsed = ParsedReceipt(extracted_text=text)
    if not text.strip():
        return parsed

    lower = text.lower()
    for label, keywords in BANCOS_BR:
        if any(kw in lower for kw in keywords):
            parsed.bank = label
            break

    if "pix" in lower:
        parsed.payment_type = "PIX"
    elif "boleto" in lower or "codigo de barras" in lower or "código de barras" in lower:
        parsed.payment_type = "Boleto"
    elif "ted" in lower:
        parsed.payment_type = "TED"
    elif "doc" in lower:
        parsed.payment_type = "DOC"
    elif "cartao" in lower or "cartão" in lower:
        parsed.payment_type = "Cartão"

    labeled_amt = re.search(
        r"(?:valor\s*(?:pago|total|transferido|do\s*pagamento|da\s*transfer[eê]ncia)?|total\s*pago)\s*[:\-]?\s*R?\$?\s*([\d.]+,\d{2})",
        text,
        re.IGNORECASE,
    )
    if labeled_amt:
        val = parse_br_money(labeled_amt.group(1))
        if val is not None:
            parsed.amount = round(abs(val), 2)
    else:
        all_rs = re.findall(r"R\$\s*([\d.]+,\d{2})", text, re.IGNORECASE)
        if all_rs:
            vals = [abs(v) for s in all_rs if (v := parse_br_money(s)) is not None]
            if vals:
                parsed.amount = round(max(vals), 2)

    date_match = re.search(
        r"(?:data(?:\s*do\s*pagamento|\s*da\s*transfer[eê]ncia)?|pago\s*em|realizado\s*em)\s*[:\-]?\s*(\d{2}/\d{2}/\d{4})",
        text,
        re.IGNORECASE,
    )
    if date_match:
        parsed.date = parse_br_date(date_match.group(1))
    else:
        any_date = re.search(r"\b(\d{2}/\d{2}/\d{4}|\d{4}-\d{2}-\d{2})\b", text)
        if any_date:
            parsed.date = parse_br_date(any_date.group(1))

    cnpj_match = re.search(r"\b\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2}\b", text)
    cpf_match = re.search(r"\b\d{3}\.\d{3}\.\d{3}-\d{2}\b", text)
    if cnpj_match:
        parsed.cpf_cnpj = cnpj_match.group(0)
    elif cpf_match:
        parsed.cpf_cnpj = cpf_match.group(0)

    fav_match = re.search(
        r"(?:favorecido|benefici[aá]rio|destinat[aá]rio|para|recebedor|nome\s*do\s*recebedor)\s*[:\-]\s*([^\r\n]{3,90})",
        text,
        re.IGNORECASE,
    )
    if fav_match:
        candidate = re.sub(r"\s+", " ", fav_match.group(1)).strip(" :-")
        parsed.counterparty = candidate[:180]

    parsed.extra = {"bank": parsed.bank, "payment_type": parsed.payment_type}
    return parsed


def extract_receipt_data(content: bytes, filename: str) -> ParsedReceipt:
    lower = filename.lower()
    text = ""
    ocr_used = False

    if lower.endswith(".pdf"):
        text = _extract_pdf_native_text(content)
        if len(text) < MIN_NATIVE_TEXT_LEN:
            txt_gem, used_gem = _run_gemini_vision_ocr(content, "application/pdf")
            if used_gem:
                text, ocr_used = txt_gem, True
            else:
                try:
                    with pdfplumber.open(io.BytesIO(content)) as pdf:
                        ocr_chunks: list[str] = []
                        for page in pdf.pages[:3]:
                            img = page.to_image(resolution=180).original
                            buf = io.BytesIO()
                            img.save(buf, format="PNG")
                            chunk, used = _run_ocr_on_image_bytes(buf.getvalue(), "image/png")
                            if used:
                                ocr_used = True
                            if chunk:
                                ocr_chunks.append(chunk)
                        if ocr_chunks:
                            text = "\n".join(ocr_chunks)
                except Exception:
                    pass
    elif lower.endswith((".png", ".jpg", ".jpeg", ".webp", ".bmp")):
        mime = "image/jpeg" if lower.endswith((".jpg", ".jpeg")) else "image/png"
        text, ocr_used = _run_ocr_on_image_bytes(content, mime)
    elif lower.endswith(".txt"):
        text = content.decode("utf-8", errors="ignore")

    parsed = _extract_receipt_fields(text)
    parsed.ocr_used = ocr_used
    return parsed
