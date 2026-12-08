"""Entrypoint ASGI para Vercel Python Serverless Functions (/api/* -> FastAPI)."""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ENGINE_DIR = ROOT / "engine"
if str(ENGINE_DIR) not in sys.path:
    sys.path.insert(0, str(ENGINE_DIR))

try:
    from app.main import app  # noqa: E402, F401
except Exception as boot_exc:  # pragma: no cover - fallback defensivo para diagnóstico serverless
    from fastapi import FastAPI
    from fastapi.responses import JSONResponse

    _boot_err_type = type(boot_exc).__name__
    _raw_line = str(boot_exc).split("\n", 1)[0][:240]
    _boot_err_msg = re.sub(r"://[^@\s]+@", "://***@", _raw_line)

    app = FastAPI(title="Zwei BPO Copilot (Boot Diagnostic)")

    @app.api_route("/{full_path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"])
    async def _boot_diagnostic_fallback(full_path: str):
        return JSONResponse(
            status_code=503,
            content={
                "status": "boot_error",
                "mode": "saas" if os.getenv("VERCEL") else "desktop",
                "auth_required": True,
                "error_type": _boot_err_type,
                "detail": f"Falha na inicialização serverless ({_boot_err_type}): {_boot_err_msg}",
            },
        )
