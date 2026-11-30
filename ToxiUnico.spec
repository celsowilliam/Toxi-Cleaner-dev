# -*- mode: python ; coding: utf-8 -*-
# Executável do app único. Rode pelo build_unico.bat. Segredos nunca entram: só o que está em `datas`.
# Variáveis só de BUILD: TOXI_REPLAY_DIR (pasta do Replay GC; padrão: ao lado deste projeto) e TOXI_FFMPEG (voz do Smurf).
import os
import sys

from PyInstaller.utils.hooks import collect_all, collect_submodules

RAIZ = os.path.abspath(SPECPATH)
sys.path.insert(0, RAIZ)
from app_unico import replay_exe  # noqa: E402

REPLAY = os.environ.get("TOXI_REPLAY_DIR") or replay_exe.pasta_replay_padrao()

datas = [
    ("config.json", "."),
    ("gc_logo.png", "."),
    ("versao.json", "."),
    ("app/assets", "app/assets"),
    ("app_unico/estatico", "app_unico/estatico"),
    ("app/assets/logo/app_icone_gc.ico", "app/assets/logo"),
    ("app_unico/placeholder", "app_unico/placeholder"),
    ("modulos/garga/painel_smurf/estatico", "modulos/garga/painel_smurf/estatico"),
]
datas += replay_exe.datas(REPLAY)
binaries = []
hiddenimports = list(replay_exe.hiddenimports(REPLAY))
# Voz do Smurf: só com TOXI_FFMPEG=<caminho do ffmpeg.exe> e as dependências no Python do build. Sem a variável, fica fora.
v_datas, v_bins, v_imports, v_pacotes = replay_exe.voz(REPLAY, os.environ.get(replay_exe.VAR_FFMPEG))
datas += v_datas
binaries += v_bins
hiddenimports += v_imports
print(f"[spec] voz do Smurf: {'embutida' if v_bins else 'fora'}")

for pacote in ("flet", "flet_desktop", "playwright", "selenium", "webview", "clr_loader", "pythonnet", *v_pacotes):
    d, b, h = collect_all(pacote)
    datas += d
    binaries += b
    hiddenimports += h

for pacote in ("app", "app_unico", "modulos", "toxigarga_core", "supabase", "postgrest", "realtime", "storage3",
               "supabase_auth", "supabase_functions", "gspread", "google_auth_oauthlib", "google.auth", "google.oauth2",
               "google.genai", "dotenv", "plyer.platforms.win"):
    try:
        hiddenimports += collect_submodules(pacote)
    except Exception as e:
        print(f"[spec] aviso: sem submódulos de {pacote}: {e}")

a = Analysis(
    ["app_unico_exe.py"], pathex=[RAIZ], binaries=binaries, datas=datas, hiddenimports=hiddenimports, hookspath=[],
    hooksconfig={}, runtime_hooks=[], excludes=["credenciais", "customtkinter", "eel", "gevent", "tkinter"],
    noarchive=False, optimize=0,
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="ToxiUnico", debug=False, bootloader_ignore_signals=False,
          strip=False, upx=False, console=False, disable_windowed_traceback=False,
          icon=os.path.join(RAIZ, "app", "assets", "logo", "app_icone_gc.ico"))
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, upx_exclude=[], name="ToxiUnico")
