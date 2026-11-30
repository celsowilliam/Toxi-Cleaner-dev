"""Replay GC pelo app: estado da fila e as escritas SÓ NESTE PC, feitas pelo próprio Replay (ver motor.py). Contrato: LEIAME.md.

`veredito` também publica no quadro do time (comportamento do Replay). `ROTAS_LOCAIS` não punem, não gravam na planilha, não mandam ao Drive e não apagam demo nem comparação. O pedido é conferido
campo a campo; campo a mais é 400. A resposta não traz Steam, nick, caminho nem o registro (log) da geração.
"""
import re

from app_unico.contrato import ErroDeRota
from app_unico.secoes.smurf_voz import api as smurf_voz

from . import motor

RE_PARTIDA = re.compile(r"[0-9]{5,12}")
RE_JOGADOR = re.compile(r"[0-9]{1,12}")
RE_SEMANA = re.compile(r"Semana [0-9]{1,3}(?:_[0-9]{1,2})?")
RE_ITEM = re.compile(r"[0-9]{5,12}|voz_[0-9a-f]{8}|Semana [0-9]{1,3}(?:_[0-9]{1,2})?")
RE_PERFIL = re.compile(r"#?[0-9]{3,12}|(?:https://)?(?:[a-z]+\.)?gamersclub\.com\.br/(?:player|admins/membros/view)/[0-9]{3,12}/?")
MAX_IDS = 100
MAX_JOGADORES = 4


def _campos(params, obrigatorios, opcionais=()):
    if not isinstance(params, dict):
        raise ErroDeRota(400, "pedido_invalido")
    if set(params) - set(obrigatorios) - set(opcionais):
        raise ErroDeRota(400, "campo_nao_aceito")
    if set(obrigatorios) - set(params):
        raise ErroDeRota(400, "campo_faltando")
    return params


def _texto(valor, regra, codigo):
    if not (isinstance(valor, str) and regra.fullmatch(valor)):
        raise ErroDeRota(400, codigo)
    return valor


def _livre(valor, limite, codigo="texto_invalido"):
    if not isinstance(valor, str) or len(valor) > limite:
        raise ErroDeRota(400, codigo)
    return valor.strip()


def _lista(valor, codigo="partidas_invalidas", vazia=False):
    if not isinstance(valor, list) or len(valor) > MAX_IDS or not (valor or vazia):
        raise ErroDeRota(400, codigo)
    return list(dict.fromkeys(_texto(v, RE_PARTIDA, codigo) for v in valor))


def _um_de(valor, opcoes, codigo):
    if not isinstance(valor, str) or valor not in opcoes:
        raise ErroDeRota(400, codigo)
    return valor


def _ok(**mais):
    return {"ok": True, **mais}


# ---------------------------------------------------------------- leitura
def _texto_seguro(valor):
    """Etapa, aviso e erro do Replay podem trazer caminho ou endereço: aí vai um texto fixo."""
    texto = str(valor or "")
    if len(texto) > 160 or re.search(r"[\\/]|https?:|\.dem\b|\.mp3\b|[0-9]{15,}", texto):
        return "Veja o registro no Replay GC."
    return texto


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
               prontas={str(b.get("id")): {"com_falas": bool(b.get("falas"))} for b in e["biblioteca"]},
               limpas=[str(i) for i in e.get("limpas", [])], disco=e.get("disco", {}))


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


# ---------------------------------------------------------------- Vozes do Smurf (C3)
def rota_smurf_nova(params):
    """O que o staff digita no formulário (2 a 4 perfis). Devolve só o número da comparação: o resto vem de smurf_voz/estado."""
    p = _campos(params, ("perfis",))
    perfis = p["perfis"]
    if not isinstance(perfis, list) or not 2 <= len(perfis) <= MAX_JOGADORES:
        raise ErroDeRota(400, "perfis_invalidos")
    corpo = []
    for e in perfis:
        _campos(e, ("perfil",), ("partidas",))
        corpo.append({"gc": _texto(_livre(e["perfil"], 120, "perfil_invalido"), RE_PERFIL, "perfil_invalido"),
                      "partidas": _livre(e.get("partidas", ""), 300, "partidas_invalidas")})
    if len({re.findall(r"[0-9]+", e["gc"])[-1] for e in corpo}) != len(corpo):
        raise ErroDeRota(400, "perfis_repetidos")
    ident = str(motor.mandar("smurf_nova", {"perfis": corpo}).get("id", ""))
    if not re.fullmatch(r"smurf_[0-9a-f]{8}", ident):
        raise ErroDeRota(502, "replay_falhou")
    return _ok(comparacao=ident)


def _smurf(params, rota, letra=None, partida=False):
    """`letra`: None (não aceita), "obrigatoria" ou "opcional". A tela manda a LETRA; o ID da GC sai daqui, da comparação."""
    obrigatorios = ["comparacao"] + (["letra"] if letra == "obrigatoria" else []) + (["partida"] if partida else [])
    p = _campos(params, obrigatorios, (("letra",) if letra == "opcional" else ()) + (("da_ficha",) if letra else ()))
    backend = smurf_voz._backend()
    ident = smurf_voz._cmp(p, backend)
    corpo = {"id": ident}
    if "letra" in p:
        dados = smurf_voz._ler(backend, ident)
        corpo["gc"] = smurf_voz._gc_da_letra(backend, ident, p["letra"], dados, p)
    if partida:
        corpo["lobby"] = _texto(p["partida"], RE_PARTIDA, "partida_invalida")
    motor.mandar(rota, corpo)
    return _ok()


def rota_smurf_mais(params):
    return _smurf(params, "smurf_mais", letra="opcional")


def rota_smurf_refazer(params):
    return _smurf(params, "smurf_refazer", letra="obrigatoria", partida=True)


def rota_smurf_reler(params):
    return _smurf(params, "smurf_reler", letra="obrigatoria")


def rota_smurf_parar(params):
    return _smurf(params, "smurf_parar")


def rota_smurf_pasta(params):
    return _smurf(params, "smurf_pasta")


ROTAS_LER = {"estado": rota_estado}
ROTAS_LOCAIS = {"gerar": rota_gerar, "preparar": rota_preparar, "extrair": rota_extrair, "veredito": rota_veredito,
                "final": rota_final, "parar": rota_parar, "cancelar": rota_cancelar, "pausa": rota_pausa, "frente": rota_frente,
                "abrir_replay": rota_abrir_replay, "mostrar_demo": rota_mostrar_demo, "smurf_nova": rota_smurf_nova,
                "smurf_mais": rota_smurf_mais, "smurf_refazer": rota_smurf_refazer, "smurf_reler": rota_smurf_reler,
                "smurf_parar": rota_smurf_parar, "smurf_pasta": rota_smurf_pasta}
