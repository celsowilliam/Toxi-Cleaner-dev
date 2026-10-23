@echo off
title Garga Intel
cd /d "%~dp0"
REM Garga Intel (modulo do app unificado), janela propria. Usa o ambiente unico (.venv, Flet 0.28.3).
REM Para abrir as duas areas na mesma janela, use "Iniciar ToxiCleaner.bat".
if not exist ".venv\Scripts\python.exe" (
    echo Ambiente virtual nao encontrado em "%~dp0.venv".
    echo Crie o ambiente e instale as dependencias: python -m venv .venv ^& .venv\Scripts\python.exe -m pip install -r requirements.txt
    pause
    exit /b 1
)
".venv\Scripts\python.exe" -m modulos.garga.main
if errorlevel 1 (
    echo.
    echo O Garga Intel fechou com erro. Veja a mensagem acima.
    pause
)
