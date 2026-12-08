"""Configuração centralizada — Zwei BPO Copilot (Desktop Local ⇄ Vercel + Supabase SaaS)."""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path
from typing import Any, Literal
from urllib.parse import parse_qsl, quote, unquote, urlencode

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def resolve_app_root() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[3]


def resolve_bundle_root() -> Path:
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
    return Path(__file__).resolve().parents[3]


APP_ROOT = resolve_app_root()
BUNDLE_ROOT = resolve_bundle_root()

_UNSUPPORTED_PSYCOPG_QUERY_KEYS = {"pgbouncer", "schema", "connection_limit", "pool_timeout"}


def extract_supabase_project_ref(supabase_url: str) -> str:
    """Extrai o project_ref oficial (ex.: eyzgyoohvgcltsfmwbr) a partir de SUPABASE_URL."""
    m = re.search(r"https?://([a-z0-9]{12,32})\.supabase\.co", (supabase_url or "").strip().lower())
    return m.group(1) if m else ""


def sanitize_postgres_url(raw_url: str, supabase_project_ref: str = "") -> str:
    """Normaliza URLs Postgres/Supabase para SQLAlchemy + psycopg3:
    - converte postgres:// -> postgresql+psycopg://
    - corrige automaticamente o sufixo postgres.<project_ref> no Supavisor Pooler quando SUPABASE_URL está presente
    - faz URL-encode seguro de senhas com @, #, ?, /, % etc. sem dupla codificação
    - remove ?pgbouncer=true (parâmetro Prisma que derruba o psycopg3/libpq)
    - garante sslmode=require em hosts Supabase quando omitido
    """
    cleaned = raw_url.strip().strip('"').strip("'").strip()
    if not cleaned:
        return ""

    scheme, sep, rest = cleaned.partition("://")
    if not sep:
        return cleaned

    scheme_lower = scheme.lower()
    if scheme_lower not in ("postgres", "postgresql", "postgresql+psycopg", "postgresql+psycopg2"):
        return cleaned

    target_scheme = "postgresql+psycopg"
    userinfo, at_sep, host_path_query = rest.rpartition("@")
    if not at_sep:
        return f"{target_scheme}://{rest}"

    host_path, q_sep, query_str = host_path_query.partition("?")
    host_path = host_path.split("#", 1)[0].strip()

    user, colon_sep, raw_pwd = userinfo.partition(":")
    clean_user = unquote(user).strip()
    if "pooler.supabase.com" in host_path.lower() and supabase_project_ref:
        if clean_user == "postgres" or (
            clean_user.startswith("postgres.") and clean_user != f"postgres.{supabase_project_ref}"
        ):
            clean_user = f"postgres.{supabase_project_ref}"

    enc_user = quote(clean_user, safe=".-_")
    enc_pwd = quote(unquote(raw_pwd), safe="") if colon_sep else ""
    auth_part = f"{enc_user}:{enc_pwd}" if colon_sep else enc_user

    filtered_params: list[tuple[str, str]] = []
    seen_keys: set[str] = set()
    if q_sep and query_str:
        query_clean = query_str.split("#", 1)[0]
        for k, v in parse_qsl(query_clean, keep_blank_values=False):
            k_low = k.strip().lower()
            if k_low in _UNSUPPORTED_PSYCOPG_QUERY_KEYS:
                continue
            filtered_params.append((k.strip(), v.strip()))
            seen_keys.add(k_low)

    is_supabase_host = "supabase.co" in host_path.lower() or "pooler.supabase.com" in host_path.lower()
    if is_supabase_host and "sslmode" not in seen_keys:
        filtered_params.append(("sslmode", "require"))

    final_query = urlencode(filtered_params)
    return f"{target_scheme}://{auth_part}@{host_path}" + (f"?{final_query}" if final_query else "")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(APP_ROOT / ".env") if (APP_ROOT / ".env").exists() else None,
        env_file_encoding="utf-8",
        str_strip_whitespace=True,
        extra="ignore",
    )

    app_name: str = "Zwei BPO Copilot"
    app_version: str = "2.1.0"
    app_mode: Literal["desktop", "saas"] = "saas" if os.getenv("VERCEL") else "desktop"
    public_app_url: str = "http://127.0.0.1:8000"
    encryption_master_key: str = "zwei-dev-local-fallback-key-change-in-production"
    bootstrap_admin_email: str = ""

    # Database & Storage
    database_url: str = ""
    storage_dir: str = ""

    # Tenant local padrão (modo desktop)
    local_workspace_id: str = "ws-zwei-local"
    local_workspace_name: str = "Zwei BPO Financeiro"

    # Parâmetros de conciliação
    reconciliation_tolerance_amount: float = 0.05
    reconciliation_tolerance_days: int = 2

    # Olist ERP API v3 (OAuth 2.0 + Bidirecional)
    olist_base_url: str = "https://api.tiny.com.br/public-api/v3"
    olist_auth_url: str = "https://accounts.tiny.com.br/realms/tiny/protocol/openid-connect/auth"
    olist_token_url: str = "https://accounts.tiny.com.br/realms/tiny/protocol/openid-connect/token"
    olist_dry_run: bool = True
    olist_client_id: str = ""
    olist_client_secret: str = ""
    olist_redirect_uri: str = ""
    olist_access_token: str = ""
    olist_refresh_token: str = ""

    # VHSYS API v2
    vhsys_base_url: str = "https://api.vhsys.com/v2"

    # OCR Cloud Opcional (Gemini Flash Vision)
    gemini_api_key: str = ""

    # Supabase (Modo SaaS / Vercel)
    supabase_url: str = ""
    supabase_anon_key: str = ""
    supabase_service_role_key: str = ""
    supabase_jwt_secret: str = ""
    supabase_storage_bucket: str = "bpo-documents"

    @field_validator("app_mode", mode="before")
    @classmethod
    def _normalize_app_mode(cls, val: Any) -> str:
        on_vercel = bool(os.getenv("VERCEL"))
        if val is None:
            return "saas" if on_vercel else "desktop"
        norm = str(val).strip().strip('"').strip("'").strip().lower()
        if not norm:
            return "saas" if on_vercel else "desktop"
        if norm in ("saas", "cloud", "online", "prod", "production", "vercel"):
            return "saas"
        if norm in ("desktop", "local"):
            return "saas" if on_vercel else "desktop"
        return "saas" if on_vercel else "desktop"

    @field_validator("reconciliation_tolerance_amount", mode="before")
    @classmethod
    def _normalize_float(cls, val: Any) -> float:
        if val is None or str(val).strip() == "":
            return 0.05
        return float(str(val).strip().replace(",", "."))

    @field_validator("reconciliation_tolerance_days", mode="before")
    @classmethod
    def _normalize_int(cls, val: Any) -> int:
        if val is None or str(val).strip() == "":
            return 2
        return int(str(val).strip())

    @field_validator("olist_dry_run", mode="before")
    @classmethod
    def _normalize_bool(cls, val: Any) -> bool:
        if isinstance(val, bool):
            return val
        if val is None or str(val).strip() == "":
            return True
        return str(val).strip().lower() in ("1", "true", "yes", "sim", "on")

    @property
    def is_serverless(self) -> bool:
        return bool(os.getenv("VERCEL") or self.app_mode == "saas")

    @property
    def resolved_public_url(self) -> str:
        if self.public_app_url and self.public_app_url != "http://127.0.0.1:8000":
            return self.public_app_url.rstrip("/")
        vercel_url = os.getenv("VERCEL_PROJECT_PRODUCTION_URL") or os.getenv("VERCEL_URL")
        if vercel_url:
            return f"https://{vercel_url}".rstrip("/")
        return self.public_app_url.rstrip("/")

    @property
    def resolved_olist_redirect_uri(self) -> str:
        if self.olist_redirect_uri.strip():
            return self.olist_redirect_uri.strip()
        return f"{self.resolved_public_url}/api/v1/erp/olist/callback"

    @property
    def resolved_data_dir(self) -> Path:
        base = Path("/tmp/zwei_bpo_data") if os.getenv("VERCEL") else (APP_ROOT / "data")
        base.mkdir(parents=True, exist_ok=True)
        return base

    @property
    def uses_direct_supabase_ipv6_port(self) -> bool:
        raw = self.database_url.strip().lower()
        return "supabase.co" in raw and "pooler.supabase.com" not in raw and ":6543" not in raw

    @property
    def resolved_database_url(self) -> str:
        raw = self.database_url.strip()
        if raw:
            if raw.lower().startswith(("postgres://", "postgresql://", "postgresql+")):
                proj_ref = extract_supabase_project_ref(self.supabase_url)
                return sanitize_postgres_url(raw, supabase_project_ref=proj_ref)
            if raw.startswith("sqlite:///./"):
                rel = raw.replace("sqlite:///./", "")
                abs_path = (APP_ROOT / rel).resolve()
                abs_path.parent.mkdir(parents=True, exist_ok=True)
                return f"sqlite:///{abs_path.as_posix()}"
            return raw
        db_file = (self.resolved_data_dir / "bpo_copilot.db").resolve()
        return f"sqlite:///{db_file.as_posix()}"

    @property
    def resolved_storage_dir(self) -> Path:
        if self.storage_dir.strip() and not os.getenv("VERCEL"):
            raw = Path(self.storage_dir.strip())
            path = raw if raw.is_absolute() else (APP_ROOT / raw).resolve()
        else:
            path = (self.resolved_data_dir / "storage").resolve()
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def logo_asset_path(self) -> Path:
        return Path(__file__).resolve().parent.parent / "assets" / "z-logo.png"

    @property
    def web_dist_dir(self) -> Path:
        candidate = BUNDLE_ROOT / "web" / "dist"
        if candidate.exists():
            return candidate
        return APP_ROOT / "web" / "dist"


settings = Settings()
