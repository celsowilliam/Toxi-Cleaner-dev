@echo off
chcp 65001 >nul
title App novo (ToxiBot) - versao em desenvolvimento
rem Abre o app novo direto do codigo, sem gerar .exe: sempre com o ultimo commit dos agentes.
rem Usa o Python do ToxiBot original (..\ToxiBot\.venv). Fechar a janela do app fecha tudo.

cd /d "%~dp0"
set "PY=%~dp0..\ToxiBot\.venv\Scripts\python.exe"
if not exist "%PY%" (
    echo Nao achei o Python do ToxiBot em "%PY%".
    pause
    exit /b 1
)

echo Abrindo o app novo...
"%PY%" -m app_unico %*
if errorlevel 1 (
    echo.
    echo O app fechou com erro. Mande um print desta janela para o Maestro.
    pause
)
