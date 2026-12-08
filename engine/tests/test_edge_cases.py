"""Testes complementares de borda (Planilha VHSYS E2E, ajuste manual de conciliação e remoção de regras)."""

from __future__ import annotations

import io
from openpyxl import Workbook


def test_vhsys_excel_ingest_and_manual_reconciliation_override(test_env):
    client = test_env["client"]
    cid = client.post(
        "/api/v1/clients",
        json={"name": "Cliente VHSYS Teste", "cnpj": "55.555.555/0001-55", "erp_type": "vhsys_sheet"},
    ).json()["id"]

    # Planilha VHSYS com 1 conta a pagar
    wb = Workbook()
    ws = wb.active
    ws.append(["Vencimento", "Fornecedor", "CPF/CNPJ", "Valor", "Tipo", "Status", "Descricao"])
    ws.append(["15/11/2026", "Distribuidora Alfa", "11.222.333/0001-44", "1.000,00", "Pagar", "Pago", "Compra mercadoria"])
    buf = io.BytesIO()
    wb.save(buf)

    # Extrato CSV com valor R$ 1.008,00 (diferença de R$ 8,00 -> Divergente!)
    csv_bank = "Data;Descricao;Valor\n16/11/2026;PIX ENVIADO DISTRIBUIDORA ALFA;-1.008,00\n".encode("utf-8")

    r = client.post(
        f"/api/v1/clients/{cid}/inbox/ingest",
        data={"competence_month": "2026-11"},
        files=[
            ("files", ("contas_vhsys_nov.xlsx", buf.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")),
            ("files", ("extrato_nov.csv", csv_bank, "text/csv")),
        ],
    )
    assert r.status_code == 200
    assert r.json()["imported_count"] == 2
    assert r.json()["erp_entries_created"] == 1
    assert r.json()["transactions_created"] == 1

    recon = client.post(
        f"/api/v1/clients/{cid}/reconciliation/run",
        json={"competence_month": "2026-11", "tolerance_amount": 0.05, "tolerance_days": 2, "receipt_required_min_amount": 250.0},
    ).json()
    assert recon["divergent_count"] == 1
    match_id = recon["items"][0]["id"]
    assert recon["items"][0]["diff_amount"] == 8.0

    # Analista aprova divergência com nota explicativa (juros/taxa)
    upd = client.patch(
        f"/api/v1/reconciliation/{match_id}",
        json={"status": "matched", "approved": True, "notes": "Diferença de R$ 8,00 confirmada como tarifa de atraso."},
    )
    assert upd.status_code == 200
    assert upd.json()["approved"] is True
    assert upd.json()["status"] == "matched"
