"""Reports > Semana (passo 6), SÓ LEITURA, ao vivo sobre os dados do Replay GC. JSON combinado com o Front: LEIAME.md.

`ROTAS_AGIR` fica vazio de propósito: Extrair, Extrair o resto, preparar, gravar na planilha, veredito e finalizar continuam no
Replay clássico (a planilha só troca depois do roteiro manual). Não há rota que grave, abra navegador ou chame algo de fora.

Erro de leitura é sempre erro (4xx/5xx com código), nunca lista vazia. Log só com código e tipo do erro. Nick e ID da GC vão
na resposta porque a tela mostra os dois; Steam64, IP e caminho de arquivo não saem.
"""
import logging
import re

from app_unico.contrato import ErroDeRota

from . import adaptador

log = logging.getLogger("app_unico.reports_semana")

RE_SEMANA = re.compile(r"[\w .\-]{1,40}")
RE_ID = re.compile(r"\d{1,12}")
RE_STEAM = re.compile(r"(?<!\d)7656119\d{10}(?!\d)")
RE_IP = re.compile(r"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?::\d{1,5})?(?![\d.])")
RE_URL = re.compile(r"^https?://", re.I)


def _dict(params):
    if not isinstance(params, dict):
        raise ErroDeRota(400, "pedido_invalido")
    return params


def _seguro(funcao):
    """Traduz os erros de leitura para códigos curtos. Nunca repassa a mensagem da exceção (pode trazer nick ou caminho)."""
    try:
        return funcao()
    except ErroDeRota:
        raise
    except adaptador.ReplayAusente:
        raise ErroDeRota(503, "replay_ausente") from None
    except adaptador.SemPlanilha:
        raise ErroDeRota(404, "sem_planilha") from None
    except adaptador.Ilegivel as e:
        log.warning("leitura falhou (%s)", e.codigo)
        raise ErroDeRota(503, e.codigo) from None
    except Exception as e:                                  # E2: só o tipo
        log.warning("dados do Replay não montaram (%s)", type(e).__name__)
        raise ErroDeRota(503, "dados_ilegiveis") from None


def _semana(params):
    nome = _dict(params).get("semana")
    if not isinstance(nome, str) or not RE_SEMANA.fullmatch(nome):
        raise ErroDeRota(400, "semana_invalida")
    return nome


def _uma_semana(nome):
    achada = next((s for s in adaptador.dados_report()["semanas"] if s["nome"] == nome), None)
    if achada is None:
        raise ErroDeRota(404, "semana_nao_encontrada")
    return achada


def _provas(texto):
    return [u for u in str(texto or "").split() if RE_URL.match(u)]          # só http(s): nunca javascript: nem data:


def _txt(valor):
    return "" if valor is None else str(valor)


def _sem_veredito(jogador):
    return 0 if jogador["banido"] else sum(not p["veredito"] for p in jogador["partidas"])


# ---------------------------------------------------------------- semanas
def rota_semanas(params):
    _dict(params)

    def montar():
        lista = []
        for s in adaptador.dados_report()["semanas"]:
            js = s["jogadores"]
            lista.append({"nome": s["nome"], "situacao": adaptador.situacao_da_semana(s["nome"]), "jogadores": len(js),
                          "partidas": len({p["id"] for j in js for p in j["partidas"]}),
                          "reports": sum(j["total"] for j in js), "sem_veredito": sum(_sem_veredito(j) for j in js),
                          "ignorados": s["ignorados"]})
        return {"ok": True, "semanas": lista, "somente_leitura": True, "notas_externas": False}

    return _seguro(montar)


# ---------------------------------------------------------------- linhas (jogadores, partidas e reports)
def _partida(p, estados):
    estado = estados.get(p["id"]) or estados.setdefault(p["id"], adaptador.estado_da_partida(p["id"]))
    v = p["veredito"]
    return {"id": p["id"], "mapa": p["mapa"], "lobby": p.get("lobby", ""), "reporters": p["reporters"],
            "tem_demo_link": bool(p["demo"]), "demo_no_pc": bool(p["no_pc"]), **estado,
            "tem_veredito": bool(v), "decisao": _txt((v or {}).get("decisao")),
            "reports": [{"por": r["por"], "id_reporter": r["gc_por"], "motivo": r["motivo"], "round": r["round"], "hora": r["hora"]}
                        for r in p["reports"]]}


def rota_linhas(params):
    nome = _semana(params)

    def montar():
        s, estados = _uma_semana(nome), {}
        jogadores = [{"id_gc": j["id"], "nick": j["nick"], "num": j["num"], "banido": j["banido"], "finalizado": bool(j["final"]),
                      "decisao_final": _txt((j["final"] or {}).get("decisao")), "total": j["total"], "reporters": j["reporters"],
                      "toxi": j["toxi"], "anti": j["anti"], "sem_veredito": _sem_veredito(j),
                      "partidas": [_partida(p, estados) for p in j["partidas"]]} for j in s["jogadores"]]
        return {"ok": True, "semana": nome, "situacao": adaptador.situacao_da_semana(nome), "ignorados": s["ignorados"],
                "jogadores": jogadores}

    return _seguro(montar)


