"""Seção `atualizacao`: acha versão nova nos releases PÚBLICOS da Atena e, no .exe, baixa e instala quando a pessoa pede.

Nada é enviado. Só valem releases `unico-pre-10-12-<build>` do próprio repositório, com o zip de nome esperado e o sha256
informado pelo GitHub; arquivo que não confere não é instalado. A instalação copia por cima da pasta do programa depois que ele
fecha, preservando `config.json` e `equipe_servidor.json`. Rodando pelo código (sem .exe), só abre o link no navegador.
"""
import hashlib
import json
import logging
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
import webbrowser
import zipfile

from app_unico import config
from app_unico.contrato import ErroDeRota

log = logging.getLogger("app_unico.atualizacao")

URL_RELEASES = "https://api.github.com/repos/celsowilliam/Toxi-Cleaner-dev/releases?per_page=20"
PREFIXO = "https://github.com/celsowilliam/Toxi-Cleaner-dev/releases/download/"
RE_TAG = re.compile(r"unico-pre-10-12-(\d{1,5})")
EXE = "ToxiUnico.exe"
PRESERVAR = ("config.json", "equipe_servidor.json")
TEMPO_LIMITE = 8
_trava = threading.Lock()
_ultimo: dict = {}                                     # o achado da última `verificar` (a tela nunca manda link)
_andamento = {"fase": "parado", "pct": 0, "erro": ""}


