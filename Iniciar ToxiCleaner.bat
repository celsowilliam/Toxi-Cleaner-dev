@echo off
REM Abre o app unificado (ToxiCleaner + Garga Intel) com um clique, sem janela de terminal.
REM Rollback: "Iniciar ToxiCleaner (so Toxi).bat" abre apenas o ToxiCleaner, como antes.
cd /d "%~dp0"

set "PYW=.venv\Scripts\pythonw.exe"
if not exist "%PYW%" set "PYW=venv\Scripts\pythonw.exe"

if not exist "%PYW%" (
    echo Ambiente virtual nao encontrado em "%~dp0.venv".
    echo Crie o ambiente e instale as dependencias: python -m venv .venv ^& .venv\Scripts\python.exe -m pip install -r requirements.txt
    pause
    exit /b 1
)

start "" "%PYW%" "app\main.py"
