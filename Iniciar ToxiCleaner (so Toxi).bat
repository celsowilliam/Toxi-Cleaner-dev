@echo off
REM Rollback: abre somente o ToxiCleaner (janela propria), sem o shell unificado.
cd /d "%~dp0"

set "PYW=.venv\Scripts\pythonw.exe"
if not exist "%PYW%" set "PYW=venv\Scripts\pythonw.exe"

if not exist "%PYW%" (
    echo Ambiente virtual nao encontrado em "%~dp0.venv".
    pause
    exit /b 1
)

start "" "%PYW%" "app\main.py" --toxi
