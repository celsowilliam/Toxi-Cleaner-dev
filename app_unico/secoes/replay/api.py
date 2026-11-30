"""Replay GC pelo app: estado da fila e as escritas SÓ NESTE PC, feitas pelo próprio Replay (ver motor.py). Contrato: LEIAME.md.

`veredito` também publica no quadro do time (comportamento do Replay). `ROTAS_LOCAIS` não punem, não gravam na planilha, não mandam ao Drive e não apagam demo nem comparação. O pedido é conferido
campo a campo; campo a mais é 400. A resposta não traz Steam, nick, caminho nem o registro (log) da geração.
"""
import re

from app_unico.contrato import ErroDeRota

from . import arquivos, audios, escritas, links, motor, smurf, voz
from .campos import (RE_JOGADOR, RE_PARTIDA, RE_SEMANA, campos as _campos, livre as _livre, ok as _ok, texto as _texto,
                     texto_seguro as _texto_seguro, um_de as _um_de)

RE_ITEM = re.compile(r"[0-9]{5,12}|voz_[0-9a-f]{8}|Semana [0-9]{1,3}(?:_[0-9]{1,2})?")
MAX_IDS = 100


def _lista(valor, codigo="partidas_invalidas", vazia=False):
    if not isinstance(valor, list) or len(valor) > MAX_IDS or not (valor or vazia):
        raise ErroDeRota(400, codigo)
    return list(dict.fromkeys(_texto(v, RE_PARTIDA, codigo) for v in valor))


# ---------------------------------------------------------------- leitura
def _item(x):
    ident = str(x.get("id", ""))
    return {"id": ident if RE_ITEM.fullmatch(ident) else "", "tipo": str(x.get("tipo") or "partida")}


def _andamento(x):
    return {**_item(x), "etapa": _texto_seguro(x.get("etapa")), "pct": x.get("pct", 0), "pronto": bool(x.get("pronto")),
            "fim": bool(x.get("fim")), "erro": _texto_seguro(x["erro"]) if x.get("erro") else None,
            "aviso": _texto_seguro(x["aviso"]) if x.get("aviso") else None}


def rota_estado(params):
    _campos(params, ())
    e = motor.estado()
    return _ok(versao=str(e.get("versao", "")), pausada=bool(e.get("pausada")),
               atual=_andamento(e["atual"]) if e.get("atual") else None,
               fila=[_item(x) for x in e["fila"]], feitas=[_andamento(x) for x in e.get("feitas", [])],
               prontas={str(b.get("id")): {"com_falas": bool(b.get("falas")), "sem_log": bool(b.get("sem_log"))}
                        for b in e["biblioteca"]},
               limpas=[str(i) for i in e.get("limpas", [])], disco=e.get("disco", {}))


def rota_quadro(params):
    """O nome desta pessoa no quadro do time. Gravar é pelo `rascunho` (`acao: "nome"`), porque publica no Drive."""
    _campos(params, ())
    t = motor.estado().get("time") or {}
    perfil = t.get("perfil") or {}
    return _ok(nome=_livre(str(perfil.get("nome", ""))[:40], 40), nick=_livre(str(perfil.get("nick", ""))[:40], 40),
               conectado=bool(t.get("conectado")))


# ---------------------------------------------------------------- partidas e semanas (E1, E2)
def rota_gerar(params):
    p = _campos(params, ("partidas",), ("alvo", "transcrever"))
    alvo = _texto(p["alvo"], RE_JOGADOR, "alvo_invalido") if p.get("alvo") else ""
    modelo = "nenhum" if p.get("transcrever") is False else "large-v3-turbo"
    motor.mandar("gerar", {"ids": " ".join(_lista(p["partidas"])), "alvo": alvo, "modelo": modelo, "abrir": False})
    return _ok()


def rota_preparar(params):
    p = _campos(params, ("semana",), ("partidas", "modo"))
    modo = _um_de(p.get("modo", "inteira"), ("inteira", "trecho"), "modo_invalido")
    corpo = {"semana": _texto(p["semana"], RE_SEMANA, "semana_invalida"), "modo": modo}
    if p.get("partidas") is not None:
        corpo["ids"] = _lista(p["partidas"])
    r = motor.mandar("preparar", corpo)
    return _ok(novas=int(r.get("novas", 0)), buscar_links=int(r.get("buscar_links", 0)))


