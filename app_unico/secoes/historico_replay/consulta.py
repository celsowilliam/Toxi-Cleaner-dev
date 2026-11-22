"""Consultas do Histórico do Replay (o que o `historico.html` fazia com /api/report), lendo o banco do importador.

Só SELECT: o banco abre em modo somente leitura (`mode=ro`). Nada de rede, navegador, Drive ou arquivos do Replay.
Um "caso" é um jogador reportado em uma partida de uma semana: junta os reports (CSV), o veredito dado na tela e a decisão final.
"""
import os
import re
import unicodedata

from app_unico.secoes.partida_dados import leitura

LIMITE_BUSCA = 200
URL_PROVA = re.compile(r"^https?://", re.I)


class SemBanco(Exception):
    pass


def _norm(texto):
    sem = unicodedata.normalize("NFD", str(texto or ""))
    return "".join(c for c in sem if not unicodedata.combining(c)).lower()


def _abrir(banco):
    caminho = banco or leitura.banco_padrao()
    if not os.path.isfile(caminho):
        raise SemBanco()
    return leitura._con(caminho)


def _provas(texto):
    return [u for u in str(texto or "").split() if URL_PROVA.match(u)]       # só http(s): nunca javascript: nem data:


def _rodada(valor):
    try:
        return int(str(valor).strip()) + 1                                    # o relatório conta a partir do 0; a tela, do 1
    except ValueError:
        return None


def _casos(banco):
    """Lista de casos, do mais novo para o mais antigo (ordem de entrada dos reports no banco)."""
    con = _abrir(banco)
    try:
        reports = con.execute("SELECT semana, id_gc, nick, partida, mapa, round, motivo, id_reporter, nick_reporter FROM reports ORDER BY rowid").fetchall()
        vered = {(r["semana"], r["jogador"], r["partida"]): r for r in con.execute("SELECT semana, jogador, partida, decisao, texto, prova, quando FROM vereditos")}
        finais = {(r["semana"], r["jogador"]): r for r in con.execute("SELECT semana, jogador, decisao FROM finais")}
        prontas = {r[0] for r in con.execute("SELECT partida FROM partidas WHERE falas > 0")}
    finally:
        con.close()
    grupos = {}
    for r in reports:
        g = grupos.setdefault((r["semana"], r["id_gc"], r["partida"]), {"semana": r["semana"], "id_gc": r["id_gc"], "nick": r["nick"],
                                                                         "partida": r["partida"], "mapa": r["mapa"], "linhas": []})
        g["linhas"].append(r)
    casos = []
    for chave, g in grupos.items():
        v = vered.get(chave)
        f = finais.get((g["semana"], g["id_gc"]))
        rounds = sorted({x for x in (_rodada(l["round"]) for l in g["linhas"]) if x is not None})
        casos.append({
            "semana": g["semana"], "partida": g["partida"], "mapa": g["mapa"], "id_gc": g["id_gc"], "nick": g["nick"],
            "decisao": (v["decisao"] if v else "") or "", "texto": (v["texto"] if v else "") or "",
            "provas": _provas(v["prova"] if v else ""), "quando": (v["quando"] if v else "") or "",
            "decisao_final": (f["decisao"] if f else "") or "",
            "motivos": sorted({"Toxicidade" if re.search("toxi", l["motivo"] or "", re.I) else "Antijogo" for l in g["linhas"]}),
            "rounds": rounds, "n_reports": len(g["linhas"]),
            "reportado_por": sorted({l["nick_reporter"] for l in g["linhas"] if l["nick_reporter"]}),
            "_reporters": {l["id_reporter"] for l in g["linhas"] if l["id_reporter"]},
            "pronta": g["partida"] in prontas})
    casos.reverse()
    return casos


def _publico(caso):
    return {k: v for k, v in caso.items() if not k.startswith("_")}


