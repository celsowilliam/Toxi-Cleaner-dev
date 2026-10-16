@echo off
REM Abre o ToxiCleaner com um clique (sem janela de terminal).
cd /d "%~dp0"

if not exist "venv\Scripts\pythonw.exe" (
    echo Ambiente virtual nao encontrado em "%~dp0venv".
    echo Crie o ambiente e instale as dependencias: python -m venv venv ^& venv\Scripts\pip install -r requirements.txt
    pause
    exit /b 1
)

start "" "venv\Scripts\pythonw.exe" "app\main.py"
