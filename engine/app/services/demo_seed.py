"""Gerador de lote de demonstração (anonimizado) para validação rápida do Piloto Elite Rodas."""

from __future__ import annotations

import io
from fpdf import FPDF
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.storage import StorageAdapter
from app.models.entities import BankAccount, Client
from app.services.categorization.rule_engine import seed_default_categories
from app.services.erp.olist_client import sync_olist_entries
from app.services.inbox_service import ingest_files_batch
from app.services.reconciliation.matcher import run_reconciliation


def _build_demo_ofx(competence_month: str) -> bytes:
    ym = competence_month.replace("-", "")
    ofx = f"""OFXHEADER:100
DATA:OFXSGML
VERSION:102
<OFX>
<BANKMSGSRSV1>
<STMTTRNRS>
<STMTRS>
<BANKTRANLIST>
<STMTTRN>
<TRNTYPE>DEBIT
<DTPOSTED>{ym}05120000
<TRNAMT>-4850.00
<FITID>DEMO-{ym}-01
<MEMO>PIX ENVIADO 05/{competence_month[5:7]} BATERIAS VOLT BRASIL DISTRIBUIDORA LTDA CNPJ 12.345.678/0001-90
</STMTTRN>
<STMTTRN>
<TRNTYPE>CREDIT
<DTPOSTED>{ym}07143000
<TRNAMT>7990.00
<FITID>DEMO-{ym}-02
<MEMO>PIX RECEBIDO CLIENTE JOAO SILVA VENDA SCOOTER X13
</STMTTRN>
<STMTTRN>
<TRNTYPE>DEBIT
<DTPOSTED>{ym}10101500
<TRNAMT>-842.30
<FITID>DEMO-{ym}-03
<MEMO>PAGTO BOLETO LIGHT SERVICOS DE ELETRICIDADE S A
</STMTTRN>
<STMTTRN>
<TRNTYPE>CREDIT
<DTPOSTED>{ym}12160000
<TRNAMT>6490.00
<FITID>DEMO-{ym}-04
<MEMO>RECEBIMENTO STONE PAGAMENTOS VENDA SCOOTER DOT
</STMTTRN>
<STMTTRN>
<TRNTYPE>DEBIT
<DTPOSTED>{ym}15110000
<TRNAMT>-1212.50
<FITID>DEMO-{ym}-05
<MEMO>PIX ENVIADO TRANSPORTADORA EXPRESSO SUL LTDA FRETE
</STMTTRN>
<STMTTRN>
<TRNTYPE>DEBIT
<DTPOSTED>{ym}18090000
<TRNAMT>-49.90
<FITID>DEMO-{ym}-06
<MEMO>TARIFA MANUTENCAO CONTA PJ
</STMTTRN>
<STMTTRN>
<TRNTYPE>DEBIT
<DTPOSTED>{ym}22170000
<TRNAMT>-1450.00
<FITID>DEMO-{ym}-07
<MEMO>PIX ENVIADO REFORMA SALAO SHOWROOM SEM NOTA
</STMTTRN>
</BANKTRANLIST>
</STMTRS>
</STMTTRNRS>
</BANKMSGSRSV1>
</OFX>
"""
    return ofx.encode("utf-8")


def _build_demo_nfe_xml(competence_month: str) -> bytes:
    xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<nfeProc xmlns="http://www.portalfiscal.inf.br/nfe" versao="4.00">
  <NFe>
    <infNFe Id="NFe33261112345678000190550010000040811000408112" versao="4.00">
      <ide>
        <nNF>4081</nNF>
        <dhEmi>{competence_month}-05T10:20:00-03:00</dhEmi>
      </ide>
      <emit>
        <CNPJ>12345678000190</CNPJ>
        <xNome>Baterias Volt Brasil Distribuidora LTDA</xNome>
      </emit>
      <dest>
        <CNPJ>00000000000199</CNPJ>
        <xNome>Elite Rodas Mobilidade Eletrica LTDA</xNome>
      </dest>
      <det nItem="1">
        <prod>
          <xProd>Bateria Litio 60V 20Ah para Scooter Eletrica</xProd>
        </prod>
      </det>
      <total>
        <ICMSTot>
          <vNF>4850.00</vNF>
        </ICMSTot>
      </total>
    </infNFe>
  </NFe>
</nfeProc>
"""
    return xml.encode("utf-8")


def _build_demo_receipt_pdf(competence_month: str) -> bytes:
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 14)
    pdf.cell(0, 10, "COMPROVANTE DE PAGAMENTO PIX - BANCO INTER", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", size=11)
    y, m = competence_month.split("-")
    lines = [
        f"Data do pagamento: 10/{m}/{y}",
        "Valor Pago: R$ 842,30",
        "Favorecido: Light Servicos de Eletricidade SA",
        "CNPJ: 60.444.437/0001-46",
        "Tipo: Boleto / PIX",
        "Autenticacao: ZWEI-DEMO-LIGHT-1029",
    ]
    for ln in lines:
        pdf.cell(0, 8, ln, new_x="LMARGIN", new_y="NEXT")
    out = pdf.output()
    return bytes(out)


def seed_elite_rodas_demo(
    db: Session,
    storage: StorageAdapter,
    workspace_id: str,
    competence_month: str = "2026-11",
) -> dict:
    """Cria cliente piloto Elite Rodas (se não existir) e ingere um lote sintético completo."""
    client = db.scalar(
        select(Client).where(Client.workspace_id == workspace_id, Client.name == "Elite Rodas (Piloto)")
    )
    if not client:
        client = Client(
            workspace_id=workspace_id,
            name="Elite Rodas (Piloto)",
            cnpj="00.000.000/0001-99",
            erp_type="olist",
            notes="Cliente piloto oficial para validação BPO + Olist ERP v3.",
        )
        db.add(client)
        db.flush()

    seed_default_categories(db, workspace_id, client.id)
    account = db.scalar(
        select(BankAccount).where(BankAccount.workspace_id == workspace_id, BankAccount.client_id == client.id)
    )
    if not account:
        account = BankAccount(
            workspace_id=workspace_id,
            client_id=client.id,
            bank_name="Banco Inter PJ",
            agency="0001",
            account_number="102938-4",
            initial_balance=12500.00,
        )
        db.add(account)
        db.commit()

    batch = ingest_files_batch(
        db=db,
        storage=storage,
        workspace_id=workspace_id,
        client_id=client.id,
        competence_month=competence_month,
        bank_account_id=account.id,
        files=[
            (f"extrato_inter_{competence_month}.ofx", "application/x-ofx", _build_demo_ofx(competence_month)),
            (f"nfe_4081_baterias_volt_{competence_month}.xml", "application/xml", _build_demo_nfe_xml(competence_month)),
            (f"comprovante_light_{competence_month}.pdf", "application/pdf", _build_demo_receipt_pdf(competence_month)),
        ],
    )
    olist_res = sync_olist_entries(
        db=db,
        workspace_id=workspace_id,
        client_id=client.id,
        competence_month=competence_month,
        mode="demo",
        dry_run=False,
    )
    matches = run_reconciliation(
        db=db,
        workspace_id=workspace_id,
        client_id=client.id,
        competence_month=competence_month,
    )
    return {
        "client_id": client.id,
        "client_name": client.name,
        "competence_month": competence_month,
        "files_imported": batch.imported_count,
        "transactions_created": batch.transactions_created,
        "olist_imported": olist_res.imported_count,
        "reconciliation_items": len(matches),
    }
