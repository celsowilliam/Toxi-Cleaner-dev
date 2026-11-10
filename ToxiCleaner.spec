# -*- mode: python ; coding: utf-8 -*-
# Build do app unificado (ToxiCleaner + Garga Intel). Rode pelo build.bat (ou:
#   .venv\Scripts\python.exe -m PyInstaller --noconfirm --clean ToxiCleaner.spec).
# Segredos NUNCA entram no executável: só os arquivos listados em `datas` são embutidos, e
# credenciais/.env/perfis/logs estão em `excludes`/não aparecem aqui. tools/verificar_exe.py confere.
import os
import sys

from PyInstaller.utils.hooks import collect_all, collect_submodules
from PyInstaller.utils.win32.versioninfo import (
    FixedFileInfo, StringFileInfo, StringStruct, StringTable, VarFileInfo, VarStruct, VSVersionInfo,
)

RAIZ = os.path.abspath(SPECPATH)
sys.path.insert(0, RAIZ)
from app import tema  # noqa: E402  (NOME_APP / VERSAO_APP: fonte única da versão)

NOME_EXE = "ToxiCleaner"
VERSAO = tema.VERSAO_APP
_partes = ([int(p) for p in VERSAO.split(".") if p.isdigit()] + [0, 0, 0, 0])[:4]

# Metadados do .exe (Propriedades > Detalhes), gerados da versão de app/tema.py.
versao_info = VSVersionInfo(
    ffi=FixedFileInfo(filevers=tuple(_partes), prodvers=tuple(_partes)),
    kids=[
        StringFileInfo([StringTable("041604B0", [
            StringStruct("ProductName", NOME_EXE),
            StringStruct("FileDescription", f"{NOME_EXE} (ToxiCleaner + Garga Intel)"),
            StringStruct("FileVersion", VERSAO),
            StringStruct("ProductVersion", VERSAO),
            StringStruct("OriginalFilename", NOME_EXE + ".exe"),
        ])]),
        VarFileInfo([VarStruct("Translation", [0x0416, 0x04B0])]),
    ],
)

# Dados embutidos (somente leitura, em sys._MEIPASS). config.json editável fica AO LADO do .exe
# (build.bat copia); se faltar, o app usa esta cópia embutida.
datas = [
    ("config.json", "."),
    ("gc_logo.png", "."),
    ("versao.json", "."),
    ("app/assets", "app/assets"),
    # Painel de Smurf: página React já compilada (web/painel-smurf -> npm run build); servida só em 127.0.0.1
    ("modulos/garga/painel_smurf/estatico", "modulos/garga/painel_smurf/estatico"),
]
binaries = []
hiddenimports = []

# Pacotes com dados/binários próprios: o cliente do Flet, o driver do Playwright e o Selenium.
for pacote in ("flet", "flet_desktop", "playwright", "selenium"):
    d, b, h = collect_all(pacote)
    datas += d
    binaries += b
    hiddenimports += h

# O shell carrega os módulos por importlib (invisível para o PyInstaller): listar tudo explicitamente.
for pacote in ("app", "modulos", "toxigarga_core", "supabase", "postgrest", "realtime", "storage3",
               "supabase_auth", "supabase_functions", "gspread", "google_auth_oauthlib",
               "google.auth", "google.oauth2", "google.genai", "dotenv", "plyer.platforms.win"):
    try:
        hiddenimports += collect_submodules(pacote)
    except Exception as e:  # pacote opcional ausente no ambiente de build
        print(f"[spec] aviso: sem submódulos de {pacote}: {e}")

a = Analysis(
    ["app/main.py"],
    pathex=[RAIZ],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        # Segredos e dados do usuário: nunca no executável.
        "credenciais",
        # Dependências antigas sem uso.
        "customtkinter", "eel", "bottle", "gevent", "tkinter",
    ],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

# Padrão: pasta (onedir). O onefile extrai ~260 MB em %TEMP% a CADA abertura (e deixa lixo se o
# processo for encerrado à força), o que falha com pouco espaço em disco ou antivírus segurando o
# arquivo ("Failed to extract ... decompression resulted in return code -1"). Para o modo de arquivo
# único: defina TOXI_ONEFILE=1 antes de rodar o build.
ONEFILE = os.environ.get("TOXI_ONEFILE") == "1"

_opcoes_exe = dict(
    name=NOME_EXE,
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,            # UPX aumenta falsos positivos de antivírus em .exe de PyInstaller
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    version=versao_info,
    icon=os.path.join(RAIZ, "app", "assets", "logo", "app_icone_gc.ico"),   # ícone do .exe (onedir e onefile)
)

if ONEFILE:
    exe = EXE(pyz, a.scripts, a.binaries, a.datas, [], upx_exclude=[], runtime_tmpdir=None, **_opcoes_exe)
else:
    exe = EXE(pyz, a.scripts, [], exclude_binaries=True, **_opcoes_exe)
    coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, upx_exclude=[], name=NOME_EXE)
