"""DatabaseAdapter — SQLAlchemy 2.0 Lazy Singleton (SQLite Local ⇄ Supabase PostgreSQL Serverless NullPool)."""

from __future__ import annotations

from collections.abc import Generator

from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.pool import NullPool

from app.core.config import settings


class Base(DeclarativeBase):
    """Base ORM compatível com SQLite e PostgreSQL."""


_ENGINE_CACHE: dict[str, Engine] = {}
_SESSION_FACTORY_CACHE: dict[str, sessionmaker[Session]] = {}


def build_engine(database_url: str | None = None) -> Engine:
    url = database_url or settings.resolved_database_url
    is_sqlite = url.startswith("sqlite")
    if is_sqlite:
        eng = create_engine(
            url,
            connect_args={"check_same_thread": False},
            pool_pre_ping=True,
            future=True,
        )

        @event.listens_for(eng, "connect")
        def _set_sqlite_pragma(dbapi_connection, _connection_record):
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.close()

        return eng

    # Em Vercel Serverless + Supabase Transaction Pooler (porta 6543), NullPool + prepare_threshold=None
    connect_args = {"prepare_threshold": None, "connect_timeout": 8} if "+psycopg" in url else {}
    return create_engine(
        url,
        poolclass=NullPool,
        connect_args=connect_args,
        future=True,
    )


def get_engine() -> Engine:
    """Inicializa a Engine apenas sob demanda (evita crash no cold start serverless)."""
    url = settings.resolved_database_url
    eng = _ENGINE_CACHE.get(url)
    if eng is None:
        eng = build_engine(url)
        _ENGINE_CACHE[url] = eng
    return eng


def get_session_factory() -> sessionmaker[Session]:
    url = settings.resolved_database_url
    factory = _SESSION_FACTORY_CACHE.get(url)
    if factory is None:
        factory = sessionmaker(
            bind=get_engine(),
            autoflush=False,
            autocommit=False,
            expire_on_commit=False,
        )
        _SESSION_FACTORY_CACHE[url] = factory
    return factory


def init_db(target_engine: Engine | None = None) -> None:
    from app.models import entities  # noqa: F401

    Base.metadata.create_all(bind=target_engine or get_engine())


def check_database_connectivity() -> dict[str, object]:
    """Diagnóstico rápido e seguro do banco (sem expor URL ou credenciais)."""
    url = settings.resolved_database_url
    backend = "sqlite" if url.startswith("sqlite") else "postgresql"
    has_custom_url = bool(settings.database_url.strip())
    warning = ""

    if settings.app_mode == "saas" and not has_custom_url:
        warning = "DATABASE_URL não configurada na Vercel (usando banco temporário)."
    elif settings.uses_direct_supabase_ipv6_port:
        warning = (
            "A DATABASE_URL parece usar a conexão direta do Supabase (:5432 / IPv6), incompatível com a Vercel. "
            "Troque pela URL do Transaction Pooler (porta 6543 / IPv4) no painel do Supabase."
        )

    try:
        eng = get_engine()
        with eng.connect() as conn:
            conn.execute(text("SELECT 1"))
            if backend == "postgresql":
                table_ok = bool(
                    conn.execute(
                        text("SELECT to_regclass('public.workspace_members') IS NOT NULL")
                    ).scalar()
                )
                if not table_ok and not warning:
                    warning = (
                        "Conectado ao PostgreSQL, mas as tabelas ainda não existem. "
                        "Execute supabase/migrations/001_bpo_copilot_cloud.sql no SQL Editor do Supabase."
                    )
                return {"reachable": True, "backend": backend, "schema_ready": table_ok, "warning": warning}
        return {"reachable": True, "backend": backend, "schema_ready": True, "warning": warning}
    except Exception as exc:
        err_text = str(exc)
        friendly = warning
        if not friendly:
            low = err_text.lower()
            if "network is unreachable" in low or "cannot assign requested address" in low or settings.uses_direct_supabase_ipv6_port:
                friendly = (
                    "Falha de rede IPv6 ao conectar no Supabase (:5432). "
                    "Na Vercel, use a Connection String do Supabase Transaction Pooler (porta 6543, IPv4)."
                )
            elif "password authentication failed" in low:
                friendly = "Senha recusada pelo PostgreSQL do Supabase. Revise a senha em DATABASE_URL na Vercel."
            else:
                friendly = f"Falha ao conectar no banco de dados ({type(exc).__name__})."
        return {"reachable": False, "backend": backend, "schema_ready": False, "warning": friendly}


def get_db() -> Generator[Session, None, None]:
    session_factory = get_session_factory()
    db = session_factory()
    try:
        yield db
    finally:
        db.close()
