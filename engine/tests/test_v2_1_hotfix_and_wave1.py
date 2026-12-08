"""Testes v2.0.1 (Hotfix Serverless Vercel + Fail-Closed) & Onda 1 v2.1:
- Sanitização de DATABASE_URL (senhas com @/#/%, remoção de ?pgbouncer=true, sslmode=require)
- Normalização resiliente de APP_MODE na Vercel (sem ValidationError)
- Endpoints públicos (/public/config, /auth/config, /public/health)
- Ingestão de pacotes .ZIP com proteção Zip-Slip, filtro __MACOSX e desduplicação SHA-256
- Upload Direto via Storage (/inbox/upload-url + /inbox/ingest-uploaded + bloqueio cross-tenant 403)
- Modo Turbo na Mesa de Conciliação (aprovação seletiva min_confidence >= 0.95)
"""

from __future__ import annotations

import io
import zipfile

from sqlalchemy import select

from app.core.config import Settings, sanitize_postgres_url, settings
from app.models.entities import ReconciliationMatch


def test_postgres_url_sanitizer_and_vercel_settings_resilience(monkeypatch):
    # Senha com @, #, ? e / + parâmetro ?pgbouncer=true do Supabase Transaction Pooler
    raw = (
        ' "postgresql://postgres.abcd123:Minh@Senh#Forte?9/1@'
        'aws-0-sa-east-1.pooler.supabase.com:6543/postgres?pgbouncer=true&schema=public" '
    )
    clean = sanitize_postgres_url(raw)
    assert clean.startswith("postgresql+psycopg://postgres.abcd123:")
    assert "Minh%40Senh%23Forte%3F9%2F1@" in clean
    assert "pgbouncer" not in clean
    assert "schema=" not in clean
    assert "sslmode=require" in clean

    # Não deve codificar duas vezes se já estiver URL-encoded
    clean_again = sanitize_postgres_url(clean)
    assert "Minh%40Senh%23Forte%3F9%2F1@" in clean_again

    # Auto-cura do usuário postgres.<project_ref> no Pooler quando SUPABASE_URL é conhecida
    healed = sanitize_postgres_url(
        "postgresql://postgres.typo123:SenhaOk99@aws-0-us-west-2.pooler.supabase.com:6543/postgres",
        supabase_project_ref="eyzgyoohvgcltsfmwbr",
    )
    assert "postgresql+psycopg://postgres.eyzgyoohvgcltsfmwbr:SenhaOk99@" in healed

    # Em ambiente VERCEL=1, APP_MODE com espaços/maiúsculas ou vazio resolve para 'saas'
    monkeypatch.setenv("VERCEL", "1")
    s1 = Settings(app_mode="  SAAS  ")  # type: ignore[arg-type]
    assert s1.app_mode == "saas"
    s2 = Settings(app_mode="")  # type: ignore[arg-type]
    assert s2.app_mode == "saas"


def test_public_config_and_public_health_endpoints(test_env):
    client = test_env["client"]

    r_cfg = client.get("/api/v1/public/config")
    assert r_cfg.status_code == 200
    assert r_cfg.json()["version"] == "2.1.0"

    r_alias = client.get("/api/v1/auth/config")
    assert r_alias.status_code == 200
    assert r_alias.json()["app"] == "Zwei BPO Copilot"

    r_health = client.get("/api/v1/public/health")
    assert r_health.status_code == 200
    assert "db_reachable" in r_health.json()


