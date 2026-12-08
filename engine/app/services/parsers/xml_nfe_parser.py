"""Parser XML fiscal (NF-e / NFC-e / NFS-e) agnóstico a namespace."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field


@dataclass
class ParsedNFe:
    chave_acesso: str = ""
    numero: str = ""
    data_emissao: str | None = None
    valor_total: float | None = None
    emitente_nome: str = ""
    emitente_cnpj: str = ""
    destinatario_nome: str = ""
    destinatario_cpf_cnpj: str = ""
    itens: list[str] = field(default_factory=list)
    extracted_text: str = ""


def _local(tag: str) -> str:
    return tag.split("}", 1)[-1] if "}" in tag else tag


def _find_first_text(elem: ET.Element | None, *local_names: str) -> str:
    if elem is None:
        return ""
    targets = set(local_names)
    for node in elem.iter():
        if _local(node.tag) in targets and node.text and node.text.strip():
            return node.text.strip()
    return ""


def _find_first_elem(root: ET.Element, *local_names: str) -> ET.Element | None:
    targets = set(local_names)
    for node in root.iter():
        if _local(node.tag) in targets:
            return node
    return None


def _extract_iso_date(raw: str) -> str | None:
    m = re.search(r"(\d{4}-\d{2}-\d{2})", raw or "")
    return m.group(1) if m else None


def parse_xml_nfe(content: bytes) -> ParsedNFe:
    """Extrai dados fiscais estruturados e texto completo pesquisável de um XML de nota."""
    result = ParsedNFe()
    try:
        root = ET.fromstring(content)
    except ET.ParseError:
        text = content.decode("utf-8", errors="ignore")
        result.extracted_text = text
        return result

    # Chave de acesso NF-e
    chave = _find_first_text(root, "chNFe")
    if not chave:
        inf_nfe = _find_first_elem(root, "infNFe")
        if inf_nfe is not None:
            raw_id = inf_nfe.attrib.get("Id", "")
            chave = re.sub(r"^NFe", "", raw_id)
    result.chave_acesso = chave

    result.numero = _find_first_text(root, "nNF", "Numero", "NumeroNfse")
    result.data_emissao = _extract_iso_date(
        _find_first_text(root, "dhEmi", "dEmi", "DataEmissao")
    )

    val_str = _find_first_text(root, "vNF", "ValorServicos", "ValorLiquidoNfse", "vPag")
    if val_str:
        try:
            result.valor_total = round(float(val_str.replace(",", ".")), 2)
        except ValueError:
            result.valor_total = None

    emit = _find_first_elem(root, "emit", "PrestadorServico", "Prestador")
    result.emitente_nome = _find_first_text(emit, "xNome", "RazaoSocial", "xFant")
    result.emitente_cnpj = _find_first_text(emit, "CNPJ", "CPF", "Cnpj")

    dest = _find_first_elem(root, "dest", "TomadorServico", "Tomador")
    result.destinatario_nome = _find_first_text(dest, "xNome", "RazaoSocial")
    result.destinatario_cpf_cnpj = _find_first_text(dest, "CNPJ", "CPF", "Cnpj", "Cpf")

    for node in root.iter():
        if _local(node.tag) in ("xProd", "Discriminacao") and node.text and node.text.strip():
            result.itens.append(node.text.strip())

    # Texto completo indexável para o Cofre Fiscal Ninja
    all_texts = [node.text.strip() for node in root.iter() if node.text and node.text.strip()]
    summary_header = (
        f"NFE {result.numero} | Chave: {result.chave_acesso} | Emissao: {result.data_emissao} | "
        f"Valor: {result.valor_total} | Emitente: {result.emitente_nome} ({result.emitente_cnpj}) | "
        f"Destinatario: {result.destinatario_nome} ({result.destinatario_cpf_cnpj})"
    )
    result.extracted_text = summary_header + "\n" + " ".join(all_texts)
    return result
