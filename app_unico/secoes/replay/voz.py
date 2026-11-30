"""Abas Voz e Chat. A tela escolhe por posição (`i`) e o valor que ela viu; o texto, o nick e o Steam saem daqui, do Replay.

Nenhum pedido leva o campo `drive`: a prova fica só neste PC.
"""
import hashlib
import html
import re
import unicodedata

from app_unico.contrato import ErroDeRota

from . import audios, motor
from .campos import RE_ITEM_VOZ, RE_JOGADOR, RE_PARTIDA, campos, limpo, ok, texto, texto_seguro, um_de

RE_REF = re.compile(r"[0-9a-f]{12}")
RE_TITULO = re.compile(r'[^\\/:*?"<>|\x00-\x1f]{1,120}')
MAX_MARCADAS = 500


def _ref(base, sid):
    """Nome opaco do jogador dentro da partida ou da demo: o Steam não vai para a tela."""
    return hashlib.sha256(f"{base}|{sid}".encode()).hexdigest()[:12]


def _jogador(lista, base, ref):
    texto(ref, RE_REF, "jogador_invalido")
    achado = next((j for j in lista if _ref(base, j.get("sid")) == ref), None)
    if achado is None:
        raise ErroDeRota(404, "jogador_inexistente")
    return achado


def _id_gc(valor):
    valor = str(valor or "")
    return valor if RE_JOGADOR.fullmatch(valor) else ""


def _frases(falas):
    return [{"i": i, "ini": f.get("ini"), "fim": f.get("fim"), "texto": limpo(f.get("texto"))} for i, f in enumerate(falas or [])]


def _marcadas(valor, lista, chave):
    """`[{"i": n, chave: valor visto}]` -> itens do Replay. Se o que está lá mudou desde a tela, para."""
    if not isinstance(valor, list) or not 1 <= len(valor) <= MAX_MARCADAS:
        raise ErroDeRota(400, "selecao_invalida")
    saida = {}
    for m in valor:
        campos(m, ("i", chave))
        i = m["i"]
        if type(i) is not int or i < 0:
            raise ErroDeRota(400, "selecao_invalida")
        if i >= len(lista) or lista[i].get(chave) != m[chave]:
            raise ErroDeRota(409, "tela_desatualizada")
        saida[i] = lista[i]
    return [saida[i] for i in sorted(saida)]


def _partida_de_voz(partida):
    return motor.ler("voz_partida", partida).get("jogadores", [])


# ---------------------------------------------------------------- leitura
def rota_vozes(params):
    campos(params, ())
    r = motor.ler("vozes")
    return ok(vozes=[{"item": str(v.get("id", "")), "nome": limpo(v.get("nome")), "partida": _id_gc(v.get("partida")),
                      "quando": str(v.get("quando", "")), "demo": v.get("tipo") == "demo", "pronta": bool(v.get("pronta")),
                      "quantos": v.get("n", 0)}
                     for v in r.get("vozes", []) if RE_ITEM_VOZ.fullmatch(str(v.get("id", "")))])


def rota_voz_item(params):
    p = campos(params, ("item",))
    item = texto(p["item"], RE_ITEM_VOZ, "item_invalido")
    d = motor.ler("voz_item", item)
    jogadores = d.get("jogadores")
    return ok(item=item, nome=limpo(d.get("nome")), demo=d.get("tipo") == "demo",
              frases=None if d.get("falas") is None else _frases(d["falas"]),
              jogadores=None if jogadores is None else [{"ref": _ref(item, j.get("sid")), "nome": limpo(j.get("nome")),
                                                         "segundos": j.get("segundos", 0)} for j in jogadores])


def rota_voz_partida(params):
    p = campos(params, ("partida",))
    partida = texto(p["partida"], RE_PARTIDA, "partida_invalida")
    return ok(partida=partida, jogadores=[
        {"ref": _ref(partida, j.get("sid")), "nome": limpo(j.get("nome")), "id_gc": _id_gc(j.get("gc")),
         "tem_audio": bool(j.get("audio")), "frases": _frases(j.get("falas"))} for j in _partida_de_voz(partida)])


