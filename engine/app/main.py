"""Ponto de entrada FastAPI — Zwei BPO Copilot (Vercel Serverless + Desktop Local)."""

from __future__ import annotations

import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.exc import OperationalError, ProgrammingError

from app.api.v1.router import router as api_v1_router
from app.core.config import settings
from app.core.database import init_db


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Em Vercel Serverless o schema PostgreSQL vem da migration do Supabase; não bloqueia cold start
    if not os.getenv("VERCEL") and settings.resolved_database_url.startswith("sqlite"):
        init_db()
    yield


def create_app() -> FastAPI:
    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(OperationalError)
    async def handle_db_operational_error(_request: Request, exc: OperationalError):
        low = str(exc).lower()
        if settings.uses_direct_supabase_ipv6_port or "network is unreachable" in low:
            detail = (
                "Falha de conexão com o banco Supabase (porta 5432 Direct é apenas IPv6). "
                "Na Vercel, configure DATABASE_URL com a string do Supabase Transaction Pooler (porta 6543, IPv4)."
            )
        elif "password authentication failed" in low:
            detail = "Autenticação recusada pelo PostgreSQL do Supabase. Verifique a senha na DATABASE_URL da Vercel."
        else:
            detail = "Banco de dados temporariamente indisponível. Verifique a DATABASE_URL configurada na Vercel."
        return JSONResponse(status_code=503, content={"detail": detail})

    @app.exception_handler(ProgrammingError)
    async def handle_db_programming_error(_request: Request, exc: ProgrammingError):
        low = str(exc).lower()
        if "does not exist" in low or "undefinedtable" in low:
            detail = (
                "Conectado ao Supabase, mas as tabelas ainda não foram criadas. "
                "Execute supabase/migrations/001_bpo_copilot_cloud.sql no SQL Editor do Supabase."
            )
        else:
            detail = f"Erro de consulta SQL no banco de dados ({type(exc).__name__})."
        return JSONResponse(status_code=503, content={"detail": detail})

    @app.middleware("http")
    async def normalize_vercel_prefix(request: Request, call_next):
        if request.scope.get("path", "").startswith("/v1/"):
            request.scope["path"] = "/api" + request.scope["path"]
        return await call_next(request)

    app.include_router(api_v1_router)

    # Em modo Desktop local (quando web/dist está presente junto ao engine), serve a SPA
    if not os.getenv("VERCEL"):
        web_dist = settings.web_dist_dir
        if web_dist.exists():
            assets_dir = web_dist / "assets"
            if assets_dir.exists():
                app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

            @app.get("/{full_path:path}", include_in_schema=False)
            def serve_spa(full_path: str):
                target = web_dist / full_path
                if full_path and target.is_file():
                    return FileResponse(str(target))
                return FileResponse(str(web_dist / "index.html"))

    return app


app = create_app()
