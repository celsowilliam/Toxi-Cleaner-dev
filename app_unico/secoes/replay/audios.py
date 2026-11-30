"""Áudio do Replay na tela: o MP3 é copiado para `arquivos/replay/` do app e sai pela rota de arquivos (regra B).

A cópia é descartável: some depois de 2 h (o mesmo prazo com que o Replay apaga a comparação do Smurf).
"""
import hashlib
import logging
import os
import time

from app_unico import config
from app_unico.contrato import ErroDeRota

from . import motor

log = logging.getLogger("app_unico.replay")
VALIDADE_S = 2 * 3600
_indice = None


def definir_indice(indice):
    global _indice
    _indice = indice
    limpar()


def pasta():
    return os.path.join(config.pasta_dados(), "arquivos", "replay")


def limpar(agora=None):
    agora = time.time() if agora is None else agora
    try:
        nomes = os.listdir(pasta())
    except OSError:
        return
    for nome in nomes:
        caminho = os.path.join(pasta(), nome)
        try:
            if os.path.isfile(caminho) and agora - os.path.getmtime(caminho) > VALIDADE_S:
                os.remove(caminho)
        except OSError:
            pass            # tocando agora: sai na próxima


def entregar(tipo, pedacos, caso):
    if _indice is None:
        raise ErroDeRota(503, "arquivos_indisponiveis")
    limpar()
    nome = hashlib.sha256("|".join((tipo, *pedacos)).encode()).hexdigest()[:24] + ".mp3"
    destino = os.path.join(pasta(), nome)
    motor.baixar_audio(tipo, pedacos, destino)                 # sempre de novo: o Replay refaz o áudio do perfil
    try:
        return {"ok": True, "arquivo": _indice.registrar(destino, caso, "audio/mpeg"), "caso": caso}
    except Exception as e:                                     # ArquivoRecusado etc.: só o tipo
        log.warning("áudio recusado (%s)", type(e).__name__)
        raise ErroDeRota(403, "arquivo_recusado") from None
