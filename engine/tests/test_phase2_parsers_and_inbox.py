"""Testes Fase 2 — Parsers (OFX, CSV, XML NF-e, Planilha ERP), Comprovante PDF e SHA-256."""

from __future__ import annotations

import io
from fpdf import FPDF
from openpyxl import Workbook

from app.services.ocr.receipt_ocr import extract_receipt_data
from app.services.parsers.csv_parser import parse_csv_statement
from app.services.parsers.ofx_parser import parse_ofx
from app.services.parsers.spreadsheet_parser import parse_erp_spreadsheet
from app.services.parsers.xml_nfe_parser import parse_xml_nfe


def test_ofx_and_csv_parsers():
    ofx_bytes = b"""OFXHEADER:100
<OFX><BANKTRANLIST>
<STMTTRN><TRNTYPE>CREDIT<DTPOSTED>20261108120000<TRNAMT>1500.50<FITID>TX1<MEMO>PIX RECEBIDO CLIENTE X</STMTTRN>
<STMTTRN><TRNTYPE>DEBIT<DTPOSTED>20261109120000<TRNAMT>-250.00<FITID>TX2<MEMO>BOLETO ENEL ENERGIA</STMTTRN>
</BANKTRANLIST></OFX>"""
    txs, _ = parse_ofx(ofx_bytes, "acc-1")
    assert len(txs) == 2
    assert txs[0].direction == "credit" and txs[0].amount == 1500.50 and txs[0].date == "2026-11-08"
    assert txs[1].direction == "debit" and txs[1].amount == 250.00 and txs[1].date == "2026-11-09"

    csv_bytes = "Data;Descricao;Valor\n05/11/2026;PIX ENVIADO FORNECEDOR ABC;-1.250,75\n06/11/2026;RECEBIMENTO STONE;3.400,00\n".encode("utf-8")
    csv_txs, _ = parse_csv_statement(csv_bytes, "acc-1")
    assert len(csv_txs) == 2
    assert csv_txs[0].direction == "debit" and csv_txs[0].amount == 1250.75
    assert csv_txs[1].direction == "credit" and csv_txs[1].amount == 3400.00


def test_xml_nfe_and_erp_spreadsheet_parsers():
    xml = b"""<?xml version="1.0" encoding="UTF-8"?>
    <nfeProc xmlns="http://www.portalfiscal.inf.br/nfe"><NFe><infNFe Id="NFe33261199999999000199550010000012341000123412">
    <ide><nNF>1234</nNF><dhEmi>2026-11-05T09:00:00-03:00</dhEmi></ide>
    <emit><CNPJ>99999999000199</CNPJ><xNome>Distribuidora Solar LTDA</xNome></emit>
    <dest><CNPJ>11111111000111</CNPJ><xNome>Elite Rodas</xNome></dest>
    <det nItem="1"><prod><xProd>Carregador 60V</xProd></prod></det>
    <total><ICMSTot><vNF>980.40</vNF></ICMSTot></total>
    </infNFe></NFe></nfeProc>"""
    nfe = parse_xml_nfe(xml)
    assert nfe.numero == "1234"
    assert nfe.valor_total == 980.40
    assert nfe.emitente_cnpj == "99999999000199"
    assert "Carregador 60V" in nfe.itens

    wb = Workbook()
    ws = wb.active
    ws.append(["Vencimento", "Fornecedor", "CPF/CNPJ", "Valor", "Tipo", "Status", "Descricao"])
    ws.append(["10/11/2026", "Fornecedor VHSYS", "12.345.678/0001-90", "450,00", "Pagar", "Pago", "Pecas scooter"])
    buf = io.BytesIO()
    wb.save(buf)
    rows, _ = parse_erp_spreadsheet(buf.getvalue(), "contas_pagar_vhsys.xlsx", source="vhsys_sheet")
    assert len(rows) == 1
    assert rows[0].amount == 450.00 and rows[0].entry_type == "payable" and rows[0].status == "paid"


def test_receipt_pdf_extraction_and_sha256_antiduplicity(test_env):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=11)
    pdf.cell(0, 8, "COMPROVANTE PIX - NUBANK", new_x="LMARGIN", new_y="NEXT")
    pdf.cell(0, 8, "Data do pagamento: 12/11/2026", new_x="LMARGIN", new_y="NEXT")
    pdf.cell(0, 8, "Valor Pago: R$ 715,90", new_x="LMARGIN", new_y="NEXT")
    pdf.cell(0, 8, "Favorecido: Oficina Central Pecas LTDA", new_x="LMARGIN", new_y="NEXT")
    pdf.cell(0, 8, "CNPJ: 44.555.666/0001-77", new_x="LMARGIN", new_y="NEXT")
    pdf_bytes = bytes(pdf.output())

    parsed = extract_receipt_data(pdf_bytes, "comp_pix.pdf")
    assert parsed.amount == 715.90
    assert parsed.date == "2026-11-12"
    assert parsed.bank == "Nubank"
    assert parsed.payment_type == "PIX"
    assert parsed.cpf_cnpj == "44.555.666/0001-77"

    # Teste de bloqueio de duplicata SHA-256 na API
    client = test_env["client"]
    cid = client.post("/api/v1/clients", json={"name": "Cliente Hash", "cnpj": ""}).json()["id"]

    r1 = client.post(
        f"/api/v1/clients/{cid}/inbox/ingest",
        data={"competence_month": "2026-11"},
        files=[("files", ("comp_pix.pdf", pdf_bytes, "application/pdf"))],
    )
    assert r1.status_code == 200
    assert r1.json()["imported_count"] == 1
    assert r1.json()["duplicate_count"] == 0

    r2 = client.post(
        f"/api/v1/clients/{cid}/inbox/ingest",
        data={"competence_month": "2026-11"},
        files=[("files", ("comp_pix_copia.pdf", pdf_bytes, "application/pdf"))],
    )
    assert r2.status_code == 200
    assert r2.json()["imported_count"] == 0
    assert r2.json()["duplicate_count"] == 1