def buscar(q, banco=None, limite=LIMITE_BUSCA):
    """Procura por ID da partida, nick ou ID GC, em todas as semanas (como a caixa do historico.html)."""
    q = _norm(q).strip()
    casos = _casos(banco)
    por_partida = [c for c in casos if q in c["partida"]] if q.isdigit() else []
    pessoas = {}
    for c in casos:
        if q in _norm(c["nick"]) or (q.isdigit() and q in c["id_gc"]):
            p = pessoas.setdefault(c["id_gc"], {"id_gc": c["id_gc"], "nick": c["nick"], "outros_nicks": [], "n_casos": 0})
            p["n_casos"] += 1
            if c["nick"] != p["nick"] and c["nick"] not in p["outros_nicks"]:
                p["outros_nicks"].append(c["nick"])
    return {"pessoas": list(pessoas.values())[:limite], "partidas": [_publico(c) for c in por_partida[:limite]],
            "truncado": len(pessoas) > limite or len(por_partida) > limite}


def _eh_cartao(d):
    return bool(re.search(r"cart", d or "", re.I))


def _eh_ban(d):
    return bool(re.search(r"\bban", d or "", re.I))


def perfil(id_gc, banco=None):
    """Ficha do jogador: números e todos os casos por semana (como `perfil()` do historico.html). None se não há caso."""
    casos = [c for c in _casos(banco) if c["id_gc"] == str(id_gc)]
    if not casos:
        return None
    decisoes = [c["decisao"] for c in casos]
    nicks = list(dict.fromkeys(c["nick"] for c in casos))
    return {"id_gc": str(id_gc), "nick": nicks[0], "outros_nicks": nicks[1:],
            "numeros": {"reports": sum(c["n_reports"] for c in casos), "pessoas_reportaram": len(set().union(*(c["_reporters"] for c in casos))),
                        "partidas": len(casos), "semanas": len({c["semana"] for c in casos}),
                        "cartoes": sum(_eh_cartao(d) for d in decisoes), "bans": sum(_eh_ban(d) for d in decisoes),
                        "sem_veredito": sum(not d for d in decisoes)},
            "casos": [_publico(c) for c in casos]}


def semanas(banco=None):
    """Uma linha por semana, da mais nova para a mais antiga: quantos jogadores e partidas, e quantos já têm veredito."""
    saida = {}
    for c in reversed(_casos(banco)):          # da mais antiga para a nova, para a ordem de chegada ficar certa
        s = saida.setdefault(c["semana"], {"semana": c["semana"], "casos": 0, "jogadores": set(), "com_veredito": 0})
        s["casos"] += 1
        s["jogadores"].add(c["id_gc"])
        s["com_veredito"] += bool(c["decisao"])
    lista = [{**s, "jogadores": len(s["jogadores"])} for s in saida.values()]
    lista.reverse()
    return lista


def resumo(banco=None):
    casos = _casos(banco)
    con = _abrir(banco)
    try:
        ultima = con.execute("SELECT valor FROM meta WHERE chave='ultima_importacao'").fetchone()
    finally:
        con.close()
    return {"jogadores": len({c["id_gc"] for c in casos}), "partidas": len({c["partida"] for c in casos}), "casos": len(casos),
            "sem_veredito": sum(not c["decisao"] for c in casos), "importado_em": ultima[0] if ultima else ""}


def quadro(tipo, ident=None, banco=None):
    """Quadro do time (quem extraiu, gerou e analisou). `tipo`: "partida" ou "semana". Sem `ident`, todos do tipo."""
    sql = "SELECT tipo, ident, pessoa, fonte, estado, semana, quando, analisados, vereditos FROM quadro WHERE tipo=?"
    args = [tipo]
    if ident is not None:
        sql += " AND ident=?"
        args.append(str(ident))
    con = _abrir(banco)
    try:
        linhas = [dict(r) for r in con.execute(sql + " ORDER BY ident, pessoa, fonte", args)]
    finally:
        con.close()
    import json
    for l in linhas:
        try:
            analisados = json.loads(l.pop("analisados") or "[]")
            vered = json.loads(l.pop("vereditos") or "{}")
        except ValueError:
            analisados, vered = [], {}
        l["n_analisados"] = len(analisados)
        # só a decisão e a hora de cada jogador analisado (o texto do veredito fica na rota `jogador`/`partida`)
        l["decisoes"] = {str(gc): {"decisao": (v or {}).get("decisao", ""), "quando": (v or {}).get("quando", "")}
                         for gc, v in vered.items() if isinstance(v, dict)}
    return linhas
