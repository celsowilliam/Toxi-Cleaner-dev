@echo off
REM ============================================================
REM  Gera o ToxiCleaner (ToxiCleaner + Garga Intel) em PASTA: dist\ToxiCleaner\ToxiCleaner.exe + _internal
REM  Uso:  build.bat
REM  Variaveis opcionais:  TOXI_DIST (padrao dist)  TOXI_WORK (padrao build)
REM                        TOXI_ONEFILE=1 gera um unico .exe (extrai ~260 MB em %%TEMP%% a cada abertura)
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

REM 4. Confere que nao ha segredo no pacote
if "%TOXI_ONEFILE%"=="1" (set "SAIDA=%TOXI_DIST%\ToxiCleaner.exe") else (set "SAIDA=%TOXI_DIST%\ToxiCleaner")
"%PY%" tools\verificar_exe.py "%SAIDA%"
if errorlevel 1 ( echo ERRO: verificacao do executavel falhou - NAO distribua este .exe & exit /b 1 )

REM 5. config.json fica ao lado do .exe para poder ser editado sem gerar o build de novo
if "%TOXI_ONEFILE%"=="1" (copy /y config.json "%TOXI_DIST%\config.json" >nul) else (copy /y config.json "%TOXI_DIST%\ToxiCleaner\config.json" >nul)

echo.
echo ============================================================
echo Pronto! %SAIDA%
echo (dados do usuario - preferencias, logs, perfis - sao criados ao lado do .exe na 1a execucao)
echo ============================================================
if not defined CI pause
endlocal
