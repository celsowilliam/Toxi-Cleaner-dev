@echo off
title Garga Intel
cd /d "%~dp0"
".venv\Scripts\python.exe" "src\main.py"
if errorlevel 1 (
    echo.
    echo O Garga Intel fechou com erro. Veja a mensagem acima.
    pause
)
