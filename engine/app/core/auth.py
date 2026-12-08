"""AuthAdapter — Login Restrito via Supabase Auth (HS256 + ES256/RS256 JWKS + /auth/v1/user) + Allowlist."""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import time

import httpx
import jwt
from jwt import PyJWKClient
from fastapi import Depends, Header, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.models.entities import Workspace, WorkspaceMember

_TOKEN_CACHE: dict[str, tuple[float, dict[str, str]]] = {}
_CACHE_TTL_SECONDS = 60.0
_JWKS_CLIENTS: dict[str, PyJWKClient] = {}


@dataclass(frozen=True)
class RequestContext:
    workspace_id: str
    user_id: str
    email: str
    role: str  # owner | analyst | viewer
    mode: str


def _get_jwks_client(supabase_url: str, anon_key: str) -> PyJWKClient:
    base = supabase_url.rstrip("/")
    jwks_url = f"{base}/auth/v1/.well-known/jwks.json"
    client = _JWKS_CLIENTS.get(jwks_url)
    if client is None:
        headers = {"apikey": anon_key} if anon_key else None
        client = PyJWKClient(jwks_url, cache_keys=True, lifespan=300, headers=headers)
        _JWKS_CLIENTS[jwks_url] = client
    return client


def _verify_via_supabase_user_endpoint(token: str) -> dict[str, str]:
    """Valida o access_token diretamente no endpoint oficial /auth/v1/user do Supabase (compatível com ES256/RS256/HS256)."""
    url = f"{settings.supabase_url.rstrip('/')}/auth/v1/user"
    headers = {
        "apikey": settings.supabase_anon_key.strip(),
        "Authorization": f"Bearer {token}",
    }
    try:
        with httpx.Client(timeout=10.0) as client:
            resp = client.get(url, headers=headers)
        if resp.status_code != 200:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Credenciais recusadas ou sessão expirada no Supabase Auth.",
            )
        data = resp.json()
        uid = str(data.get("id") or "").strip()
        email = str(data.get("email") or "").strip().lower()
        if not uid or not email:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Usuário sem e-mail válido.")
        return {"uid": uid, "email": email}
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Falha ao validar sessão no Supabase: {exc}",
        ) from exc


def _verify_supabase_jwt(token: str) -> dict[str, str]:
    """Valida JWT emitido pelo Supabase Auth:
    1) Se o cabeçalho do token for HS256 e SUPABASE_JWT_SECRET estiver presente, valida via HS256;
    2) Se o token usar chaves assimétricas modernas do Supabase (ES256 / RS256), valida via JWKS público
       com fallback transparente para /auth/v1/user.
    """
    cache_key = hashlib.sha256(token.encode("utf-8")).hexdigest()
    cached = _TOKEN_CACHE.get(cache_key)
    now = time.time()
    if cached and cached[0] > now:
        return cached[1]

    try:
        unverified_header = jwt.get_unverified_header(token)
        alg = str(unverified_header.get("alg") or "").upper()
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Token de sessão inválido: {exc}",
        ) from exc

    has_supabase_api = bool(settings.supabase_url.strip() and settings.supabase_anon_key.strip())

    # 1) Tokens simétricos HS256 (projetos Supabase legados e suíte de testes locais)
    if alg == "HS256" and settings.supabase_jwt_secret.strip():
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
        except jwt.ExpiredSignatureError as exc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Sessão expirada. Faça login novamente.",
            ) from exc
        except jwt.PyJWTError as exc:
            if not has_supabase_api:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail=f"Sessão inválida ou expirada: {exc}",
                ) from exc
            # Se SUPABASE_JWT_SECRET estiver divergente em produção mas API estiver configurada, confirma no Supabase Auth

    # 2) Tokens assimétricos modernos do Supabase (ES256 / RS256 via JWKS)
    if alg in ("ES256", "RS256") and settings.supabase_url.strip():
        try:
            jwks_client = _get_jwks_client(settings.supabase_url.strip(), settings.supabase_anon_key.strip())
            signing_key = jwks_client.get_signing_key_from_jwt(token)
            payload = jwt.decode(
                token,
                signing_key.key,
                algorithms=["ES256", "RS256"],
                options={"verify_aud": False},
            )
            uid = str(payload.get("sub") or "").strip()
            email = str(payload.get("email") or "").strip().lower()
            if uid and email:
                info = {"uid": uid, "email": email}
                _TOKEN_CACHE[cache_key] = (now + _CACHE_TTL_SECONDS, info)
                return info
        except jwt.ExpiredSignatureError as exc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Sessão expirada. Faça login novamente.",
            ) from exc
        except Exception:
            # Fallback seguro para /auth/v1/user caso o endpoint JWKS não responda
            pass

    # 3) Validação autoritativa via endpoint /auth/v1/user do Supabase
    if has_supabase_api:
        info = _verify_via_supabase_user_endpoint(token)
        _TOKEN_CACHE[cache_key] = (now + _CACHE_TTL_SECONDS, info)
        return info

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED if alg != "HS256" else status.HTTP_500_INTERNAL_SERVER_ERROR,
        detail="Configuração Supabase Auth ausente ou algoritmo JWT não suportado sem SUPABASE_URL/ANON_KEY.",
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
    raw_bootstrap = settings.bootstrap_admin_email.strip().lower()
    allowed_bootstraps = {e.strip() for e in raw_bootstrap.split(",") if e.strip()}
    if total_members == 0 and (not allowed_bootstraps or email in allowed_bootstraps):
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

    if total_members == 0 and allowed_bootstraps:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                f"O e-mail '{email}' autenticou no Supabase, mas difere do BOOTSTRAP_ADMIN_EMAIL "
                "configurado na Vercel para o 1º acesso de Owner."
            ),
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
