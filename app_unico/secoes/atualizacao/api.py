"""Seção `atualizacao`: avisa quando há versão nova do app (SÓ avisa; nunca baixa nem instala sozinho).

Lê o `versao.json` PÚBLICO do repositório Toxi-Cleaner (sem login, sem dado de jogador, sem nada enviado). Se a versão for maior
que a deste app, a tela mostra um aviso com o botão "Baixar": o botão abre o link do release no navegador padrão.
O link só vale se for de um release do próprio repositório (mesma regra do app clássico). Sem internet ou resposta estranha:
fica em silêncio (`nova: false`).
"""
import json
import re
import threading
import urllib.request
import webbrowser

from app_unico import config
from app_unico.contrato import ErroDeRota
from toxigarga_core.updater import e_mais_nova

URL_VERSAO = "https://raw.githubusercontent.com/celsowilliam/Toxi-Cleaner/refs/heads/master/versao.json"
PREFIXO_DOWNLOAD = "https://github.com/celsowilliam/Toxi-Cleaner/releases/download/"
RE_LINK = re.compile(re.escape(PREFIXO_DOWNLOAD) + r"[\w.-]+/[\w.-]+")
TEMPO_LIMITE = 5
_trava = threading.Lock()
_ultimo = {"link": ""}


def _buscar() -> dict:
    with urllib.request.urlopen(URL_VERSAO, timeout=TEMPO_LIMITE) as r:       # noqa: S310 (URL fixa, https)
        return json.loads(r.read(64 * 1024).decode("utf-8"))


def avaliar(dados, atual: str):
    """(versão, link, novidades) quando `dados` traz versão maior que `atual` com link válido; senão None."""
    try:
        versao, link = str(dados["versao"]), str(dados["url_exe"])
        if not (RE_LINK.fullmatch(link) and ".." not in link and e_mais_nova(versao, atual)):
            return None
        nov = dados.get("novidades", [])
        novidades = [str(x)[:200] for x in nov[:6]] if isinstance(nov, list) else []
        return versao, link, novidades
    except (KeyError, TypeError, ValueError, AttributeError):
        return None


def verificar(params: dict) -> dict:
    if params:
        raise ErroDeRota(400, "campos_invalidos")
    try:
        achado = avaliar(_buscar(), config.VERSAO_APP)
    except Exception:                                # sem internet, JSON ruim, repositório fora: silêncio
        achado = None
    with _trava:
        _ultimo["link"] = achado[1] if achado else ""
    if not achado:
        return {"nova": False, "atual": config.VERSAO_APP}
    return {"nova": True, "atual": config.VERSAO_APP, "versao": achado[0], "novidades": achado[2]}


def abrir_download(params: dict) -> dict:
    """Abre no navegador o link da versão nova achada por `verificar` (nunca um link vindo da tela)."""
    if params:
        raise ErroDeRota(400, "campos_invalidos")
    with _trava:
        link = _ultimo["link"]
    if not link or not RE_LINK.fullmatch(link):
        raise ErroDeRota(409, "sem_versao_nova")
    webbrowser.open(link)
    return {"aberto": True}


ROTAS_LER = {"verificar": verificar, "abrir_download": abrir_download}