def test_zip_package_ingestion_zip_slip_and_sha256_dedup(test_env):
    client = test_env["client"]
    cid = client.post("/api/v1/clients", json={"name": "Elite Rodas ZIP", "erp_type": "olist"}).json()["id"]

    csv_bank = (
        "Data;Descricao;Valor\n"
        "12/12/2026;PIX RECEBIDO CLIENTE RODA ARO 17;1850,00\n"
        "13/12/2026;PAGTO ENERGIA CEMIG;-420,50\n"
    ).encode("utf-8")

    xml_nfe = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        "<nfeProc><NFe><infNFe Id=\"NFe31261212345678000199550010000009991000009990\">"
        "<ide><nNF>999</nNF><dhEmi>2026-12-12T10:00:00-03:00</dhEmi></ide>"
        "<emit><CNPJ>12345678000199</CNPJ><xNome>Distribuidora Pneus Sul LTDA</xNome></emit>"
        "<dest><CNPJ>98765432000188</CNPJ><xNome>Elite Rodas LTDA</xNome></dest>"
        "<det nItem=\"1\"><prod><xProd>Jogo Rodas Liga Leve</xProd></prod></det>"
        "<total><ICMSTot><vNF>1850.00</vNF></ICMSTot></total>"
        "</infNFe></NFe></nfeProc>"
    ).encode("utf-8")

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("__MACOSX/._lixo.xml", b"junk")
        zf.writestr(".DS_Store", b"junk")
        zf.writestr("../../tentativa_zip_slip/extrato_dez.csv", csv_bank)
        zf.writestr("notas/nfe_999.xml", xml_nfe)
    zip_bytes = buf.getvalue()

    res1 = client.post(
        f"/api/v1/clients/{cid}/inbox/ingest",
        data={"competence_month": "2026-12"},
        files=[("files", ("pacote_fechamento.zip", zip_bytes, "application/zip"))],
    )
    assert res1.status_code == 200
    body1 = res1.json()
    assert body1["imported_count"] == 2
    assert body1["error_count"] == 0
    assert body1["transactions_created"] == 2

    # Reenviar o mesmo .ZIP bloqueia os 2 arquivos internos por SHA-256
    res2 = client.post(
        f"/api/v1/clients/{cid}/inbox/ingest",
        data={"competence_month": "2026-12"},
        files=[("files", ("pacote_fechamento_copia.zip", zip_bytes, "application/zip"))],
    )
    assert res2.status_code == 200
    assert res2.json()["duplicate_count"] == 2
    assert res2.json()["imported_count"] == 0


def test_direct_storage_ingest_and_cross_tenant_protection(test_env):
    client = test_env["client"]
    storage = test_env["storage"]
    cid = client.post("/api/v1/clients", json={"name": "Cliente Direct Cloud", "erp_type": "olist"}).json()["id"]

    # No modo local/SQLite, upload-url informa direct_upload_supported=False para fallback transparente
    u_res = client.post(
        f"/api/v1/clients/{cid}/inbox/upload-url",
        json={"filename": "lote.zip", "content_type": "application/zip", "size_bytes": 5_000_000},
    )
    assert u_res.status_code == 200
    assert u_res.json()["direct_upload_supported"] is False

    # Simula objeto já gravado na área de staging do mesmo workspace/cliente
    staging_rel = f"ws-zwei-local/{cid}/uploads/temp_extrato.csv"
    target = storage.base_dir / staging_rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes("Data;Descricao;Valor\n15/12/2026;VENDA PIX BALCAO;990,00\n".encode("utf-8"))

    ing = client.post(
        f"/api/v1/clients/{cid}/inbox/ingest-uploaded",
        json={
            "competence_month": "2026-12",
            "uploaded_items": [
                {"storage_key": staging_rel, "filename": "extrato_cloud.csv", "mime_type": "text/csv"}
            ],
        },
    )
    assert ing.status_code == 200
    assert ing.json()["imported_count"] == 1
    assert ing.json()["transactions_created"] == 1
    assert not target.exists()  # arquivo temporário de staging limpo após ingestão

    # Tentativa de ler chave de outro cliente/tenant deve retornar 403 Forbidden
    forbidden = client.post(
        f"/api/v1/clients/{cid}/inbox/ingest-uploaded",
        json={
            "competence_month": "2026-12",
            "uploaded_items": [
                {"storage_key": "ws-outro/cli-invasor/uploads/x.csv", "filename": "x.csv", "mime_type": "text/csv"}
            ],
        },
    )
    assert forbidden.status_code == 403