def rota_extrair(params):
    p = _campos(params, ("semana",), ("dias", "limite"))
    corpo = {"semana": _texto(p["semana"], RE_SEMANA, "semana_invalida")}
    for campo, maximo in (("dias", 60), ("limite", 50)):
        if p.get(campo) is not None:
            if type(p[campo]) is not int or not 1 <= p[campo] <= maximo:
                raise ErroDeRota(400, campo + "_invalido")
            corpo[campo] = p[campo]
    motor.mandar("extrair", corpo)
    return _ok()


def _alvo_do_veredito(p):
    return {"semana": _texto(p["semana"], RE_SEMANA, "semana_invalida"),
            "jogador": _texto(p["jogador"], RE_JOGADOR, "jogador_invalido"),
            "decisao": _livre(p["decisao"], 120, "decisao_invalida"), "texto": _livre(p.get("texto", ""), 6000)}


def rota_veredito(params):
    p = _campos(params, ("semana", "jogador", "partida", "decisao"), ("texto", "prova"))
    prova = _livre(p.get("prova", ""), 500, "prova_invalida")
    if prova and not prova.startswith("https://"):
        raise ErroDeRota(400, "prova_invalida")
    motor.mandar("veredito", {**_alvo_do_veredito(p), "prova": prova,
                              "partida": _texto(p["partida"], RE_PARTIDA, "partida_invalida")})
    return _ok()


def rota_final(params):
    p = _campos(params, ("semana", "jogador", "decisao"), ("partidas", "texto", "obs"))
    motor.mandar("final", {**_alvo_do_veredito(p), "obs": _livre(p.get("obs", ""), 20000),
                           "partidas": _lista(p.get("partidas", []), vazia=True)})
    return _ok()


# ---------------------------------------------------------------- fila
def rota_parar(params):
    p = _campos(params, ("alcance",))
    motor.mandar("parar", {"alcance": _um_de(p["alcance"], ("atual", "fila"), "alcance_invalido")})
    return _ok()


def _uma_partida(params, rota):
    p = _campos(params, ("partida",))
    motor.mandar(rota, {"id": _texto(p["partida"], RE_PARTIDA, "partida_invalida")})
    return _ok()


def rota_cancelar(params):
    return _uma_partida(params, "cancelar")


def rota_abrir_replay(params):
    return _uma_partida(params, "abrir")


def rota_mostrar_demo(params):
    return _uma_partida(params, "pasta")


def rota_pausa(params):
    p = _campos(params, ("pausar",))
    if type(p["pausar"]) is not bool:
        raise ErroDeRota(400, "pausa_invalida")
    motor.mandar("pausa", {"pausar": p["pausar"]})
    return _ok()


def rota_frente(params):
    p = _campos(params, ("partidas",))
    return _ok(movidas=int(motor.mandar("frente", {"ids": _lista(p["partidas"])}).get("movidas", 0)))


ROTAS_LER = {"estado": rota_estado, "quadro": rota_quadro, **voz.ROTAS_LER, **smurf.ROTAS_LER, **arquivos.ROTAS_LER,
             **escritas.ROTAS_LER}
ROTAS_LOCAIS = {"gerar": rota_gerar, "preparar": rota_preparar, "extrair": rota_extrair, "veredito": rota_veredito,
                "final": rota_final, "parar": rota_parar, "cancelar": rota_cancelar, "pausa": rota_pausa, "frente": rota_frente,
                "abrir_replay": rota_abrir_replay, "mostrar_demo": rota_mostrar_demo, **voz.ROTAS_LOCAIS, **smurf.ROTAS_LOCAIS,
                **arquivos.ROTAS_LOCAIS, **links.ROTAS_LOCAIS}


def definir_indice(indice):
    """Gancho do servidor: os áudios copiados do Replay saem pela rota de arquivos (regra B)."""
    audios.definir_indice(indice)
