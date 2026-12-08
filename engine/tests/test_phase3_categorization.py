"""Testes Fase 3 — Limpeza Bancária, Heurística BR e Memória de Categorias por Cliente."""

from __future__ import annotations

from app.services.categorization.cleaner import clean_statement_description, normalize_merchant_pattern


def test_cleaner_and_pattern_normalization():
    raw = "PIX ENVIADO 05/11 LIGHT SERVICOS DE ELETRICIDADE S A CNPJ 60.444.437/0001-46"
    cleaned = clean_statement_description(raw)
    assert cleaned.startswith("Pix - ")
    pattern = normalize_merchant_pattern(raw)
    assert "LIGHT" in pattern
    assert "CNPJ" not in pattern
    assert "60" not in pattern


def test_heuristic_and_learned_memory_rule(test_env):
    client = test_env["client"]
    cid = client.post("/api/v1/clients", json={"name": "Elite Teste Cat", "cnpj": ""}).json()["id"]
    cats = client.get(f"/api/v1/clients/{cid}/categories").json()
    marketing_cat = next(c for c in cats if "Marketing" in c["name"])

    csv1 = (
        "Data;Descricao;Valor\n"
        "05/11/2026;PAGTO BOLETO LIGHT SERVICOS ELETRICIDADE;-500,00\n"
        "06/11/2026;PIX ENVIADO AGENCIA CRIATIVA STUDIO;-900,00\n"
    ).encode("utf-8")

    client.post(
        f"/api/v1/clients/{cid}/inbox/ingest",
        data={"competence_month": "2026-11"},
        files=[("files", ("extrato_nov.csv", csv1, "text/csv"))],
    )
    txs = client.get(f"/api/v1/clients/{cid}/transactions?competence_month=2026-11").json()
    light_tx = next(t for t in txs if "LIGHT" in t["raw_description"])
    agencia_tx = next(t for t in txs if "AGENCIA" in t["raw_description"])

    assert light_tx["category_confidence"] == "heuristic"
    assert "Energia" in (light_tx["category_name"] or "")
    assert agencia_tx["category_id"] is None

    # Ensina a regra para AGENCIA CRIATIVA STUDIO
    upd = client.patch(
        f"/api/v1/transactions/{agencia_tx['id']}/category",
        json={"category_id": marketing_cat["id"], "memorize_rule": True, "apply_retroactive": True},
    )
    assert upd.status_code == 200
    assert upd.json()["rule_saved"] is True

    # Importa mês seguinte com o mesmo fornecedor — deve classificar automaticamente como exact_rule
    csv2 = "Data;Descricao;Valor\n06/12/2026;PIX ENVIADO AGENCIA CRIATIVA STUDIO;-950,00\n".encode("utf-8")
    client.post(
        f"/api/v1/clients/{cid}/inbox/ingest",
        data={"competence_month": "2026-12"},
        files=[("files", ("extrato_dez.csv", csv2, "text/csv"))],
    )
    dec_txs = client.get(f"/api/v1/clients/{cid}/transactions?competence_month=2026-12").json()
    assert len(dec_txs) == 1
    assert dec_txs[0]["category_id"] == marketing_cat["id"]
    assert dec_txs[0]["category_confidence"] == "exact_rule"
