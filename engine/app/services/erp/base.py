"""Contrato Plug-and-Play para Conectores ERP Bidirecionais (Olist, VHSYS, futuros ERPs)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass
class NormalizedErpEntry:
    external_id: str
    entry_type: str  # payable | receivable
    due_date: str  # YYYY-MM-DD
    payment_date: str | None
    amount: float
    counterparty: str
    cpf_cnpj: str = ""
    description: str = ""
    status: str = "open"  # open | paid | canceled
    document_number: str = ""
    raw_data: dict[str, Any] = field(default_factory=dict)


class BaseERPConnector(Protocol):
    provider_name: str

    @property
    def is_configured(self) -> bool: ...

    def pull_entries(self, data_inicial: str, data_final: str) -> tuple[list[NormalizedErpEntry], list[NormalizedErpEntry]]:
        """Retorna (payables, receivables) do período."""

    def fetch_remote_catalog(self) -> dict[str, list[dict[str, str]]]:
        """Retorna contas financeiras e categorias do ERP para o De/Para."""

    def settle_entry(
        self,
        entry_type: str,
        remote_entry_id: str,
        payment_date: str,
        paid_amount: float,
        fee_or_diff: float = 0.0,
        remote_account_id: str = "",
    ) -> dict[str, Any]:
        """Dá baixa (liquida) um título existente no ERP."""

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
        """Cria um novo título já liquidado/registrado no ERP."""
