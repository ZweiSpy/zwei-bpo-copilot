"""Entrypoint ASGI para Vercel Python Serverless Functions (/api/* -> FastAPI)."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ENGINE_DIR = ROOT / "engine"
if str(ENGINE_DIR) not in sys.path:
    sys.path.insert(0, str(ENGINE_DIR))

from app.main import app  # noqa: E402, F401
