"""Rotas da Partida (só leitura). `abrir` devolve a URL para o iframe; a escuta das páginas sobe no primeiro pedido.

    POST /api/partida/lista  {}                      -> {"partidas": [...]}
    POST /api/partida/abrir  {"partida", "aba"}      -> {"url", "origem", ...}   aba: replay|log|alertas|provas|voz|chat
"""
import logging
import os
import re
import threading

from app_unico.contrato import ErroDeRota

from . import leitura, paginas

log = logging.getLogger("app_unico.partida")

_trava = threading.Lock()
_servico = None


def servico():
    global _servico
    with _trava:
        if _servico is None:
            try:
                _servico = paginas.Paginas(paginas.PORTA)
            except OSError:
                raise ErroDeRota(503, "porta_ocupada") from None
        return _servico


def encerrar():
    global _servico
    with _trava:
        if _servico is not None:
            _servico.parar()
            _servico = None
    leitura.cache.limpa()


def _vereditos():
    """(por partida, erro). Ilegível não vira "sem veredito": a tela recebe o código e não afirma nada."""
    try:
        return leitura.vereditos_por_partida(), None
    except leitura.Falha as e:
        return None, e.codigo


def _resumo(partida, vereditos):
    try:
        info, erro = leitura.info(partida), None
    except leitura.Falha as e:
        info, erro = {}, e.codigo
    mapa = info.get("mapa")
    pronta = leitura.existe(partida, "data.js")
    return {"id": str(partida),
            "mapa": mapa if isinstance(mapa, str) and re.fullmatch(r"[a-z0-9_]{1,40}", mapa) else None,
            "pronta": pronta,
            "limpa": not pronta and leitura.existe(partida, "resumo.json"),
            "tem": {"replay": pronta, "voz": pronta, "chat": leitura.tem_chat(partida)},
            "conferir": None if erro else bool(info.get("conferencia")),     # "Conferir ID e demo"
            "demo": leitura.demo(info.get("demo")),
            "veredito": None if vereditos is None else vereditos.get(str(partida), leitura.SEM_VEREDITO)}


def rota_lista(params):
    try:
        nomes = os.listdir(leitura.pasta_dados())
    except FileNotFoundError:
        nomes = []
    except OSError:
        raise ErroDeRota(502, "dados_ilegiveis") from None
    ids = sorted((m[1] for m in (re.fullmatch(r"replay_([1-9]\d{4,11})", n) for n in nomes) if m), key=int, reverse=True)
    vereditos, erro = _vereditos()
    return {"partidas": [_resumo(i, vereditos) for i in ids], "erro_vereditos": erro}


def rota_abrir(params):
    partida, aba = str(params.get("partida", "")), str(params.get("aba", "replay"))
    if not re.fullmatch(r"[1-9]\d{4,11}", partida):
        raise ErroDeRota(400, "partida_invalida")
    if aba not in paginas.PAGINAS:
        raise ErroDeRota(400, "aba_invalida")
    vereditos, erro = _vereditos()
    resumo = _resumo(partida, vereditos)
    if aba == "chat":
        if not resumo["tem"]["chat"]:
            raise ErroDeRota(404, "sem_chat")
    elif not resumo["pronta"]:
        raise ErroDeRota(404, "replay_limpo" if resumo["limpa"] else "sem_replay")
    try:
        paginas.modelo(paginas.PAGINAS[aba])
    except leitura.Falha:
        raise ErroDeRota(503, "replay_ausente") from None
    s = servico()
    return {"url": s.url(partida, aba), "origem": s.origem, "aba": aba, "ocioso_s": paginas.OCIOSO_S,
            "maximo_s": paginas.MAXIMO_S, "partida": resumo, "erro_vereditos": erro}


ROTAS_LER = {"lista": rota_lista, "abrir": rota_abrir}