def _buscar():
    pedido = urllib.request.Request(URL_RELEASES, headers={"User-Agent": "Atena", "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(pedido, timeout=TEMPO_LIMITE) as r:       # noqa: S310 (URL fixa, https)
        return json.loads(r.read(2 * 1024 * 1024).decode("utf-8"))


def avaliar(releases, atual: int):
    """O release de maior build, se for maior que `atual`: {build, link, sha256, tamanho}; senão None."""
    melhor = None
    for r in releases if isinstance(releases, list) else []:
        try:
            m = RE_TAG.fullmatch(str(r["tag_name"]))
            if r.get("draft") or not m or int(m.group(1)) <= atual:
                continue
            build = int(m.group(1))
            for a in r.get("assets") or []:
                link = f"{PREFIXO}{m.group(0)}/ToxiUnico-v{build}.zip"
                sha = str(a.get("digest") or "")
                if a.get("browser_download_url") == link and re.fullmatch(r"sha256:[0-9a-f]{64}", sha):
                    if melhor is None or build > melhor["build"]:
                        melhor = {"build": build, "link": link, "sha256": sha[7:], "tamanho": int(a["size"])}
        except (KeyError, TypeError, ValueError, AttributeError):
            continue
    return melhor


def _sem_campos(params) -> None:
    if params:
        raise ErroDeRota(400, "campos_invalidos")


def _automatico() -> bool:
    return bool(getattr(sys, "frozen", False))


def verificar(params: dict) -> dict:
    _sem_campos(params)
    try:
        achado = avaliar(_buscar(), config.BUILD)
    except Exception:                                  # sem internet, resposta ruim: silêncio
        achado = None
    with _trava:
        _ultimo.clear()
        _ultimo.update(achado or {})
    if not achado:
        return {"nova": False}
    return {"nova": True, "versao": str(achado["build"]), "automatico": _automatico()}


def andamento(params: dict) -> dict:
    _sem_campos(params)
    return dict(_andamento)


def _ocupado() -> bool:
    """Robô trabalhando ou ação real em andamento: atualizar fecharia o app no meio."""
    try:
        from app_unico.secoes.limpar_toxi import api as limpeza
        from toxigarga_core.acoes import donos
        from toxigarga_core.acoes.registro import RegistroAcoes
        if limpeza.rodando():
            return True
        registro = RegistroAcoes()
        return any(registro.tem_pendente(t, com_incertas=False) for t in donos.PODE_SER_DO_APP | donos.SO_PELO_NOME)
    except Exception:
        return True                                    # na dúvida, não fecha


def atualizar(params: dict) -> dict:
    """No .exe: baixa, confere e instala. Pelo código: abre o link do zip no navegador."""
    _sem_campos(params)
    with _trava:
        achado = dict(_ultimo)
        if not achado:
            raise ErroDeRota(409, "sem_versao_nova")
        if not _automatico():
            webbrowser.open(achado["link"])
            return {"automatico": False}
        if _andamento["fase"] in ("baixando", "instalando"):
            return {"automatico": True}
        if _ocupado():
            raise ErroDeRota(409, "ja_rodando")
        _andamento.update(fase="baixando", pct=0, erro="")
        threading.Thread(target=_instalar, args=(achado,), daemon=True).start()
    return {"automatico": True}


def _baixar(achado: dict, destino: str) -> None:
    soma, feito = hashlib.sha256(), 0
    pedido = urllib.request.Request(achado["link"], headers={"User-Agent": "Atena"})
    with urllib.request.urlopen(pedido, timeout=60) as r, open(destino, "wb") as f:     # noqa: S310
        while True:
            pedaco = r.read(1024 * 1024)
            if not pedaco:
                break
            f.write(pedaco)
            soma.update(pedaco)
            feito += len(pedaco)
            _andamento["pct"] = min(99, feito * 100 // max(achado["tamanho"], 1))
    if soma.hexdigest() != achado["sha256"]:
        raise ValueError("arquivo_nao_confere")


def roteiro(pid: int, novo: str, pasta: str) -> str:
    """O .bat que troca os arquivos depois que o app fecha e abre de novo."""
    preservar = " ".join(PRESERVAR)
    return "\r\n".join([
        "@echo off",
        "chcp 65001 >nul",
        ":espera",
        f'tasklist /FI "PID eq {pid}" /NH | find " {pid} " >nul && (ping -n 2 127.0.0.1 >nul & goto espera)',
        "ping -n 4 127.0.0.1 >nul",
        f'robocopy "{novo}" "{pasta}" /E /R:10 /W:2 /XF {preservar} >nul',
        "if %ERRORLEVEL% GEQ 8 (",
        f"  echo A atualizacao nao terminou. Baixe o zip de novo e extraia por cima desta pasta: {pasta}",
        "  pause",
        "  exit /b 1",
        ")",
        f'start "" "{os.path.join(pasta, EXE)}"',
        ""])


def _fechar_app() -> None:
    import webview
    for janela in list(webview.windows):
        janela.destroy()


def _instalar(achado: dict) -> None:
    try:
        base = tempfile.mkdtemp(prefix="atena-atualizacao-")
        zipado, novo = os.path.join(base, "novo.zip"), os.path.join(base, "novo")
        _baixar(achado, zipado)
        _andamento.update(fase="instalando", pct=100)
        with zipfile.ZipFile(zipado) as z:
            z.extractall(novo)                         # noqa: S202 (conferido pelo sha256 do release)
        os.remove(zipado)
        if not os.path.isfile(os.path.join(novo, EXE)):
            raise ValueError("arquivo_nao_confere")
        if _ocupado():                                 # começou algo enquanto baixava
            raise ValueError("ja_rodando")
        bat = os.path.join(base, "atualizar.bat")
        with open(bat, "w", encoding="utf-8", newline="") as f:
            f.write(roteiro(os.getpid(), novo, os.path.dirname(sys.executable)))
        subprocess.Popen(["cmd", "/c", bat], cwd=base, close_fds=True)
        time.sleep(0.5)
        _fechar_app()
    except Exception as e:                             # E2: só o tipo ou o código
        log.warning("atualização não instalada (%s)", type(e).__name__)
        codigo = str(e) if str(e) in ("arquivo_nao_confere", "ja_rodando") else "falhou"
        _andamento.update(fase="parado", erro=codigo)


ROTAS_LER = {"verificar": verificar, "andamento": andamento}
ROTAS_LOCAIS = {"atualizar": atualizar}
