@echo off
title Garga Intel
cd /d "%~dp0"
REM Garga Intel (modulo do app unificado). Usa o ambiente proprio do Garga (Flet 0.23.2)
REM ate a unificacao de dependencias (F2).
if not exist ".venv-garga\Scripts\python.exe" (
    echo Ambiente do Garga nao encontrado em "%~dp0.venv-garga".
    echo Crie com: python -m venv .venv-garga ^& .venv-garga\Scripts\pip install -r modulos\garga\requirements.txt
    pause
    exit /b 1
)
".venv-garga\Scripts\python.exe" -m modulos.garga.main
if errorlevel 1 (
    echo.
    echo O Garga Intel fechou com erro. Veja a mensagem acima.
    pause
)
