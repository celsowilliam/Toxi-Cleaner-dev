"""Vozes do Smurf (C3): a aba `/smurf` do Replay, de 2 a 4 perfis. A tela vê letras (A a D); o ID da GC fica no Python."""
import re

from app_unico.contrato import ErroDeRota

from . import audios, motor
from .campos import RE_PARTIDA, campos, limpo, livre, ok, texto, texto_seguro

RE_COMPARACAO = re.compile(r"smurf_[0-9a-f]{8}")
RE_PERFIL = re.compile(r"#?[0-9]{3,12}|(?:https://)?(?:[a-z]+\.)?gamersclub\.com\.br/(?:player|admins/membros/view)/[0-9]{3,12}/?")
LETRAS = "ABCD"
MAX_JOGADORES = 4
VALIDADE_S = 2 * 3600
# o que o Replay mede por partida (comparação de jogo e coincidências); nada além disto sai
JOGO = ("mira", "kit", "faca", "ping", "kills", "mortes", "hs", "adr", "precisao", "arma", "awp", "rounds")


def _comparacoes():
    return [d for d in motor.ler("smurf").get("comparacoes", []) if RE_COMPARACAO.fullmatch(str(d.get("id", "")))]


def _comparacao(ident):
    texto(ident, RE_COMPARACAO, "comparacao_invalida")
    achada = next((d for d in _comparacoes() if d["id"] == ident), None)
    if achada is None:
        raise ErroDeRota(404, "comparacao_inexistente")
    return achada


def _gc(dados, letra):
    perfis = dados.get("perfis", [])[:MAX_JOGADORES]
    if not (isinstance(letra, str) and len(letra) == 1 and letra in LETRAS[:len(perfis)]):
        raise ErroDeRota(404, "letra_inexistente")
    return str(perfis[LETRAS.index(letra)]["gc"])


def _partida(x):
    jogo = x.get("jogo") if isinstance(x.get("jogo"), dict) else None
    return {"partida": str(x.get("lobby", "")), "data": limpo(x.get("data")), "mapa": limpo(x.get("mapa")),
            "estado": str(x.get("estado", "")), "msg": texto_seguro(x.get("msg")), "segundos": x.get("segundos", 0),
            "jogo": {k: jogo[k] for k in JOGO if k in jogo} if jogo else None}


def _visao(d):
    return {"id": d["id"], "quando": str(d.get("quando", "")), "rodando": bool(d.get("rodando")),
            "perfis": [{"letra": LETRAS[i], "nick": limpo(p.get("nick")), "estado": str(p.get("estado", "")),
                        "msg": texto_seguro(p.get("msg")), "tem_audio": bool(p.get("audio")),
                        "partidas": [_partida(x) for x in p.get("partidas", [])]}
                       for i, p in enumerate(d.get("perfis", [])[:MAX_JOGADORES])]}


def rota_estado(params):
    p = campos(params, (), ("comparacao",))
    if "comparacao" in p:
        return ok(comparacao=_visao(_comparacao(p["comparacao"])))
    return ok(comparacoes=[_visao(d) for d in _comparacoes()], validade_s=VALIDADE_S, max_jogadores=MAX_JOGADORES)


def rota_audio(params):
    p = campos(params, ("comparacao", "letra", "nome"))
    nome = p["nome"]
    if nome != "perfil":
        texto(nome, RE_PARTIDA, "audio_invalido")
    d = _comparacao(p["comparacao"])
    return audios.entregar("smurf", (d["id"], _gc(d, p["letra"]), nome), d["id"])


def rota_nova(params):
    """O que o staff digita no formulário (2 a 4 perfis). Devolve só o número da comparação."""
    p = campos(params, ("perfis",))
    perfis = p["perfis"]
    if not isinstance(perfis, list) or not 2 <= len(perfis) <= MAX_JOGADORES:
        raise ErroDeRota(400, "perfis_invalidos")
    corpo = []
    for e in perfis:
        campos(e, ("perfil",), ("partidas",))
        corpo.append({"gc": texto(livre(e["perfil"], 120, "perfil_invalido"), RE_PERFIL, "perfil_invalido"),
                      "partidas": livre(e.get("partidas", ""), 300, "partidas_invalidas")})
    if len({re.findall(r"[0-9]+", e["gc"])[-1] for e in corpo}) != len(corpo):
        raise ErroDeRota(400, "perfis_repetidos")
    ident = str(motor.mandar("smurf_nova", {"perfis": corpo}).get("id", ""))
    if not RE_COMPARACAO.fullmatch(ident):
        raise ErroDeRota(502, "replay_falhou")
    return ok(comparacao=ident)


def _mandar(params, rota, letra=None, partida=False):
    """`letra`: None (não aceita), "obrigatoria" ou "opcional"."""
    obrigatorios = ["comparacao"] + (["letra"] if letra == "obrigatoria" else []) + (["partida"] if partida else [])
    p = campos(params, obrigatorios, ("letra",) if letra == "opcional" else ())
    d = _comparacao(p["comparacao"])
    corpo = {"id": d["id"]}
    if "letra" in p:
        corpo["gc"] = _gc(d, p["letra"])
    if partida:
        corpo["lobby"] = texto(p["partida"], RE_PARTIDA, "partida_invalida")
    motor.mandar(rota, corpo)
    return ok()


def rota_mais(params):
    return _mandar(params, "smurf_mais", letra="opcional")


def rota_refazer(params):
    return _mandar(params, "smurf_refazer", letra="obrigatoria", partida=True)


def rota_reler(params):
    return _mandar(params, "smurf_reler", letra="obrigatoria")


def rota_parar(params):
    return _mandar(params, "smurf_parar")


def rota_pasta(params):
    return _mandar(params, "smurf_pasta")


ROTAS_LER = {"smurf_estado": rota_estado, "smurf_audio": rota_audio}
ROTAS_LOCAIS = {"smurf_nova": rota_nova, "smurf_mais": rota_mais, "smurf_refazer": rota_refazer, "smurf_reler": rota_reler,
                "smurf_parar": rota_parar, "smurf_pasta": rota_pasta}
