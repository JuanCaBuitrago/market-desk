@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Market Desk

where python >nul 2>nul
if errorlevel 1 (
  echo No se encuentra Python. Instalalo desde https://www.python.org/downloads/
  echo y marca la casilla "Add Python to PATH" durante la instalacion.
  pause
  exit /b 1
)

if not exist .venv (
  echo Primera ejecucion: instalando dependencias, tarda un par de minutos...
  python -m venv .venv
  call .venv\Scripts\activate.bat
  python -m pip install --upgrade pip >nul
  pip install -r requirements.txt
) else (
  call .venv\Scripts\activate.bat
)

if not exist .env copy .env.example .env >nul

echo.
echo Market Desk arrancando en http://localhost:8000
echo Deja esta ventana abierta mientras lo uses. Cierrala para apagarlo.
echo.
start "" http://localhost:8000
python -m uvicorn app.main:app --port 8000
pause
