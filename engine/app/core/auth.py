"""AuthAdapter — Login Restrito via Supabase Auth + Allowlist de Escritório (workspace_members)."""

from __future__ import annotations

import hashlib
import time
from dataclasses import dataclass

import httpx
import jwt
from fastapi import Depends, Header, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.models.entities import Workspace, WorkspaceMember

_TOKEN_CACHE: dict[str, tuple[float, dict[str, str]]] = {}
_CACHE_TTL_SECONDS = 60.0


@dataclass(frozen=True)
class RequestContext:
    workspace_id: str
    user_id: str
    email: str
    role: str  # owner | analyst | viewer
    mode: str


def _verify_supabase_jwt(token: str) -> dict[str, str]:
    """Valida JWT via SUPABASE_JWT_SECRET (offline <1ms) ou via API /auth/v1/user do Supabase."""
    cache_key = hashlib.sha256(token.encode("utf-8")).hexdigest()
    cached = _TOKEN_CACHE.get(cache_key)
    now = time.time()
    if cached and cached[0] > now:
        return cached[1]

    if settings.supabase_jwt_secret.strip():
        try:
            payload = jwt.decode(
                token,
                settings.supabase_jwt_secret.strip(),
                algorithms=["HS256"],
                options={"verify_aud": False},
            )
            uid = str(payload.get("sub") or "").strip()
            email = str(payload.get("email") or "").strip().lower()
            if not uid or not email:
                raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="JWT inválido (sem sub/email).")
            info = {"uid": uid, "email": email}
            _TOKEN_CACHE[cache_key] = (now + _CACHE_TTL_SECONDS, info)
            return info
        except jwt.PyJWTError as exc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=f"Sessão inválida ou expirada: {exc}",
            ) from exc

    if settings.supabase_url.strip() and settings.supabase_anon_key.strip():
        url = f"{settings.supabase_url.rstrip('/')}/auth/v1/user"
        headers = {
            "apikey": settings.supabase_anon_key.strip(),
            "Authorization": f"Bearer {token}",
        }
        try:
            with httpx.Client(timeout=10.0) as client:
                resp = client.get(url, headers=headers)
            if resp.status_code != 200:
                raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Credenciais recusadas pelo Supabase Auth.")
            data = resp.json()
            uid = str(data.get("id") or "").strip()
            email = str(data.get("email") or "").strip().lower()
            if not uid or not email:
                raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Usuário sem e-mail válido.")
            info = {"uid": uid, "email": email}
            _TOKEN_CACHE[cache_key] = (now + _CACHE_TTL_SECONDS, info)
            return info
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=f"Falha ao validar sessão no Supabase: {exc}") from exc

    raise HTTPException(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        detail="Configuração Supabase Auth ausente no servidor (SUPABASE_URL/ANON_KEY ou SUPABASE_JWT_SECRET).",
    )


def get_current_context(
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> RequestContext:
    """Resolve contexto autenticado e garante que apenas membros autorizados acessem o sistema."""
    if settings.app_mode == "desktop":
        return RequestContext(
            workspace_id=settings.local_workspace_id,
            user_id="local-analyst",
            email="techlead@zweicoorp.com.br",
            role="owner",
            mode="desktop",
        )

    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Login obrigatório. Informe suas credenciais do escritório Zwei BPO.",
        )

    token = authorization.split(" ", 1)[1].strip()
    claims = _verify_supabase_jwt(token)
    uid, email = claims["uid"], claims["email"]

    # Verifica na allowlist workspace_members
    member = db.scalar(
        select(WorkspaceMember).where(
            (WorkspaceMember.user_id == uid) | (func.lower(WorkspaceMember.email) == email)
        )
    )

    if member:
        if not member.is_active:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Acesso desativado pelo administrador do escritório.",
            )
        if not member.user_id:
            member.user_id = uid
            db.commit()
        return RequestContext(
            workspace_id=member.workspace_id,
            user_id=uid,
            email=email,
            role=member.role,
            mode="saas",
        )

    # Auto-bootstrap seguro do 1º Owner quando o banco acabou de ser criado
    total_members = db.scalar(select(func.count(WorkspaceMember.id))) or 0
    bootstrap_email = settings.bootstrap_admin_email.strip().lower()
    if total_members == 0 and (not bootstrap_email or bootstrap_email == email):
        ws_id = "ws-zwei-saas"
        ws = db.scalar(select(Workspace).where(Workspace.id == ws_id))
        if not ws:
            ws = Workspace(id=ws_id, name=settings.local_workspace_name, plan_tier="saas_office")
            db.add(ws)
            db.flush()
        owner = WorkspaceMember(
            workspace_id=ws.id,
            user_id=uid,
            email=email,
            full_name="Administrador Principal",
            role="owner",
            is_active=True,
        )
        db.add(owner)
        db.commit()
        return RequestContext(
            workspace_id=ws.id,
            user_id=uid,
            email=email,
            role="owner",
            mode="saas",
        )

    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Acesso restrito: este e-mail não está autorizado na equipe do escritório Zwei BPO.",
    )


def require_write_role(ctx: RequestContext) -> None:
    if ctx.role == "viewer":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Perfil somente leitura não possui permissão para alterar registros.",
        )


def require_owner_role(ctx: RequestContext) -> None:
    if ctx.role != "owner":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Ação restrita ao administrador (Owner) do escritório.",
        )
