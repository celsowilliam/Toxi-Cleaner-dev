"""Histórico do Replay, SÓ LEITURA (passo 3). Tudo em `ROTAS_LER`; `ROTAS_AGIR` fica vazio de propósito.

Lê o banco do importador (`partida_dados`). Sem banco ainda, responde 404 `banco_nao_importado` (a tela manda importar pela rota
`partida_dados/importar`, que é AGIR). O texto digitado na busca não vai para log. O ID da GC e o nick aparecem na resposta porque
a tela do caso mostra os dois (como o historico.html); não há rota que escreva, aja na GC/EMAC ou abra arquivo.
"""
import logging
import re
import sqlite3

from app_unico import replay_exe
from app_unico.contrato import ErroDeRota

from . import consulta

log = logging.getLogger("app_unico.historico_replay")

MIN_BUSCA, MAX_BUSCA = 2, 60


def _banco():
    return replay_exe.variavel("APP_UNICO_PARTIDA_DADOS_DB")


def _dict(params):
    if not isinstance(params, dict):
        raise ErroDeRota(400, "pedido_invalido")
    return params


def _ler(funcao, *args):
    try:
        return funcao(*args, banco=_banco())
    except consulta.SemBanco:
        raise ErroDeRota(404, "banco_nao_importado") from None
    except sqlite3.Error as e:                        # banco sem as tabelas, travado ou corrompido: só o tipo
        log.warning("histórico: banco indisponível (%s)", type(e).__name__)
        raise ErroDeRota(503, "banco_indisponivel") from None


def rota_resumo(params):
    _dict(params)
    return {"ok": True, **_ler(consulta.resumo)}


def rota_semanas(params):
    _dict(params)
    return {"ok": True, "semanas": _ler(consulta.semanas)}


def rota_buscar(params):
    q = _dict(params).get("q")
    if not isinstance(q, str) or not MIN_BUSCA <= len(q.strip()) <= MAX_BUSCA:
        raise ErroDeRota(400, "busca_invalida")
    return {"ok": True, **_ler(consulta.buscar, q)}


def rota_jogador(params):
    gc = str(_dict(params).get("id_gc", ""))
    if not re.fullmatch(r"\d{3,12}", gc):
        raise ErroDeRota(400, "id_gc_invalido")
    ficha = _ler(consulta.perfil, gc)
    if ficha is None:
        raise ErroDeRota(404, "jogador_sem_casos")
    return {"ok": True, **ficha}


def rota_quadro(params):
    params = _dict(params)
    tipo = params.get("tipo", "partida")
    if tipo not in ("partida", "semana"):
        raise ErroDeRota(400, "tipo_invalido")
    ident = params.get("id")
    if ident is not None and not re.fullmatch(r"[\w .\-]{1,40}", str(ident)):
        raise ErroDeRota(400, "id_invalido")
    return {"ok": True, "quadro": _ler(lambda t, i, banco: consulta.quadro(t, i, banco), tipo, ident)}


ROTAS_LER = {"resumo": rota_resumo, "semanas": rota_semanas, "buscar": rota_buscar, "jogador": rota_jogador, "quadro": rota_quadro}
ROTAS_AGIR = {}
