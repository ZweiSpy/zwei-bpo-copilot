"""Zwei BPO Copilot — Launcher Desktop Nativo (Windows WebView2 / PyWebView).

Inicia o motor FastAPI (API v1 + SPA web/dist) em porta livre de loopback (127.0.0.1:0)
e abre a janela nativa sem console, pronta para validação local na Elite Rodas.
"""

from __future__ import annotations

import io
import os
import socket
import sys
import threading
import time
import webbrowser
from pathlib import Path

# Proteção para execução --noconsole (PyInstaller)
if sys.stdout is None:
    sys.stdout = io.StringIO()
if sys.stderr is None:
    sys.stderr = io.StringIO()

# Garante que engine/ esteja no sys.path
if getattr(sys, "frozen", False):
    ROOT_DIR = Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
else:
    ROOT_DIR = Path(__file__).resolve().parent.parent

ENGINE_DIR = ROOT_DIR / "engine"
if ENGINE_DIR.exists() and str(ENGINE_DIR) not in sys.path:
    sys.path.insert(0, str(ENGINE_DIR))

import uvicorn  # noqa: E402
from app.main import create_app  # noqa: E402


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _wait_server(port: int, timeout: float = 12.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            if s.connect_ex(("127.0.0.1", port)) == 0:
                return True
        time.sleep(0.15)
    return False


def main() -> None:
    port = int(os.getenv("BPO_COPILOT_PORT", "0")) or _find_free_port()
    app = create_app()
    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
    server = uvicorn.Server(config)

    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    _wait_server(port)

    url = f"http://127.0.0.1:{port}"

    if "--browser" in sys.argv:
        webbrowser.open(url)
        try:
            while thread.is_alive():
                time.sleep(0.5)
        except KeyboardInterrupt:
            server.should_exit = True
        return

    try:
        import webview  # type: ignore

        webview.create_window(
            title="Zwei BPO Copilot — Zwei Coorporações LTDA",
            url=url,
            width=1360,
            height=860,
            min_size=(1024, 680),
            background_color="#020617",
        )
        webview.start()
    except Exception:
        # Fallback elegante para navegador padrão caso WebView2 falhe
        webbrowser.open(url)
        try:
            while thread.is_alive():
                time.sleep(0.5)
        except KeyboardInterrupt:
            pass
    finally:
        server.should_exit = True


if __name__ == "__main__":
    main()