# ---------------------------------------------------------------- vereditos, rascunhos e fechamentos
def rota_vereditos(params):
    nome = _semana(params)

    def montar():
        vereditos, rascunhos, finais = [], {}, []
        for j in _uma_semana(nome)["jogadores"]:
            f = j["final"]
            if f:
                ids = f.get("partidas") if isinstance(f.get("partidas"), list) else []
                finais.append({"id_gc": j["id"], "decisao": _txt(f.get("decisao")), "partidas": [str(x) for x in ids],
                               "texto": _txt(f.get("texto")), "obs": _txt(f.get("obs")), "quando": _txt(f.get("quando"))})
            for p in j["partidas"]:
                v = p["veredito"]
                if v:
                    vereditos.append({"id_gc": j["id"], "partida": p["id"], "decisao": _txt(v.get("decisao")),
                                      "texto": _txt(v.get("texto")), "provas": _provas(v.get("prova")), "quando": _txt(v.get("quando"))})
                # o do próprio reportado e os de quem mais jogou a partida ("Também nesta partida"), sem repetir
                for r in ([p["rascunho"]] if p["rascunho"] else []) + p["outros"]:
                    gc = _txt(r.get("gc"))
                    rascunhos[(p["id"], gc)] = {"partida": p["id"], "id_gc": gc, "nome": _txt(r.get("nome")),
                                                "texto": _txt(r.get("texto")), "provas": _provas(r.get("prova"))}
        return {"ok": True, "semana": nome, "vereditos": vereditos, "rascunhos": [rascunhos[k] for k in sorted(rascunhos)],
                "finais": finais}

    return _seguro(montar)


# ---------------------------------------------------------------- resumo de partida limpa
def _limpa(valor):
    """Texto livre (fala, chat, nick): sem Steam64 e sem IP."""
    return RE_IP.sub("<ip>", RE_STEAM.sub("<steam>", _txt(valor)))


def _numero(valor):
    return valor if isinstance(valor, (int, float)) and not isinstance(valor, bool) else 0


def _visao_resumo(d):
    """Só o que a janela "Ver resumo" mostra. Jogadores viram J1, J2... (o Steam64 não sai)."""
    jogadores = d["jogadores"]
    if not isinstance(jogadores, dict):
        raise ValueError("formato")
    rotulo = {sid: f"J{n}" for n, sid in enumerate(jogadores, 1)}
    ordem = d.get("ordem") or []

    def da_ordem(i):
        return rotulo.get(ordem[i], "") if isinstance(i, int) and 0 <= i < len(ordem) else ""

    falas = d.get("falas") or {}
    return {
        "mapa": _limpa(d.get("mapa")), "limpo_em": _limpa(d.get("limpo_em")),
        "reports": [{k: _limpa(r.get(k)) for k in ("por", "gc_por", "reportado", "gc", "motivo", "round", "data")} for r in d.get("reports") or []],
        "jogadores": [{"j": rotulo[sid], "nome": _limpa(j.get("nome")), "id_gc": _limpa(j.get("gc"))} for sid, j in jogadores.items()],
        "falas": [{"j": rotulo[sid], "linhas": [{"ini": _numero(f.get("ini")), "fim": _numero(f.get("fim")), "texto": _limpa(f.get("texto"))}
                                                 for f in falas[sid]]} for sid in rotulo if falas.get(sid)],
        "chat": [{"tick": _numero(c.get("tick")), "j": rotulo.get(c.get("sid"), ""), "nome": _limpa(c.get("nome")),
                  "time": bool(c.get("time")), "texto": _limpa(c.get("texto"))} for c in d.get("chat") or []],
        "tks": [{"tick": _numero(m.get("tick")), "autor": da_ordem(m.get("a")), "vitima": da_ordem(m.get("v")), "arma": _limpa(m.get("arma"))}
                for m in d.get("mortes") or [] if m.get("tk")],
        "saidas": [{"tick": _numero(x.get("tick")), "j": rotulo.get(x.get("sid"), ""), "motivo": _limpa(x.get("motivo") or "saiu")}
                   for x in d.get("saidas") or [] if x.get("tipo") == "saiu"],
    }


def rota_resumo(params):
    ident = str(_dict(params).get("partida", ""))
    if not RE_ID.fullmatch(ident):
        raise ErroDeRota(400, "partida_invalida")

    def montar():
        dados = adaptador.resumo_da_partida(ident)
        if dados is None:
            raise ErroDeRota(404, "sem_resumo")
        try:
            visao = _visao_resumo(dados)
        except (KeyError, TypeError, ValueError, AttributeError):
            raise ErroDeRota(503, "resumo_ilegivel") from None
        return {"ok": True, "partida": ident, **visao}

    return _seguro(montar)


ROTAS_LER = {"semanas": rota_semanas, "linhas": rota_linhas, "vereditos": rota_vereditos, "resumo": rota_resumo}
ROTAS_AGIR = {}
