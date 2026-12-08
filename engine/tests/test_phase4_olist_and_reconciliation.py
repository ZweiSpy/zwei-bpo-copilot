"""Testes Fase 4 — Conector Olist ERP v3 (Dry-Run/Demo) e Motor de Conciliação Cruzada."""

from __future__ import annotations


def test_olist_dry_run_vs_real_persist_and_reconciliation_traffic_light(test_env):
    client = test_env["client"]
    cid = client.post("/api/v1/clients", json={"name": "Elite Rodas Test", "erp_type": "olist"}).json()["id"]

    # Dry-run não persiste no banco
    dry = client.post(
        f"/api/v1/clients/{cid}/erp/olist/sync",
        json={"competence_month": "2026-11", "mode": "demo", "dry_run": True},
    )
    assert dry.status_code == 200
    assert dry.json()["dry_run"] is True
    assert len(client.get(f"/api/v1/clients/{cid}/erp/entries?competence_month=2026-11").json()) == 0

    # Seed completo do Piloto Elite Rodas
    seed = client.post("/api/v1/demo/seed-elite-rodas?competence_month=2026-11")
    assert seed.status_code == 200
    pilot_id = seed.json()["client_id"]

    recon = client.get(f"/api/v1/clients/{pilot_id}/reconciliation?competence_month=2026-11").json()
    # Deve ter itens nas 3 filas do semáforo (Verde, Amarelo e Vermelho)
    assert recon["matched_count"] >= 4
    assert recon["divergent_count"] >= 2
    assert recon["orphan_count"] >= 2
    assert "pendências" in recon["pendency_whatsapp_text"].lower()

    # Aprovar todos conciliados em lote
    appr = client.post(f"/api/v1/clients/{pilot_id}/reconciliation/approve-matched?competence_month=2026-11")
    assert appr.status_code == 200
    assert appr.json()["approved_now"] == recon["matched_count"]

    # Re-executar conciliação deve preservar os aprovados
    rerun = client.post(
        f"/api/v1/clients/{pilot_id}/reconciliation/run",
        json={"competence_month": "2026-11", "tolerance_amount": 0.05, "tolerance_days": 2, "receipt_required_min_amount": 250.0},
    ).json()
    assert rerun["approved_count"] == recon["matched_count"]
