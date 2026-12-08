"""Script de empacotamento Desktop Windows (.exe) via PyInstaller com o ícone oficial >Z<."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WEB_DIST = ROOT / "web" / "dist"
ENGINE_DIR = ROOT / "engine"
ASSETS_DIR = ENGINE_DIR / "app" / "assets"
ICON_PATH = ROOT / "desktop" / "z-icon.ico"
LAUNCHER = ROOT / "desktop" / "launcher.py"


def main() -> None:
    if not (WEB_DIST / "index.html").exists():
        raise SystemExit("Erro: rode 'npm run build' dentro de web/ antes de empacotar o .exe.")

    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--noconsole",
        "--name",
        "ZweiBPOCopilot",
        "--paths",
        str(ENGINE_DIR),
        "--add-data",
        f"{WEB_DIST};web/dist",
        "--add-data",
        f"{ASSETS_DIR};app/assets",
        "--hidden-import",
        "uvicorn.logging",
        "--hidden-import",
        "uvicorn.loops.auto",
        "--hidden-import",
        "uvicorn.protocols.http.auto",
        "--hidden-import",
        "uvicorn.lifespan.on",
        "--hidden-import",
        "app.main",
    ]
    if ICON_PATH.exists():
        cmd.extend(["--icon", str(ICON_PATH)])
    cmd.append(str(LAUNCHER))

    print("Executando PyInstaller:", " ".join(cmd))
    subprocess.run(cmd, cwd=str(ROOT), check=True)
    print("\nBuild concluido em:", ROOT / "dist" / "ZweiBPOCopilot" / "ZweiBPOCopilot.exe")


if __name__ == "__main__":
    main()