def test_modo_turbo_selective_high_confidence_approval(test_env):
    client = test_env["client"]
    session_factory = test_env["session_factory"]
    cid = client.post("/api/v1/clients", json={"name": "Cliente Modo Turbo", "erp_type": "olist"}).json()["id"]

    with session_factory() as db:
        m_high = ReconciliationMatch(
            workspace_id="ws-zwei-local",
            client_id=cid,
            competence_month="2026-12",
            status="matched",
            match_type="exact_1_to_1",
            confidence=0.98,
            approved=False,
            notes="Match exato 98%",
        )
        m_medium = ReconciliationMatch(
            workspace_id="ws-zwei-local",
            client_id=cid,
            competence_month="2026-12",
            status="matched",
            match_type="date_window",
            confidence=0.84,
            approved=False,
            notes="Match janela de dias 84%",
        )
        db.add_all([m_high, m_medium])
        db.commit()

    # 1) Botão Modo Turbo (>= 95%) aprova apenas o de 98%
    r_turbo = client.post(
        f"/api/v1/clients/{cid}/reconciliation/approve-matched?competence_month=2026-12&min_confidence=0.95"
    )
    assert r_turbo.status_code == 200
    assert r_turbo.json()["approved_now"] == 1

    with session_factory() as db:
        rows = db.scalars(select(ReconciliationMatch).where(ReconciliationMatch.client_id == cid)).all()
        by_conf = {round(r.confidence, 2): r.approved for r in rows}
        assert by_conf[0.98] is True
        assert by_conf[0.84] is False

    # 2) Aprovar todos conciliados restantes aprova o de 84%
    r_all = client.post(f"/api/v1/clients/{cid}/reconciliation/approve-matched?competence_month=2026-12")
    assert r_all.status_code == 200
    assert r_all.json()["approved_now"] == 1


def test_es256_asymmetric_supabase_jwt_does_not_fail_with_hs256_secret(test_env, monkeypatch):
    """Garante que tokens ES256 modernos do Supabase não quebrem com 'The specified alg value is not allowed'
    mesmo quando SUPABASE_JWT_SECRET (HS256) está preenchido nas variáveis de ambiente."""
    from cryptography.hazmat.primitives.asymmetric import ec
    import jwt as pyjwt
    from app.core import auth as auth_mod

    client = test_env["client"]
    private_key = ec.generate_private_key(ec.SECP256R1())
    es256_token = pyjwt.encode(
        {"sub": "uid-es256-owner", "email": "vinitmiranda@hotmail.com"},
        private_key,
        algorithm="ES256",
    )

    monkeypatch.setattr(settings, "app_mode", "saas")
    monkeypatch.setattr(settings, "supabase_jwt_secret", "legacy-hs256-secret-set-in-vercel")
    monkeypatch.setattr(settings, "supabase_url", "https://eyzgyoohvgcltsfmwbr.supabase.co")
    monkeypatch.setattr(settings, "supabase_anon_key", "anon-test-key")
    monkeypatch.setattr(settings, "bootstrap_admin_email", "vinitmiranda@hotmail.com")

    # Simula fallback /auth/v1/user (ou JWKS) retornando o usuário autenticado
    monkeypatch.setattr(
        auth_mod,
        "_verify_via_supabase_user_endpoint",
        lambda tok: {"uid": "uid-es256-owner", "email": "vinitmiranda@hotmail.com"},
    )

    res = client.get("/api/v1/health", headers={"Authorization": f"Bearer {es256_token}"})
    assert res.status_code == 200
    assert res.json()["user_email"] == "vinitmiranda@hotmail.com"
    assert res.json()["user_role"] == "owner"
