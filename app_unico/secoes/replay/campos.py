"""Conferência dos campos que a tela manda e textos que podem voltar para ela."""
import re

from app_unico.contrato import ErroDeRota

RE_PARTIDA = re.compile(r"[0-9]{5,12}")
RE_JOGADOR = re.compile(r"[0-9]{1,12}")
RE_SEMANA = re.compile(r"Semana [0-9]{1,3}(?:_[0-9]{1,2})?")
RE_ITEM_VOZ = re.compile(r"voz_[0-9a-f]{8}")
_IP = re.compile(r"(?<![0-9.])(?:[0-9]{1,3}\.){3}[0-9]{1,3}(?::[0-9]+)?(?![0-9.])")
_STEAM = re.compile(r"7656119[0-9]{10}|STEAM_[0-9]:[0-9]:[0-9]+|\[U:1:[0-9]+\]")


def campos(params, obrigatorios, opcionais=()):
    if not isinstance(params, dict):
        raise ErroDeRota(400, "pedido_invalido")
    if set(params) - set(obrigatorios) - set(opcionais):
        raise ErroDeRota(400, "campo_nao_aceito")
    if set(obrigatorios) - set(params):
        raise ErroDeRota(400, "campo_faltando")
    return params


def texto(valor, regra, codigo):
    if not (isinstance(valor, str) and regra.fullmatch(valor)):
        raise ErroDeRota(400, codigo)
    return valor


def livre(valor, limite, codigo="texto_invalido"):
    if not isinstance(valor, str) or len(valor) > limite:
        raise ErroDeRota(400, codigo)
    return valor.strip()


def um_de(valor, opcoes, codigo):
    if not isinstance(valor, str) or valor not in opcoes:
        raise ErroDeRota(400, codigo)
    return valor


def ok(**mais):
    return {"ok": True, **mais}


def limpo(valor):
    """Nick, fala, chat e log: sem IP e sem Steam."""
    return _STEAM.sub("[steam]", _IP.sub("[ip]", str(valor or "")))


def texto_seguro(valor):
    """Etapa, aviso e erro do Replay podem trazer caminho ou endereço: aí vai um texto fixo."""
    t = str(valor or "")
    if len(t) > 160 or re.search(r"[\\/]|https?:|\.dem\b|\.mp3\b|[0-9]{15,}", t) or _IP.search(t):
        return "Veja o registro no Replay GC."
    return t
