"""O que foi lido de cada report, guardado neste PC para a tela abrir na hora. Cifrado (chave protegida pelo Windows), em
%LOCALAPPDATA%\\ToxiGarga (fora do git e do OneDrive), por 40 dias, sem o e-mail do reportante. Nada vai para log.

Serve só para MOSTRAR: toda ação real relê o site antes (caminho_novo, caminho_resultado e o motor).
"""
import logging
import os
import threading
import time

from app_unico import config

log = logging.getLogger("app_unico.guardados")

DIAS = 40
_agora = time.time
_trava = threading.RLock()
_pasta = None                    # teste troca; None = %LOCALAPPDATA%\ToxiGarga


def _abrir():
    from toxigarga_core.cofre.cifra import Cofre
    pasta = _pasta or config.pasta_dados()
    os.makedirs(pasta, exist_ok=True)
    cofre = Cofre.abrir_ou_criar(os.path.join(pasta, "reports_lidos.key"))
    return cofre, os.path.join(pasta, "reports_lidos.bin")


def _tudo():
    cofre, arq = _abrir()
    d = cofre.carregar_arquivo(arq, padrao={}, aceitar_legado_claro=False)
    limite = _agora() - DIAS * 86400
    return cofre, arq, {k: {n: v for n, v in (d.get(k) or {}).items() if v.get("em", 0) >= limite} for k in ("reports", "nicks")}


def _mudar(parte: str, novos: dict) -> None:
    try:
        with _trava:
            cofre, arq, d = _tudo()
            d[parte].update({n: {**v, "em": _agora()} for n, v in novos.items()})
            cofre.salvar_arquivo(arq, d)
    except Exception as erro:                       # sem cache, a tela lê o site como antes
        log.warning("não guardei o report (%s)", type(erro).__name__)


def _ler(parte: str) -> dict:
    try:
        with _trava:
            return _tudo()[2][parte]
    except Exception as erro:
        log.warning("não li os guardados (%s)", type(erro).__name__)
        return {}


def guardar(numero, dados) -> None:
    """Só o que veio da página DESTE report (186184), com jogadores."""
    numero = str(numero)
    if not isinstance(dados, dict) or dados.get("report_id_pagina", numero) != numero or not dados.get("jogadores"):
        return
    _mudar("reports", {numero: {"dados": {k: v for k, v in dados.items() if k != "email_reportante"}}})


def apagar(numero) -> None:
    """Report concluído: o detalhe não fica no PC."""
    try:
        with _trava:
            cofre, arq, d = _tudo()
            if d["reports"].pop(str(numero), None) is not None:
                cofre.salvar_arquivo(arq, d)
    except Exception as erro:
        log.warning("não apaguei o guardado (%s)", type(erro).__name__)


def ler(numero):
    """(dados, quando) ou None."""
    v = _ler("reports").get(str(numero))
    return (v["dados"], v["em"]) if v else None


def guardar_nicks(nicks: dict) -> None:
    if nicks:
        _mudar("nicks", {str(i): {"nick": n} for i, n in nicks.items() if n})


def nicks(ids) -> dict:
    todos = _ler("nicks")
    return {str(i): todos[str(i)]["nick"] for i in ids if str(i) in todos}
