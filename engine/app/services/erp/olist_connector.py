"""Conector Bidirecional Olist ERP API v3 (OAuth 2.0 + Pull + Baixa/Criação)."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
from typing import Any
from urllib.parse import urlencode

import httpx

from app.core.config import settings
from app.services.erp.base import NormalizedErpEntry


def build_oauth_state(workspace_id: str, client_id: str) -> str:
    payload = json.dumps({"w": workspace_id, "c": client_id, "ts": int(time.time())}, separators=(",", ":")).encode("utf-8")
    b64 = base64.urlsafe_b64encode(payload).decode("utf-8").rstrip("=")
    sig = hmac.new(settings.encryption_master_key.encode("utf-8"), b64.encode("utf-8"), hashlib.sha256).hexdigest()[:24]
    return f"{b64}.{sig}"


def verify_oauth_state(state: str) -> tuple[str, str]:
    if "." not in (state or ""):
        raise ValueError("State OAuth inválido.")
    b64, sig = state.rsplit(".", 1)
    expected = hmac.new(settings.encryption_master_key.encode("utf-8"), b64.encode("utf-8"), hashlib.sha256).hexdigest()[:24]
    if not hmac.compare_digest(sig, expected):
        raise ValueError("Assinatura do state OAuth inválida.")
    pad = "=" * (-len(b64) % 4)
    data = json.loads(base64.urlsafe_b64decode(b64 + pad).decode("utf-8"))
    if int(time.time()) - int(data.get("ts", 0)) > 1800:
        raise ValueError("Sessão OAuth expirada (mais de 30 minutos). Tente novamente.")
    return str(data["w"]), str(data["c"])


def build_olist_authorize_url(workspace_id: str, client_id: str, custom_client_id: str = "") -> str:
    oauth_cid = (custom_client_id or settings.olist_client_id).strip()
    if not oauth_cid:
        return ""
    params = {
        "client_id": oauth_cid,
        "redirect_uri": settings.resolved_olist_redirect_uri,
        "response_type": "code",
        "scope": "openid",
        "state": build_oauth_state(workspace_id, client_id),
    }
    return f"{settings.olist_auth_url}?{urlencode(params)}"


def exchange_olist_code_for_tokens(
    code: str,
    client_id_oauth: str = "",
    client_secret_oauth: str = "",
    redirect_uri: str = "",
) -> dict[str, Any]:
    cid = (client_id_oauth or settings.olist_client_id).strip()
    csec = (client_secret_oauth or settings.olist_client_secret).strip()
    redir = (redirect_uri or settings.resolved_olist_redirect_uri).strip()
    if not (cid and csec):
        raise ValueError("OLIST_CLIENT_ID e OLIST_CLIENT_SECRET são obrigatórios para concluir o OAuth 2.0.")

    payload = {
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": redir,
        "client_id": cid,
        "client_secret": csec,
    }
    with httpx.Client(timeout=20.0) as client:
        resp = client.post(settings.olist_token_url, data=payload)
        resp.raise_for_status()
        return resp.json()


class OlistConnector:
    provider_name = "olist"

    def __init__(self, creds: dict[str, Any] | None = None, on_token_refresh=None) -> None:
        c = creds or {}
        self.base_url = settings.olist_base_url.rstrip("/")
        self.token_url = settings.olist_token_url
        self.access_token = str(c.get("access_token") or settings.olist_access_token or "").strip()
        self.refresh_token = str(c.get("refresh_token") or settings.olist_refresh_token or "").strip()
        self.client_id = str(c.get("client_id") or settings.olist_client_id or "").strip()
        self.client_secret = str(c.get("client_secret") or settings.olist_client_secret or "").strip()
        self._on_token_refresh = on_token_refresh

    @property
    def is_configured(self) -> bool:
        return bool(self.access_token or (self.refresh_token and self.client_id and self.client_secret))

    def _refresh(self) -> str:
        if not (self.refresh_token and self.client_id and self.client_secret):
            raise RuntimeError("Credenciais OAuth2 do Olist insuficientes para renovar access_token.")
        payload = {
            "grant_type": "refresh_token",
            "refresh_token": self.refresh_token,
            "client_id": self.client_id,
            "client_secret": self.client_secret,
        }
        with httpx.Client(timeout=20.0) as client:
            resp = client.post(self.token_url, data=payload)
            resp.raise_for_status()
            data = resp.json()
        self.access_token = str(data.get("access_token") or "").strip()
        if data.get("refresh_token"):
            self.refresh_token = str(data["refresh_token"]).strip()
        if self._on_token_refresh:
            self._on_token_refresh(self.access_token, self.refresh_token)
        return self.access_token

    def _request(self, method: str, path: str, params: dict[str, Any] | None = None, json_body: dict[str, Any] | None = None) -> dict[str, Any]:
        if not self.access_token:
            self._refresh()
        url = f"{self.base_url}{path}"
        for attempt in range(3):
            headers = {"Authorization": f"Bearer {self.access_token}", "Accept": "application/json"}
            with httpx.Client(timeout=25.0) as client:
                resp = client.request(method, url, headers=headers, params=params, json=json_body)
            if resp.status_code == 401 and attempt == 0 and self.refresh_token:
                self._refresh()
                continue
            if resp.status_code == 429:
                time.sleep(1.5 * (attempt + 1))
                continue
            resp.raise_for_status()
            return resp.json() if resp.content else {"status": "ok"}
        raise RuntimeError(f"Falha ao comunicar com Olist API ({method} {path}).")

    @staticmethod
    def _normalize(item: dict[str, Any], entry_type: str, fallback_date: str) -> NormalizedErpEntry:
        contato = item.get("contato") or {}
        if isinstance(contato, str):
            cp_name, cp_doc = contato, ""
        else:
            cp_name = str(contato.get("nome") or item.get("nomeCliente") or item.get("fornecedor") or "Contato Olist")
            cp_doc = str(contato.get("cpfCnpj") or contato.get("cnpj") or "")
        due = str(item.get("vencimento") or item.get("dataVencimento") or fallback_date)[:10]
        pay_raw = item.get("dataPagamento") or item.get("dataLiquidacao")
        pay_date = str(pay_raw)[:10] if pay_raw else None
        amt = round(abs(float(item.get("valor") or item.get("valorOriginal") or 0.0)), 2)
        sit = str(item.get("situacao") or "").lower()
        if any(k in sit for k in ("pago", "liquid", "receb", "baix")):
            st = "paid"
        elif "cancel" in sit:
            st = "canceled"
        else:
            st = "paid" if pay_date else "open"

        return NormalizedErpEntry(
            external_id=str(item.get("id") or ""),
            entry_type=entry_type,
            due_date=due,
            payment_date=pay_date,
            amount=amt,
            counterparty=cp_name,
            cpf_cnpj=cp_doc,
            description=str(item.get("historico") or item.get("observacoes") or cp_name),
            status=st,
            document_number=str(item.get("numeroDocumento") or item.get("nroDocumento") or ""),
            raw_data=item,
        )

    def pull_entries(self, data_inicial: str, data_final: str) -> tuple[list[NormalizedErpEntry], list[NormalizedErpEntry]]:
        p_data = self._request(
            "GET",
            "/contas-pagar",
            params={"dataInicialVencimento": data_inicial, "dataFinalVencimento": data_final, "limit": 100},
        )
        r_data = self._request(
            "GET",
            "/contas-receber",
            params={"dataInicialVencimento": data_inicial, "dataFinalVencimento": data_final, "limit": 100},
        )
        payables = [self._normalize(i, "payable", data_inicial) for i in (p_data.get("itens") or p_data.get("data") or [])]
        receivables = [self._normalize(i, "receivable", data_inicial) for i in (r_data.get("itens") or r_data.get("data") or [])]
        return payables, receivables

    def fetch_remote_catalog(self) -> dict[str, list[dict[str, str]]]:
        accounts: list[dict[str, str]] = []
        categories: list[dict[str, str]] = []
        try:
            acc_res = self._request("GET", "/contas-correntes", params={"limit": 100})
            for a in acc_res.get("itens") or acc_res.get("data") or []:
                accounts.append({"id": str(a.get("id")), "name": str(a.get("descricao") or a.get("nome") or "Conta Olist")})
        except Exception:
            pass
        try:
            cat_res = self._request("GET", "/categorias-receita-despesa", params={"limit": 100})
            for c in cat_res.get("itens") or cat_res.get("data") or []:
                categories.append({"id": str(c.get("id")), "name": str(c.get("descricao") or c.get("nome") or "Categoria Olist")})
        except Exception:
            pass
        return {"accounts": accounts, "categories": categories}

    def settle_entry(
        self,
        entry_type: str,
        remote_entry_id: str,
        payment_date: str,
        paid_amount: float,
        fee_or_diff: float = 0.0,
        remote_account_id: str = "",
    ) -> dict[str, Any]:
        endpoint = f"/contas-pagar/{remote_entry_id}/baixar" if entry_type == "payable" else f"/contas-receber/{remote_entry_id}/baixar"
        body: dict[str, Any] = {
            "data": payment_date,
            "valorPago": round(paid_amount, 2),
        }
        if fee_or_diff > 0:
            body["juros"] = round(abs(fee_or_diff), 2)
        elif fee_or_diff < 0:
            body["desconto"] = round(abs(fee_or_diff), 2)
        if remote_account_id:
            body["contaDestino"] = {"id": int(remote_account_id) if remote_account_id.isdigit() else remote_account_id}
        return self._request("POST", endpoint, json_body=body)

    def create_entry(
        self,
        entry_type: str,
        date: str,
        amount: float,
        description: str,
        counterparty: str = "",
        remote_account_id: str = "",
        remote_category_id: str = "",
    ) -> dict[str, Any]:
        endpoint = "/contas-pagar" if entry_type == "payable" else "/contas-receber"
        body: dict[str, Any] = {
            "vencimento": date,
            "dataEmissao": date,
            "valor": round(amount, 2),
            "historico": description,
        }
        if counterparty:
            body["contato"] = {"nome": counterparty}
        if remote_category_id:
            body["categoria"] = {"id": int(remote_category_id) if remote_category_id.isdigit() else remote_category_id}
        created = self._request("POST", endpoint, json_body=body)
        new_id = str(created.get("id") or "")
        if new_id:
            try:
                self.settle_entry(entry_type, new_id, date, amount, 0.0, remote_account_id)
            except Exception:
                pass
        return created