def rota_voz_audio(params):
    if isinstance(params, dict) and "item" in params:
        p = campos(params, ("item",))
        item = texto(p["item"], RE_ITEM_VOZ, "item_invalido")
        return audios.entregar("voz_avulsa", (item,), item)
    p = campos(params, ("partida", "ref"))
    partida = texto(p["partida"], RE_PARTIDA, "partida_invalida")
    j = _jogador(_partida_de_voz(partida), partida, p["ref"])
    return audios.entregar("voz_partida", (partida, str(j.get("sid"))), f"partida_{partida}")


def _nick(bruto):
    s = str(bruto or "")
    for _ in range(3):
        s = html.unescape(s)
    return s


def _chave_nome(nome):
    return re.sub(r"[^a-z0-9]", "", unicodedata.normalize("NFD", nome).encode("ascii", "ignore").decode().lower())


def _chat(partida):
    """(resposta do Replay, mensagens ou None, {chave do nick: jogador com o time})."""
    d = motor.ler("chat_partida", partida)
    if not isinstance(d.get("mensagens"), list):
        return d, None, {}
    jogadores = {}
    for t, time_ in enumerate(d.get("times") or []):
        for j in time_.get("jogadores", []):
            jogadores[_chave_nome(_nick(j.get("nome")))] = {**j, "time": t}
    return d, d["mensagens"], jogadores


def _autor(jogadores, nome):
    """Mesma regra da tela do Replay: o nick igual, ou um contido no outro."""
    chave = _chave_nome(_nick(nome))
    if not chave:
        return {}
    return jogadores.get(chave) or next((j for k, j in jogadores.items() if k and (chave in k or k in chave)), {})


def rota_chat_partida(params):
    p = campos(params, ("partida",))
    partida = texto(p["partida"], RE_PARTIDA, "partida_invalida")
    d, mensagens, jogadores = _chat(partida)
    if mensagens is None:          # ainda não lido, lendo ou com erro
        return ok(partida=partida, estado="erro" if d.get("erro") else str(d.get("estado") or "nada"),
                  msg=texto_seguro(d.get("erro") or d.get("aviso")))
    reportados = {str(x) for x in d.get("reportados") or []}
    saida = []
    for i, m in enumerate(mensagens):
        autor = _autor(jogadores, m.get("nome"))
        saida.append({"i": i, "hora": str(m.get("hora", "")), "nome": limpo(_nick(m.get("nome"))), "texto": limpo(m.get("texto")),
                      "time": autor.get("time"), "reportado": str(autor.get("gc")) in reportados,
                      "comando": bool(re.match(r"\s*[.!/]", str(m.get("texto", ""))))})
    return ok(partida=partida, estado="lido", quando=str(d.get("quando", "")), mensagens=saida,
              times=[{"nome": limpo(_nick(t.get("nome"))),
                      "jogadores": [{"nome": limpo(_nick(j.get("nome"))), "id_gc": _id_gc(j.get("gc")),
                                     "reportado": str(j.get("gc")) in reportados} for j in t.get("jogadores", [])]}
                     for t in d.get("times") or []],
              log=[{"hora": str(x.get("hora", "")), "round": x.get("round", 0), "tipo": str(x.get("tipo", "")),
                    "nome": limpo(_nick(x.get("nome"))), "texto": limpo(x.get("texto")), "alerta": str(x.get("alerta", ""))}
                   for x in d.get("log") or [] if isinstance(x, dict)])


# ---------------------------------------------------------------- só neste PC
def rota_voz_extrair(params):
    """Tira a voz de um jogador de uma partida: pelo ID da GC digitado ou pelo jogador de uma partida já gerada."""
    p = campos(params, ("partida",), ("jogador", "ref"))
    partida = texto(p["partida"], RE_PARTIDA, "partida_invalida")
    if ("jogador" in p) == ("ref" in p):
        raise ErroDeRota(400, "jogador_invalido")
    if "jogador" in p:
        corpo = {"id": partida, "gc": texto(p["jogador"], RE_JOGADOR, "jogador_invalido"), "sid": ""}
    else:
        j = _jogador(_partida_de_voz(partida), partida, p["ref"])
        corpo = {"id": partida, "gc": _id_gc(j.get("gc")), "sid": str(j.get("sid") or "")}
    motor.mandar("voz_extrair", corpo)
    return ok()


