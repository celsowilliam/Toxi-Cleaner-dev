@echo off
REM EMERGENCIA: as acoes deste PC voltam para os programas antigos. O app novo deixa de punir neste PC.
REM Deixe ao lado do ToxiUnico.exe.
setlocal
cd /d "%~dp0"
del /q "%LOCALAPPDATA%\ToxiGarga\logs\chave.txt" 2>nul
start /wait "" ToxiUnico.exe --chave todos classico
if errorlevel 1 echo ATENCAO: nao troquei tudo.
type "%LOCALAPPDATA%\ToxiGarga\logs\chave.txt"
pause
endlocal
