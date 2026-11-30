@echo off
chcp 65001 >nul
rem Chave deste PC: "Chave das acoes.bat" TIPO app^|classico   (ex.: garga.punir app)
rem Antes de virar para app: o programa antigo desse tipo precisa estar com a trava (veja o CONTEXTO.md).
cd /d "%~dp0"
"%~dp0..\ToxiBot\.venv\Scripts\python.exe" -m app_unico --chave %1 %2
pause
