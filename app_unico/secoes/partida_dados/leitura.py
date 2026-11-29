"""Leitura do banco importado, para as telas da Partida (só SELECT; nada grava aqui)."""

import os
import sqlite3

from .importador import banco_padrao

TABELAS = ("vereditos", "rascunhos", "finais", "banidos", "reports", "partidas", "quadro")


def pronto(banco=None):
    """False se o banco ainda não existe ou ainda não tem as tabelas (1ª importação começando): para a tela, é vazio.
    Banco corrompido levanta `sqlite3.DatabaseError`. Não cria arquivo."""
    if not os.path.isfile(banco or banco_padrao()):
        return False
    con = _con(banco)
    try:
        tem = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    finally:
        con.close()
    return set(TABELAS) | {"meta"} <= tem


def _con(banco):
    caminho = (banco or banco_padrao()).replace("\\", "/")
    con = sqlite3.connect(f"file:{caminho}?mode=ro", uri=True, timeout=10)
    con.row_factory = sqlite3.Row
    return con


def _lista(sql, args, banco):
    if not pronto(banco):
        return []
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
    if not pronto(banco):
        return {t: 0 for t in TABELAS}
    con = _con(banco)
    try:
        return {t: con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in TABELAS}
    finally:
        con.close()


def ultima_importacao(banco=None):
    r = _lista("SELECT valor FROM meta WHERE chave='ultima_importacao'", (), banco)
    return r[0]["valor"] if r else None


def _fora(con):
    if not con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='controle'").fetchone():
        return {}                                     # banco de antes da retenção: a próxima importação cria
    return {r[0]: r[1] for r in con.execute("SELECT partida, fora FROM controle WHERE fora IS NOT NULL")}


def fora_do_app(banco=None):
    """{partida: "apagada" | "expirada"}: não aparecem na tela Partida (o histórico continua no banco)."""
    if not pronto(banco):
        return {}
    con = _con(banco)
    try:
        return _fora(con)
    finally:
        con.close()


def partidas(banco=None):
    """Lista da tela Partida: só dados da partida (nada de nick, ID de jogador ou texto). Da mais nova (número maior) para a mais antiga."""
    if not pronto(banco):
        return []
    achadas = {}

    def item(ident):
        if not (ident and ident.isascii() and ident.isdigit()):
            return {}                                 # descartado
        return achadas.setdefault(ident, {"id": ident, "data": None, "mapa": None, "tem_resumo": False, "vereditos": 0})

    def mapa(valor):
        return valor if valor and valor != "(sem mapa)" else None

    con = _con(banco)
    try:
        con.execute("BEGIN")                          # as consultas veem o mesmo retrato do banco
        for r in con.execute("SELECT partida, mapa, tem_resumo FROM partidas"):
            item(r["partida"]).update(mapa=mapa(r["mapa"]), tem_resumo=bool(r["tem_resumo"]))
        for r in con.execute("SELECT partida, mapa, data_report FROM reports ORDER BY rowid"):
            p = item(r["partida"])
            p["data"] = p.get("data") or r["data_report"] or None
            p["mapa"] = p.get("mapa") or mapa(r["mapa"])
        for r in con.execute("SELECT partida, COUNT(*) AS n FROM vereditos WHERE decisao<>'' GROUP BY partida"):
            item(r["partida"])["vereditos"] = r["n"]
        for ident in _fora(con):
            achadas.pop(ident, None)
    finally:
        con.close()
    return sorted(achadas.values(), key=lambda p: int(p["id"]), reverse=True)