def rota_voz_transcrever(params):
    p = campos(params, ("item",))
    motor.mandar("voz_transcrever", {"id": texto(p["item"], RE_ITEM_VOZ, "item_invalido")})
    return ok()


def rota_voz_da_demo(params):
    p = campos(params, ("item", "ref"))
    item = texto(p["item"], RE_ITEM_VOZ, "item_invalido")
    j = _jogador(motor.ler("voz_item", item).get("jogadores") or [], item, p["ref"])
    novo = str(motor.mandar("voz_da_demo", {"id": item, "sid": str(j.get("sid"))}).get("id", ""))
    if not RE_ITEM_VOZ.fullmatch(novo):
        raise ErroDeRota(502, "replay_falhou")
    return ok(item=novo)


def _prova(r):
    return {"titulo": limpo(r.get("titulo")), "erro": texto_seguro(r.get("erro")) or None}


def rota_voz_prova(params):
    avulsa = isinstance(params, dict) and "item" in params
    p = campos(params, ("item", "frases") if avulsa else ("partida", "ref", "frases"))
    if avulsa:
        item = texto(p["item"], RE_ITEM_VOZ, "item_invalido")
        falas, corpo = motor.ler("voz_item", item).get("falas") or [], {"tipo": "avulsa", "ref": item}
    else:
        partida = texto(p["partida"], RE_PARTIDA, "partida_invalida")
        j = _jogador(_partida_de_voz(partida), partida, p["ref"])
        falas = j.get("falas") or []
        corpo = {"tipo": "partida", "ref": partida, "sid": str(j.get("sid")), "gc": j.get("gc"), "nome": j.get("nome")}
    voz = [str(f.get("texto", "")) for f in _marcadas(p["frases"], falas, "ini")]
    r = motor.mandar("voz_prova", {**corpo, "voz": voz})
    falado = ", ".join(t.strip().rstrip(",.;: ") for t in voz)
    return ok(**_prova(r), texto=limpo(r.get("texto") or f"Voice: {falado}"), faltando=len(r.get("faltando") or []))


def rota_voz_abrir_prova(params):
    """Abre no Explorer a prova já gerada (`tipo`: partida, avulsa ou chat)."""
    p = campos(params, ("tipo", "ref", "titulo"))
    tipo = um_de(p["tipo"], ("partida", "avulsa", "chat"), "tipo_invalido")
    ref = texto(p["ref"], RE_ITEM_VOZ if tipo == "avulsa" else RE_PARTIDA, "ref_invalida")
    titulo = texto(p["titulo"], RE_TITULO, "titulo_invalido")
    if not titulo.strip(". "):
        raise ErroDeRota(400, "titulo_invalido")
    motor.mandar("voz_abrir_prova", {"tipo": tipo, "ref": ref, "titulo": titulo})
    return ok()


def rota_chat_ler(params):
    p = campos(params, ("partida",))
    motor.mandar("chat_ler", {"id": texto(p["partida"], RE_PARTIDA, "partida_invalida")})
    return ok()


def rota_chat_prova(params):
    p = campos(params, ("partida", "mensagens"))
    partida = texto(p["partida"], RE_PARTIDA, "partida_invalida")
    _, mensagens, jogadores = _chat(partida)
    grupos = {}
    for m in _marcadas(p["mensagens"], mensagens or [], "hora"):
        nome = _nick(m.get("nome"))
        g = grupos.setdefault(_chave_nome(nome) or nome, {"nome": nome, "bruto": m.get("nome"),
                                                          "gc": _id_gc(_autor(jogadores, nome).get("gc")), "mensagens": []})
        g["mensagens"].append({"texto": str(m.get("texto", "")).strip(), "hora": m.get("hora")})
    r = motor.mandar("chat_prova", {"id": partida, "jogadores": list(grupos.values())})
    return ok(jogadores=[{"nome": limpo(g.get("nome")), **_prova(g)} for g in r.get("jogadores", [])])


# ---------------------------------------------------------------- marcação dentro do replay (sem Drive)
MAX_MOMENTOS, MAX_NO_MOMENTO = 50, 12


