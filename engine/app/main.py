"""Ponto de entrada FastAPI — Zwei BPO Copilot (Vercel Serverless + Desktop Local)."""

from __future__ import annotations

import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api.v1.router import router as api_v1_router
from app.core.config import settings
from app.core.database import init_db


@asynccontextmanager
async def lifespan(_app: FastAPI):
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

    @app.middleware("http")
    async def normalize_vercel_prefix(request: Request, call_next):
        if request.scope.get("path", "").startswith("/v1/"):
            request.scope["path"] = "/api" + request.scope["path"]
        return await call_next(request)

    app.include_router(api_v1_router)

    # Em modo Desktop local (quando web/dist está presente junto ao engine), serve a SPA
    web_dist = settings.web_dist_dir
    if not os.getenv("VERCEL") and web_dist.exists():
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
