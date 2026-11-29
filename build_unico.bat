@echo off
REM Gera o app unico em PASTA: %TOXI_DIST%\ToxiUnico\ToxiUnico.exe. Nao publica nem envia nada.
REM Variaveis: TOXI_PY (python do .venv), TOXI_DIST, TOXI_WORK, TOXI_REPLAY_DIR.
setlocal
cd /d "%~dp0"
if not defined TOXI_PY set "TOXI_PY=.venv\Scripts\python.exe"
if not defined TOXI_DIST set "TOXI_DIST=dist"
if not defined TOXI_WORK set "TOXI_WORK=build"
"%TOXI_PY%" -m PyInstaller --noconfirm --clean --distpath "%TOXI_DIST%" --workpath "%TOXI_WORK%" ToxiUnico.spec
if errorlevel 1 ( echo ERRO: PyInstaller falhou & exit /b 1 )
"%TOXI_PY%" tools\verificar_exe.py "%TOXI_DIST%\ToxiUnico"
if errorlevel 1 ( echo ERRO: verificacao falhou - NAO use este .exe & exit /b 1 )
copy /y config.json "%TOXI_DIST%\ToxiUnico\config.json" >nul
copy /y ligar_punir_no_app.bat "%TOXI_DIST%\ToxiUnico\" >nul
copy /y voltar_punir_ao_classico.bat "%TOXI_DIST%\ToxiUnico\" >nul
echo Pronto: %TOXI_DIST%\ToxiUnico\ToxiUnico.exe
endlocal