def _exigir_replay_novo():
    if motor.estado().get("trava") != 1:            # o Replay antigo não tem estas rotas
        raise ErroDeRota(409, "replay_desatualizado")


def rota_prova_partida(params):
    """Frases e mensagens marcadas de UM jogador numa prova só, como a seleção de dentro do replay."""
    p = campos(params, ("partida", "ref", "frases", "mensagens"))
    partida = texto(p["partida"], RE_PARTIDA, "partida_invalida")
    if p["frases"] == [] and p["mensagens"] == []:
        raise ErroDeRota(400, "selecao_invalida")
    j = _jogador(_partida_de_voz(partida), partida, p["ref"])
    voz = [] if p["frases"] == [] else [str(f.get("texto", "")) for f in _marcadas(p["frases"], j.get("falas") or [], "ini")]
    chat = []
    if p["mensagens"] != []:
        _, mensagens, jogadores = _chat(partida)
        for m in _marcadas(p["mensagens"], mensagens or [], "hora"):
            nome = _nick(m.get("nome"))
            autor = _autor(jogadores, nome)
            mesmo_id = _id_gc(j.get("gc")) and _id_gc(autor.get("gc")) == _id_gc(j.get("gc"))
            if not (mesmo_id or _chave_nome(nome) == _chave_nome(_nick(j.get("nome"))) != ""):
                raise ErroDeRota(409, "mensagem_de_outro_jogador")
            chat.append({"texto": str(m.get("texto", "")).strip(), "hora": m.get("hora")})
    _exigir_replay_novo()
    r = motor.mandar("prova_partida", {"id": partida, "jogadores": [
        {"sid": str(j.get("sid")), "nome": j.get("nome"), "gc": j.get("gc"), "voz": voz, "chat": chat}]})
    feitas = r.get("jogadores")
    if not feitas:
        raise ErroDeRota(502, "replay_falhou")
    return ok(**_prova(feitas[0]), texto=limpo(feitas[0].get("texto")), faltando=len(feitas[0].get("faltando") or []))


def rota_prova_momentos(params):
    """Os momentos marcados no replay viram recortes de áudio (15 s antes, 10 s depois), só neste PC."""
    p = campos(params, ("partida", "momentos"))
    partida = texto(p["partida"], RE_PARTIDA, "partida_invalida")
    momentos = p["momentos"]
    if not isinstance(momentos, list) or not 1 <= len(momentos) <= MAX_MOMENTOS:
        raise ErroDeRota(400, "momentos_invalidos")
    jogadores, itens, linhas = _partida_de_voz(partida), [], []
    for m in momentos:
        campos(m, ("t", "refs"))
        t, refs = m["t"], m["refs"]
        if type(t) not in (int, float) or not 0 <= t <= 6 * 3600 or not isinstance(refs, list) or not 1 <= len(refs) <= MAX_NO_MOMENTO:
            raise ErroDeRota(400, "momentos_invalidos")
        quem = [_jogador(jogadores, partida, r) for r in refs]
        marca = f"{int(t) // 60:02d}-{int(t) % 60:02d}"
        itens.append({"ini": t - 15, "fim": t + 10, "sids": [str(j.get("sid")) for j in quem], "nome": marca})
        linhas.append(f"{marca.replace('-', ':')} " + ", ".join(_nick(j.get("nome")) for j in quem))
    _exigir_replay_novo()
    r = motor.mandar("prova_momentos", {"id": partida, "itens": itens, "lista": "\n".join(linhas)})
    return ok(salvos=int(r.get("salvos", 0)))


ROTAS_LER = {"vozes": rota_vozes, "voz_item": rota_voz_item, "voz_partida": rota_voz_partida, "voz_audio": rota_voz_audio,
             "chat_partida": rota_chat_partida}
ROTAS_LOCAIS = {"voz_extrair": rota_voz_extrair, "voz_transcrever": rota_voz_transcrever, "voz_da_demo": rota_voz_da_demo,
                "voz_prova": rota_voz_prova, "voz_abrir_prova": rota_voz_abrir_prova, "chat_ler": rota_chat_ler,
                "chat_prova": rota_chat_prova, "prova_partida": rota_prova_partida, "prova_momentos": rota_prova_momentos}
