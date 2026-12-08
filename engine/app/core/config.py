"""Configuração centralizada — Zwei BPO Copilot (Desktop Local ⇄ Vercel + Supabase SaaS)."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Literal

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


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(APP_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Zwei BPO Copilot"
    app_version: str = "2.0.0"
    app_mode: Literal["desktop", "saas"] = "desktop"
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
    def resolved_database_url(self) -> str:
        raw = self.database_url.strip()
        if raw:
            if raw.startswith("postgres://"):
                return raw.replace("postgres://", "postgresql+psycopg://", 1)
            if raw.startswith("postgresql://") and "+psycopg" not in raw:
                return raw.replace("postgresql://", "postgresql+psycopg://", 1)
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
