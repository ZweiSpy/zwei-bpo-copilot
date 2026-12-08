"""Conector Bidirecional VHSYS API v2 (para clientes com módulo API ativo)."""

from __future__ import annotations

from typing import Any

import httpx

from app.core.config import settings
from app.services.erp.base import NormalizedErpEntry


class VhsysConnector:
    provider_name = "vhsys"

    def __init__(self, creds: dict[str, Any] | None = None) -> None:
        c = creds or {}
        self.base_url = settings.vhsys_base_url.rstrip("/")
        self.access_token = str(c.get("vhsys_access_token") or "").strip()
        self.secret_token = str(c.get("vhsys_secret_token") or "").strip()

    @property
    def is_configured(self) -> bool:
        return bool(self.access_token and self.secret_token)

    def _headers(self) -> dict[str, str]:
        return {
            "access-token": self.access_token,
            "secret-access-token": self.secret_token,
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

    def _request(self, method: str, path: str, params: dict[str, Any] | None = None, json_body: dict[str, Any] | None = None) -> dict[str, Any]:
        if not self.is_configured:
            raise ValueError("Chaves access-token e secret-access-token do VHSYS não configuradas.")
        url = f"{self.base_url}{path}"
        with httpx.Client(timeout=25.0) as client:
            resp = client.request(method, url, headers=self._headers(), params=params, json=json_body)
            resp.raise_for_status()
            return resp.json() if resp.content else {"status": "ok"}

    @staticmethod
    def _normalize(item: dict[str, Any], entry_type: str, fallback_date: str) -> NormalizedErpEntry:
        due = str(item.get("data_vencimento") or fallback_date)[:10]
        pay_raw = item.get("data_pagamento") or item.get("data_recebimento")
        pay_date = str(pay_raw)[:10] if pay_raw and str(pay_raw) != "0000-00-00" else None
        amt = round(abs(float(item.get("valor_pag") or item.get("valor_rec") or item.get("valor") or 0.0)), 2)
        liq = str(item.get("liquidado_pag") or item.get("liquidado_rec") or "").lower()
        status = "paid" if liq in ("sim", "1", "true") or pay_date else "open"

        return NormalizedErpEntry(
            external_id=str(item.get("id_conta_pag") or item.get("id_conta_rec") or item.get("id") or ""),
            entry_type=entry_type,
            due_date=due,
            payment_date=pay_date,
            amount=amt,
            counterparty=str(item.get("nome_fornecedor") or item.get("nome_cliente") or "Contato VHSYS"),
            cpf_cnpj=str(item.get("cnpj_cpf") or ""),
            description=str(item.get("nome_conta") or item.get("observacoes") or ""),
            status=status,
            document_number=str(item.get("n_documento_pag") or item.get("n_documento_rec") or ""),
            raw_data=item,
        )

    def pull_entries(self, data_inicial: str, data_final: str) -> tuple[list[NormalizedErpEntry], list[NormalizedErpEntry]]:
        p_res = self._request("GET", "/contas-pagar", params={"data_vencimento_min": data_inicial, "data_vencimento_max": data_final, "limit": 100})
        r_res = self._request("GET", "/contas-receber", params={"data_vencimento_min": data_inicial, "data_vencimento_max": data_final, "limit": 100})
        payables = [self._normalize(i, "payable", data_inicial) for i in (p_res.get("data") or [])]
        receivables = [self._normalize(i, "receivable", data_inicial) for i in (r_res.get("data") or [])]
        return payables, receivables

    def fetch_remote_catalog(self) -> dict[str, list[dict[str, str]]]:
        accounts: list[dict[str, str]] = []
        categories: list[dict[str, str]] = []
        try:
            acc = self._request("GET", "/contas-bancarias")
            for a in acc.get("data") or []:
                accounts.append({"id": str(a.get("id_banco_cad") or a.get("id")), "name": str(a.get("nome_banco_cad") or "Banco VHSYS")})
        except Exception:
            pass
        try:
            cat = self._request("GET", "/categorias-financeiras")
            for c in cat.get("data") or []:
                categories.append({"id": str(c.get("id_categoria") or c.get("id")), "name": str(c.get("descricao_categoria") or "Categoria VHSYS")})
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
        endpoint = f"/contas-pagar/{remote_entry_id}/liquidar" if entry_type == "payable" else f"/contas-receber/{remote_entry_id}/liquidar"
        body: dict[str, Any] = {
            "data_pagamento": payment_date,
            "valor_pago": round(paid_amount, 2),
        }
        if fee_or_diff > 0:
            body["valor_juros"] = round(abs(fee_or_diff), 2)
        elif fee_or_diff < 0:
            body["valor_desconto"] = round(abs(fee_or_diff), 2)
        if remote_account_id:
            body["id_banco"] = remote_account_id
        return self._request("PUT", endpoint, json_body=body)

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
        val_key = "valor_pag" if entry_type == "payable" else "valor_rec"
        liq_key = "liquidado_pag" if entry_type == "payable" else "liquidado_rec"
        body: dict[str, Any] = {
            "nome_conta": description,
            "data_vencimento": date,
            "data_pagamento": date,
            val_key: round(amount, 2),
            liq_key: "Sim",
        }
        if counterparty:
            body["nome_fornecedor" if entry_type == "payable" else "nome_cliente"] = counterparty
        if remote_account_id:
            body["id_banco"] = remote_account_id
        if remote_category_id:
            body["id_categoria"] = remote_category_id
        return self._request("POST", endpoint, json_body=body)
