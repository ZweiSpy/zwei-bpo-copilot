"""StorageAdapter — Pasta Local (Desktop) ⇄ Supabase Storage Privado (SaaS / Vercel)."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Protocol

import httpx

from app.core.config import settings


def compute_sha256(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def sanitize_filename(filename: str) -> str:
    base = Path(filename).name
    clean = re.sub(r"[^A-Za-z0-9._-]+", "_", base).strip("._")
    return clean or "arquivo"


class StorageAdapter(Protocol):
    def save(self, workspace_id: str, client_id: str, filename: str, content: bytes) -> tuple[str, str]: ...
    def read_bytes(self, storage_key: str) -> bytes: ...
    def resolve_local_path(self, storage_key: str) -> Path | None: ...
    def create_signed_upload_url(self, workspace_id: str, client_id: str, filename: str) -> dict[str, str] | None: ...
    def delete(self, storage_key: str) -> None: ...


class LocalStorageAdapter:
    def __init__(self, base_dir: Path | None = None) -> None:
        self._explicit_base_dir = base_dir

    @property
    def base_dir(self) -> Path:
        path = (self._explicit_base_dir or settings.resolved_storage_dir).resolve()
        path.mkdir(parents=True, exist_ok=True)
        return path

    def save(self, workspace_id: str, client_id: str, filename: str, content: bytes) -> tuple[str, str]:
        sha = compute_sha256(content)
        safe_name = sanitize_filename(filename)
        rel_key = f"{workspace_id}/{client_id}/{sha[:2]}/{sha}_{safe_name}"
        root = self.base_dir
        target = (root / rel_key).resolve()
        if not str(target).startswith(str(root)):
            raise ValueError("Caminho de armazenamento inválido.")
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.exists():
            target.write_bytes(content)
        return rel_key, sha

    def resolve_local_path(self, storage_key: str) -> Path | None:
        root = self.base_dir
        target = (root / storage_key).resolve()
        if not str(target).startswith(str(root)):
            raise ValueError("Tentativa de path traversal bloqueada.")
        return target if target.exists() else None

    def read_bytes(self, storage_key: str) -> bytes:
        path = self.resolve_local_path(storage_key)
        if not path:
            raise FileNotFoundError(f"Arquivo não encontrado no storage local: {storage_key}")
        return path.read_bytes()

    def create_signed_upload_url(self, workspace_id: str, client_id: str, filename: str) -> dict[str, str] | None:
        return None

    def delete(self, storage_key: str) -> None:
        path = self.resolve_local_path(storage_key)
        if path and path.exists():
            path.unlink()


class SupabaseStorageAdapter:
    """Armazena documentos em bucket privado do Supabase Storage via REST API."""

    def __init__(self) -> None:
        self.base_url = settings.supabase_url.rstrip("/")
        self.service_key = settings.supabase_service_role_key.strip()
        self.bucket = settings.supabase_storage_bucket.strip() or "bpo-documents"

    def _headers(self, content_type: str | None = None) -> dict[str, str]:
        h = {
            "apikey": self.service_key,
            "Authorization": f"Bearer {self.service_key}",
        }
        if content_type:
            h["Content-Type"] = content_type
        return h

    def save(self, workspace_id: str, client_id: str, filename: str, content: bytes) -> tuple[str, str]:
        sha = compute_sha256(content)
        safe_name = sanitize_filename(filename)
        rel_key = f"{workspace_id}/{client_id}/{sha[:2]}/{sha}_{safe_name}"
        url = f"{self.base_url}/storage/v1/object/{self.bucket}/{rel_key}"
        headers = self._headers("application/octet-stream")
        headers["x-upsert"] = "true"
        with httpx.Client(timeout=30.0) as client:
            resp = client.post(url, headers=headers, content=content)
            resp.raise_for_status()
        return rel_key, sha

    def read_bytes(self, storage_key: str) -> bytes:
        url = f"{self.base_url}/storage/v1/object/{self.bucket}/{storage_key}"
        with httpx.Client(timeout=45.0) as client:
            resp = client.get(url, headers=self._headers())
            resp.raise_for_status()
            return resp.content

    def resolve_local_path(self, storage_key: str) -> Path | None:
        return None

    def create_signed_upload_url(self, workspace_id: str, client_id: str, filename: str) -> dict[str, str] | None:
        import uuid

        safe_name = sanitize_filename(filename)
        rel_key = f"{workspace_id}/{client_id}/uploads/{uuid.uuid4().hex}_{safe_name}"
        url = f"{self.base_url}/storage/v1/object/upload/sign/{self.bucket}/{rel_key}"
        with httpx.Client(timeout=15.0) as client:
            resp = client.post(url, headers=self._headers("application/json"), json={})
            resp.raise_for_status()
            data = resp.json()
        signed_rel = str(data.get("url") or "")
        full_signed = f"{self.base_url}/storage/v1{signed_rel}" if signed_rel.startswith("/") else signed_rel
        return {
            "storage_key": rel_key,
            "signed_url": full_signed,
            "token": str(data.get("token") or ""),
        }

    def delete(self, storage_key: str) -> None:
        url = f"{self.base_url}/storage/v1/object/{self.bucket}"
        with httpx.Client(timeout=15.0) as client:
            client.request("DELETE", url, headers=self._headers("application/json"), json={"prefixes": [storage_key]})


class DynamicStorageAdapter:
    """Resolve dinamicamente entre SupabaseStorageAdapter e LocalStorageAdapter sem I/O no import."""

    def _resolve(self) -> StorageAdapter:
        if settings.app_mode == "saas" and settings.supabase_url.strip() and settings.supabase_service_role_key.strip():
            return SupabaseStorageAdapter()
        return LocalStorageAdapter()

    def save(self, workspace_id: str, client_id: str, filename: str, content: bytes) -> tuple[str, str]:
        return self._resolve().save(workspace_id, client_id, filename, content)

    def read_bytes(self, storage_key: str) -> bytes:
        return self._resolve().read_bytes(storage_key)

    def resolve_local_path(self, storage_key: str) -> Path | None:
        return self._resolve().resolve_local_path(storage_key)

    def create_signed_upload_url(self, workspace_id: str, client_id: str, filename: str) -> dict[str, str] | None:
        return self._resolve().create_signed_upload_url(workspace_id, client_id, filename)

    def delete(self, storage_key: str) -> None:
        self._resolve().delete(storage_key)


def build_storage_adapter() -> StorageAdapter:
    return DynamicStorageAdapter()


storage_adapter: StorageAdapter = build_storage_adapter()
