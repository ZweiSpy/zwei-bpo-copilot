"""Testes Fase 5 — Cofre Fiscal Ninja (E/OU + CNPJ Regex), Radar de Caixa e Relatórios PDF/Excel."""

from __future__ import annotations

import io
from openpyxl import load_workbook


def test_vault_ninja_search_and_executive_reports(test_env):
    client = test_env["client"]
    seed = client.post("/api/v1/demo/seed-elite-rodas?competence_month=2026-11").json()
    cid = seed["client_id"]

    # 1) Busca CNPJ sem pontuação encontra documento com CNPJ formatado (Light: 60.444.437/0001-46)
    res_cnpj = client.post(
        "/api/v1/vault/search",
        json={"client_id": cid, "query": "60444437000146", "operator": "AND"},
    )
    assert res_cnpj.status_code == 200
    assert res_cnpj.json()["total_hits"] >= 1
    assert any("light" in h["filename"].lower() for h in res_cnpj.json()["hits"])

    # 2) Busca booleana AND vs OR
    res_and = client.post(
        "/api/v1/vault/search",
        json={"client_id": cid, "query": "Bateria, Light", "operator": "AND"},
    ).json()
    res_or = client.post(
        "/api/v1/vault/search",
        json={"client_id": cid, "query": "Bateria, Light", "operator": "OR"},
    ).json()
    assert res_or["total_hits"] > res_and["total_hits"]

    # 3) Dashboard Radar de Caixa
    dash = client.get(f"/api/v1/clients/{cid}/dashboard?competence_month=2026-11")
    assert dash.status_code == 200
    d = dash.json()
    assert d["total_income"] == 14480.00
    assert d["total_expense"] > 0
    assert len(d["dre_groups"]) >= 2
    assert len(d["portfolio_thermometer"]) >= 1

    # 4) Relatório PDF Executivo
    pdf_resp = client.get(f"/api/v1/clients/{cid}/reports/pdf?competence_month=2026-11")
    assert pdf_resp.status_code == 200
    assert pdf_resp.content.startswith(b"%PDF")
    assert len(pdf_resp.content) > 1500

    # 5) Relatório Excel com 5 abas
    xlsx_resp = client.get(f"/api/v1/clients/{cid}/reports/excel?competence_month=2026-11")
    assert xlsx_resp.status_code == 200
    wb = load_workbook(io.BytesIO(xlsx_resp.content))
    assert wb.sheetnames == [
        "Resumo_DRE",
        "Extrato_Categorizado",
        "Conciliacao",
        "Pendencias",
        "Documentos_Cofre",
    ]
