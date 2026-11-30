@echo off
REM EMERGENCIA: as acoes deste PC voltam para os programas antigos. O app novo deixa de punir neste PC.
REM Para desfazer: python -m app_unico --chave todos app
cd /d "%~dp0"
"%~dp0..\ToxiBot\.venv\Scripts\python.exe" -m app_unico --chave todos classico
pause
