"""Testes Fase 6 + Evoluções Co-PO:
- Criptografia Fernet de tokens ERP
- Login Restrito SaaS (JWT + Allowlist workspace_members + Bloqueio 401/403)
- Hub ERP Bidirecional (Olist OAuth state, Sync+Reconcile 1-clique, Push Preview e Trava Anti-Duplicidade)
- Conciliação N:1, Agenda Matinal WhatsApp, Trava de Mês Fechado (HTTP 409) e Trilha de Auditoria
"""

from __future__ import annotations

import jwt

from app.core.config import settings
from app.core.crypto import decrypt_credentials, encrypt_credentials
from app.services.erp.olist_connector import build_oauth_state, verify_oauth_state


def test_fernet_crypto_and_oauth_state_signing():
    secret_payload = {"access_token": "tok-super-secreto-123", "refresh_token": "ref-456"}
    encrypted = encrypt_credentials(secret_payload)
    assert "tok-super-secreto-123" not in encrypted
    assert decrypt_credentials(encrypted) == secret_payload

    state = build_oauth_state("ws-1", "client-elite-99")
    ws_id, client_id = verify_oauth_state(state)
    assert ws_id == "ws-1" and client_id == "client-elite-99"


def test_saas_restricted_login_allowlist_and_roles(test_env, monkeypatch):
    client = test_env["client"]
    jwt_secret = "zwei-test-jwt-secret-hs256-32bytes-minimum-key!"
    monkeypatch.setattr(settings, "app_mode", "saas")
    monkeypatch.setattr(settings, "supabase_jwt_secret", jwt_secret)
    monkeypatch.setattr(settings, "bootstrap_admin_email", "vinicius@zweicoorp.com.br")

    def make_token(uid: str, email: str) -> str:
        return jwt.encode({"sub": uid, "email": email}, jwt_secret, algorithm="HS256")

    # 1) Sem token -> 401
    assert client.get("/api/v1/clients").status_code == 401

    # 2) Intruso tentando entrar antes do bootstrap -> 403
    intruder_tok = make_token("u-intruder", "intruso@hacker.com")
    r_intruder = client.get("/api/v1/clients", headers={"Authorization": f"Bearer {intruder_tok}"})
    assert r_intruder.status_code == 403

    # 3) Tech Lead autorizado faz 1º login -> vira Owner automaticamente
    owner_tok = make_token("u-owner", "vinicius@zweicoorp.com.br")
    r_owner = client.get("/api/v1/health", headers={"Authorization": f"Bearer {owner_tok}"})
    assert r_owner.status_code == 200
    assert r_owner.json()["user_role"] == "owner"

    # 4) Intruso continua bloqueado após bootstrap -> 403
    assert client.get("/api/v1/clients", headers={"Authorization": f"Bearer {intruder_tok}"}).status_code == 403

    # 5) Owner autoriza analista do escritório -> analista passa a entrar (200) e ao desativar volta a 403
    add_res = client.post(
        "/api/v1/team/members",
        headers={"Authorization": f"Bearer {owner_tok}"},
        json={"email": "analista@zweicoorp.com.br", "full_name": "Analista Escritório", "role": "analyst"},
    )
    assert add_res.status_code == 201
    member_id = add_res.json()["id"]

    analyst_tok = make_token("u-analyst", "analista@zweicoorp.com.br")
    assert client.get("/api/v1/clients", headers={"Authorization": f"Bearer {analyst_tok}"}).status_code == 200

    # Bloqueia analista
    client.patch(
        f"/api/v1/team/members/{member_id}",
        headers={"Authorization": f"Bearer {owner_tok}"},
        json={"is_active": False},
    )
    assert client.get("/api/v1/clients", headers={"Authorization": f"Bearer {analyst_tok}"}).status_code == 403


