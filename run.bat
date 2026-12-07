@echo off
chcp 65001 >nul
cd /d "%~dp0"
where python >nul 2>nul || (echo Chua cai Python. Tai tai https://www.python.org/downloads/ va tick "Add Python to PATH". & pause & exit /b 1)
where ffmpeg >nul 2>nul || (echo Chua cai ffmpeg. Mo PowerShell va chay: winget install ffmpeg & pause & exit /b 1)
if not exist .venv (
  echo Dang cai dat lan dau, vui long doi...
  python -m venv .venv
  .venv\Scripts\python -m pip install -q --upgrade pip
  .venv\Scripts\python -m pip install -q -r requirements.txt
)
.venv\Scripts\python -m minkvoice.server %*
pause
