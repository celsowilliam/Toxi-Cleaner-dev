@echo off
REM A punicao do Toxi neste PC volta para o Classico.
REM Deixe ao lado do ToxiUnico.exe.
setlocal
cd /d "%~dp0"
del /q "%LOCALAPPDATA%\ToxiGarga\logs\dono_toxi_punir.txt" 2>nul
start /wait "" ToxiUnico.exe --toxi-punir classico
if errorlevel 1 echo ATENCAO: nao troquei.
type "%LOCALAPPDATA%\ToxiGarga\logs\dono_toxi_punir.txt"
pause
endlocal
