"""Testes Fase 1 — Carteira Multi-Cliente, Contas Bancárias e Isolamento por client_id."""

from __future__ import annotations


def test_health_and_client_crud_with_default_categories(test_env):
    client = test_env["client"]

    h = client.get("/api/v1/health")
    assert h.status_code == 200
    assert h.json()["mode"] == "desktop"

    res = client.post(
        "/api/v1/clients",
        json={"name": "Elite Rodas LTDA", "cnpj": "11.111.111/0001-11", "erp_type": "olist"},
    )
    assert res.status_code == 201
    cl = res.json()
    cid = cl["id"]

    # Deve criar plano de contas padrão automaticamente
    cats = client.get(f"/api/v1/clients/{cid}/categories").json()
    assert len(cats) >= 15
    assert any(c["type"] == "income" for c in cats)
    assert any(c["type"] == "expense" for c in cats)

    # Criar conta bancária
    acc = client.post(
        f"/api/v1/clients/{cid}/accounts",
        json={"bank_name": "Inter PJ", "agency": "0001", "account_number": "9999-1", "initial_balance": 5000.0},
    )
    assert acc.status_code == 201
    assert acc.json()["bank_name"] == "Inter PJ"

    listed = client.get("/api/v1/clients").json()
    assert len(listed) == 1
    assert len(listed[0]["bank_accounts"]) == 1


def test_strict_client_isolation(test_env):
    client = test_env["client"]
    c1 = client.post("/api/v1/clients", json={"name": "Empresa Alfa", "cnpj": "11.000.000/0001-01"}).json()["id"]
    c2 = client.post("/api/v1/clients", json={"name": "Empresa Beta", "cnpj": "22.000.000/0001-02"}).json()["id"]

    ofx = b"""<OFX><BANKTRANLIST>
    <STMTTRN><TRNTYPE>DEBIT<DTPOSTED>20261105<TRNAMT>-300.00<FITID>A1<MEMO>PAGAMENTO ALFA</STMTTRN>
    </BANKTRANLIST></OFX>"""

    ing = client.post(
        f"/api/v1/clients/{c1}/inbox/ingest",
        data={"competence_month": "2026-11"},
        files=[("files", ("alfa.ofx", ofx, "application/x-ofx"))],
    )
    assert ing.status_code == 200
    assert ing.json()["transactions_created"] == 1

    # Empresa Beta não pode ver documentos nem transações da Alfa
    assert len(client.get(f"/api/v1/clients/{c1}/transactions?competence_month=2026-11").json()) == 1
    assert len(client.get(f"/api/v1/clients/{c2}/transactions?competence_month=2026-11").json()) == 0
    assert len(client.get(f"/api/v1/clients/{c2}/documents?competence_month=2026-11").json()) == 0
