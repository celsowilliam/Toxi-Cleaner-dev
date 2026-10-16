@echo off
REM ============================================================
REM  Gera o executavel unico ToxiCleaner.exe (ToxiCleaner + Garga Intel)
REM  Uso:  build.bat
REM  Variaveis opcionais:  TOXI_DIST (pasta do .exe, padrao dist)  TOXI_WORK (pasta de trabalho, padrao build)
REM  Nao publica nem envia nada. Segredos nunca entram no .exe (tools\verificar_exe.py confere).
REM ============================================================
setlocal
cd /d "%~dp0"

if not defined TOXI_DIST set "TOXI_DIST=dist"
if not defined TOXI_WORK set "TOXI_WORK=build"

REM 1. Ambiente virtual unico (.venv)
if not exist ".venv\Scripts\python.exe" (
    echo Criando ambiente virtual .venv ...
    where python >nul 2>nul && (python -m venv .venv) || (py -m venv .venv)
    if errorlevel 1 ( echo ERRO: nao foi possivel criar o .venv & exit /b 1 )
)
set "PY=.venv\Scripts\python.exe"

REM 2. Dependencias travadas (requirements.txt inclui o PyInstaller)
echo Instalando dependencias...
"%PY%" -m pip install -q -r requirements.txt
if errorlevel 1 ( echo ERRO: falha ao instalar dependencias & exit /b 1 )

REM 3. Gera o executavel
echo Gerando executavel com PyInstaller...
"%PY%" -m PyInstaller --noconfirm --clean --distpath "%TOXI_DIST%" --workpath "%TOXI_WORK%" ToxiCleaner.spec
if errorlevel 1 ( echo ERRO: PyInstaller falhou & exit /b 1 )

REM 4. Confere que nao ha segredo no executavel
"%PY%" tools\verificar_exe.py "%TOXI_DIST%\ToxiCleaner.exe"
if errorlevel 1 ( echo ERRO: verificacao do executavel falhou - NAO distribua este .exe & exit /b 1 )

REM 5. config.json fica ao lado do .exe para poder ser editado sem gerar o .exe de novo
copy /y config.json "%TOXI_DIST%\config.json" >nul

echo.
echo ============================================================
echo Pronto! %TOXI_DIST%\ToxiCleaner.exe
echo (dados do usuario - preferencias, logs, perfis - sao criados ao lado do .exe na 1a execucao)
echo ============================================================
if not defined CI pause
endlocal
