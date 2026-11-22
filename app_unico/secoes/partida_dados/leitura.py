"""Leitura do banco importado, para as telas da Partida (só SELECT; nada grava aqui)."""

import sqlite3

from .importador import banco_padrao


def _con(banco):
    caminho = (banco or banco_padrao()).replace("\\", "/")
    con = sqlite3.connect(f"file:{caminho}?mode=ro", uri=True, timeout=10)
    con.row_factory = sqlite3.Row
    return con


def _lista(sql, args, banco):
    con = _con(banco)
    try:
        return [dict(r) for r in con.execute(sql, args)]
    finally:
        con.close()


def vereditos_da_partida(partida, banco=None):
    return _lista("SELECT semana, jogador, partida, decisao, texto, prova, quando FROM vereditos WHERE partida=? ORDER BY semana, jogador",
                  (str(partida),), banco)


def rascunhos_da_partida(partida, banco=None):
    return _lista("SELECT partida, jogador, texto, prova, nome, gc FROM rascunhos WHERE partida=? ORDER BY jogador", (str(partida),), banco)


def finais_da_semana(semana, banco=None):
    return _lista("SELECT semana, jogador, decisao, partidas, texto, obs, quando FROM finais WHERE semana=? ORDER BY jogador", (str(semana),), banco)


def quadro_da_partida(partida, banco=None):
    return _lista("SELECT tipo, ident, pessoa, fonte, estado, semana, quando, analisados, vereditos FROM quadro WHERE tipo='partida' AND ident=? ORDER BY pessoa",
                  (str(partida),), banco)


def banido(chave, banco=None):
    r = _lista("SELECT banido FROM banidos WHERE chave=?", (str(chave),), banco)
    return bool(r[0]["banido"]) if r else None


def contagens(banco=None):
    con = _con(banco)
    try:
        return {t: con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
                for t in ("vereditos", "rascunhos", "finais", "banidos", "reports", "partidas", "quadro")}
    finally:
        con.close()
