@echo off
cd /d "%~dp0"
echo Iniciando Zwei BPO Copilot (Modo Desktop Local)...
if exist ".venv\Scripts\pythonw.exe" (
    start "" ".venv\Scripts\pythonw.exe" "desktop\launcher.py"
) else (
    ".venv\Scripts\python.exe" "desktop\launcher.py"
)
