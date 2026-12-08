"""Criptografia simétrica (AES/Fernet) para segredos e tokens OAuth2 dos ERPs em repouso."""

from __future__ import annotations

import base64
import hashlib
import json
from typing import Any

from cryptography.fernet import Fernet, InvalidToken

from app.core.config import settings


def _derive_fernet_key(secret: str) -> bytes:
    raw = (secret or "zwei-dev-local-fallback-key-change-in-production").encode("utf-8")
    # Se já for uma chave Fernet válida de 44 chars urlsafe base64, usa direto
    if len(raw) == 44:
        try:
            Fernet(raw)
            return raw
        except Exception:
            pass
    digest = hashlib.sha256(raw).digest()
    return base64.urlsafe_b64encode(digest)


def get_fernet() -> Fernet:
    return Fernet(_derive_fernet_key(settings.encryption_master_key))


def encrypt_credentials(data: dict[str, Any]) -> str:
    payload = json.dumps(data, ensure_ascii=False).encode("utf-8")
    return get_fernet().encrypt(payload).decode("utf-8")


def decrypt_credentials(token: str) -> dict[str, Any]:
    if not token:
        return {}
    try:
        raw = get_fernet().decrypt(token.encode("utf-8"))
        parsed = json.loads(raw.decode("utf-8"))
        return parsed if isinstance(parsed, dict) else {}
    except (InvalidToken, ValueError):
        return {}