def test_bidirectional_erp_hub_push_preview_and_idempotency(test_env):
    client = test_env["client"]
    cid = client.post("/api/v1/clients", json={"name": "Elite Rodas Hub", "erp_type": "olist"}).json()["id"]

    # Salva conexão criptografada + mapeamento De/Para
    conn_res = client.post(
        f"/api/v1/clients/{cid}/erp/connections",
        json={"provider": "olist", "client_id_oauth": "app-elite", "default_erp_account_id": "ACC-99"},
    )
    assert conn_res.status_code == 200
    assert "oauth_authorize_url" in conn_res.json()[0]

    # Ingere extrato pagando a Light (842.30 — em aberto no Demo ERP) + tarifa bancária avulsa (39.90)
    csv_bank = (
        "Data;Descricao;Valor\n"
        "10/11/2026;PAGTO BOLETO LIGHT SERVICOS ELETRICIDADE;-842,30\n"
        "18/11/2026;TARIFA PACOTE PJ;-39,90\n"
    ).encode("utf-8")
    client.post(
        f"/api/v1/clients/{cid}/inbox/ingest",
        data={"competence_month": "2026-11"},
        files=[("files", ("extrato.csv", csv_bank, "text/csv"))],
    )

    # Botão 1: Atualizar do ERP & Conciliar em 1 clique
    sync_rec = client.post(
        f"/api/v1/clients/{cid}/erp/sync-and-reconcile",
        json={
            "provider": "demo",
            "competence_month": "2026-11",
            "dry_run": False,
            "auto_reconcile": True,
            "tolerance_amount": 0.05,
            "tolerance_days": 2,
        },
    )
    assert sync_rec.status_code == 200
    assert sync_rec.json()["reconciled"] is True

    # Aprova conciliados + aprova tarifa avulsa para ser criada no ERP
    client.post(f"/api/v1/clients/{cid}/reconciliation/approve-matched?competence_month=2026-11")
    rec_items = client.get(f"/api/v1/clients/{cid}/reconciliation?competence_month=2026-11").json()["items"]
    tarifa_item = next(i for i in rec_items if i["bank_transaction"] and i["bank_transaction"]["amount"] == 39.90)
    client.patch(f"/api/v1/reconciliation/{tarifa_item['id']}", json={"approved": True})

    # Botão 2 (Passo A): Prévia obrigatória (dry_run=True)
    preview = client.post(
        f"/api/v1/clients/{cid}/erp/push",
        json={"provider": "demo", "competence_month": "2026-11", "dry_run": True, "allow_create_missing_entries": True},
    ).json()
    assert preview["settle_ready_count"] == 1
    assert preview["create_ready_count"] == 1
    assert preview["executed_success_count"] == 0

    # Botão 2 (Passo B): Execução confirmada (dry_run=False)
    exec1 = client.post(
        f"/api/v1/clients/{cid}/erp/push",
        json={"provider": "demo", "competence_month": "2026-11", "dry_run": False, "allow_create_missing_entries": True},
    ).json()
    assert exec1["executed_success_count"] == 2
    assert exec1["executed_error_count"] == 0

    # Clicar novamente em Enviar NÃO pode duplicar nenhuma baixa nem lançamento!
    exec2 = client.post(
        f"/api/v1/clients/{cid}/erp/push",
        json={"provider": "demo", "competence_month": "2026-11", "dry_run": False, "allow_create_missing_entries": True},
    ).json()
    assert exec2["executed_success_count"] == 0
    assert exec2["skipped_count"] >= 2


def test_n_to_1_grouping_month_lock_morning_agenda_and_audit(test_env):
    client = test_env["client"]
    cid = client.post("/api/v1/clients", json={"name": "Cliente N1 e Lock", "erp_type": "vhsys_sheet"}).json()["id"]

    # 1 pagamento de R$ 2.000,00 quitando 2 títulos do ERP (R$ 1.200,00 + R$ 800,00) -> N:1 automático!
    csv_erp = (
        "Vencimento;Fornecedor;Valor;Tipo;Status;Descricao\n"
        "10/11/2026;Fornecedor Duplo;1200,00;Pagar;Aberto;Parcela 1\n"
        "10/11/2026;Fornecedor Duplo;800,00;Pagar;Aberto;Parcela 2\n"
    ).encode("utf-8")
    csv_bank = "Data;Descricao;Valor\n10/11/2026;PIX ENVIADO FORNECEDOR DUPLO;-2000,00\n".encode("utf-8")

    client.post(
        f"/api/v1/clients/{cid}/inbox/ingest",
        data={"competence_month": "2026-11", "doc_type_hint": "erp_sheet"},
        files=[("files", ("pagar_erp.csv", csv_erp, "text/csv"))],
    )
    client.post(
        f"/api/v1/clients/{cid}/inbox/ingest",
        data={"competence_month": "2026-11", "doc_type_hint": "statement"},
        files=[("files", ("extrato.csv", csv_bank, "text/csv"))],
    )

    rec = client.post(
        f"/api/v1/clients/{cid}/reconciliation/run",
        json={"competence_month": "2026-11", "tolerance_amount": 0.05, "tolerance_days": 2, "receipt_required_min_amount": 250.0},
    ).json()
    assert rec["matched_count"] == 2
    assert all(i["match_type"] == "auto_group_n_to_1" for i in rec["items"])

    # Dashboard traz Agenda Matinal WhatsApp
    dash = client.get(f"/api/v1/clients/{cid}/dashboard?competence_month=2026-11").json()
    assert dash["upcoming_schedule"] is not None
    assert "Agenda Financeira" in dash["upcoming_schedule"]["morning_whatsapp_text"]

    # Trava de Competência (Close Month Lock) bloqueia novas ingestões com 409
    lock_res = client.post(
        f"/api/v1/clients/{cid}/month-lock",
        json={"competence_month": "2026-11", "lock": True, "notes": "Fechado pelo Tech Lead"},
    )
    assert lock_res.status_code == 200
    assert lock_res.json()["is_locked"] is True

    blocked = client.post(
        f"/api/v1/clients/{cid}/inbox/ingest",
        data={"competence_month": "2026-11"},
        files=[("files", ("novo.csv", csv_bank, "text/csv"))],
    )
    assert blocked.status_code == 409

    # Trilha de auditoria populada
    logs = client.get("/api/v1/audit-logs").json()
    assert len(logs) >= 3
