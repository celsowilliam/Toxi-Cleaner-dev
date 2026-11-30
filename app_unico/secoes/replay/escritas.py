"""Rascunho das ações reais do Replay: gravar a semana na planilha, mandar ao Drive e excluir. SÓ LEITURA.

A tela diz O QUE quer (semana, item, comparação); o alvo é montado aqui, lendo o Replay, e guardado com um identificador opaco.
Quem age é `/api/acao/*` (`app_unico/caminho_replay.py`), que hoje responde 501 para os três tipos. A foto (`foto`) é relida na
hora de agir: mudou, não executa. Nenhum pedido leva caminho, disco, nick ou linha da planilha.
"""
import copy
import hashlib
import json
import re
import secrets
import threading
import time
from dataclasses import dataclass

from app_unico.contrato import ErroDeRota

from . import motor, smurf, voz
from .campos import RE_ITEM_VOZ, RE_JOGADOR, RE_PARTIDA, RE_SEMANA, campos, limpo, ok, texto

TIPOS = {"planilha": "replay.planilha", "drive_prova": "replay.drive", "drive_smurf": "replay.drive",
         "drive_prova_pronta": "replay.drive", "nome": "replay.drive",
         "apagar_semana": "replay.apagar", "apagar_voz": "replay.apagar", "apagar_smurf": "replay.apagar"}
CAMPOS = {"planilha": (("semana",), ()), "drive_prova": (("partida", "ref"), ()), "drive_smurf": (("comparacao",), ()),
          "drive_prova_pronta": (("tipo", "ref", "titulo"), ()), "nome": (("nome", "nick"), ()),
          "apagar_semana": (("semana",), ("jogador", "com_sem_veredito", "com_soltas")), "apagar_voz": (("item",), ()),
          "apagar_smurf": (("comparacao",), ())}
DECISAO = "executar"
PASTA_DO_DRIVE = "Provas Replay GC"           # a pasta da equipe, onde o Replay copia
VALIDADE_S = 15 * 60
MAXIMO = 50

_guardadas = {}
_trava = threading.Lock()
_agora = time.time


@dataclass(frozen=True)
class Escrita:
    caso: str
    acao: str
    pedido: dict
    criado: float


def _erro(codigo, status=409):
    raise ErroDeRota(status, codigo)


def _assinatura(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True).encode("utf-8")).hexdigest()[:16]


def _data(formato):
    return time.strftime(formato, time.localtime(_agora()))


def alvo(selo, *partes):
    """`conta` e `chave` do registro para um alvo. A MESMA conta que o Replay faz (`trava_app.alvo`): é por ela que o Replay
    reconhece a reserva do app antes de agir. `partes` começa pelo assunto; `selo` é o formato da data que entra na chave."""
    h = hashlib.sha256("|".join(str(p) for p in partes).encode("utf-8")).hexdigest()
    return {"conta": str(int(h[:12], 16) or 1), "chave": f"{partes[0]}-{h[:16]}" + (f"-{_data(selo)}" if selo else "")}


def exigir_replay_com_trava():
    """Replay antigo não consulta o registro (e aceitaria o clique dele por fora): sem a trava, nada de rascunho."""
    if motor.estado().get("trava") != 1:
        _erro("replay_desatualizado")


def _ocupadas():
    e = motor.estado()
    return {str(f.get("id")) for f in e["fila"] + ([e["atual"]] if e["atual"] else [])}


def semana_do_report(nome):
    achada = next((s for s in motor.ler("report").get("semanas", []) if s.get("nome") == nome), None)
    if achada is None:
        _erro("semana_inexistente", 404)
    return achada


def _planilha(p):
    semana = p["semana"]
    s = semana_do_report(semana)
    if s.get("situacao") != "extraida":
        _erro("semana_ja_gravada" if s.get("situacao") == "gravada" else "semana_nao_extraida")
    if semana in _ocupadas():
        _erro("semana_na_fila")
    linhas = sorted((str(j.get("id")), sorted((str(x.get("id")), len(x.get("reports", []))) for x in j.get("partidas", [])))
                    for j in s.get("jogadores", []))
    if not linhas:
        _erro("semana_vazia")
    return {**alvo("%Y%m", "planilha", semana), "semana": semana, "jogadores": len(linhas), "assinatura": _assinatura(linhas)}


def nome_da_prova(p):
    """O nome do jogador como o Replay usa na pasta da prova. Fica no Python."""
    j = voz._jogador(voz._partida_de_voz(p["partida"]), p["partida"], p["ref"])
    return re.sub(r'[\\/:*?"<>|]', "", str(j.get("nome", ""))).strip()[:32] or "jogador"


def _drive_prova(p):
    nome = nome_da_prova(p)
    if not motor.ler("drives").get("achados"):
        _erro("drive_fechado")
    return {**alvo("%Y%m%d%H", "drive", f"{nome} - {int(p['partida'])}"), "partida": p["partida"], "nome": limpo(nome),
            "pasta": PASTA_DO_DRIVE, "assinatura": _assinatura(nome)}


def _drive_prova_pronta(p):
    """Prova de chat ou de áudio avulso que já foi gerada neste PC."""
    tipo, ref, titulo = p["tipo"], p["ref"], p["titulo"]
    if tipo == "avulsa" and not any(v.get("id") == ref for v in motor.ler("vozes").get("vozes", [])):
        _erro("item_inexistente", 404)
    if tipo == "chat" and not titulo.endswith(f" - {int(ref)}"):
        _erro("titulo_invalido", 400)
    if not motor.ler("drives").get("achados"):
        _erro("drive_fechado")
    return {**alvo("%Y%m%d%H", "drive", titulo), "tipo": tipo, "ref": ref, "titulo": limpo(titulo), "pasta": PASTA_DO_DRIVE,
            "assinatura": _assinatura([tipo, ref, titulo])}


def _nome(p):
    """Nome e nick no quadro do time (pasta compartilhada do Drive)."""
    return {**alvo("%Y%m%d%H", "nome", p["nome"], p["nick"]), "nome": p["nome"], "nick": p["nick"]}


def drive_escolhido():
    """O disco do Drive é escolhido pelo Python: o primeiro da lista do Replay (quem já tem a pasta da equipe vem antes)."""
    achados = motor.ler("vozes").get("drives") or []
    if not achados:
        _erro("drive_fechado")
    return str(achados[0])


def _comparacao(p):
    d = smurf._comparacao(p["comparacao"])
    if d.get("rodando"):
        _erro("comparacao_rodando")
    perfis = d.get("perfis", [])
    prontas = sorted((str(x.get("gc")), str(y.get("lobby"))) for x in perfis for y in x.get("partidas", []) if y.get("estado") == "pronta")
    return d, perfis, prontas


def _drive_smurf(p):
    d, perfis, prontas = _comparacao(p)
    if not prontas:
        _erro("sem_voz_pronta")
    drive_escolhido()
    return {**alvo("%Y%m%d%H", "drive", d["id"]), "comparacao": d["id"], "perfis": len(perfis),
            "audios": len(prontas), "pasta": PASTA_DO_DRIVE, "assinatura": _assinatura(prontas)}


def _apagar_smurf(p):
    d, perfis, prontas = _comparacao(p)
    return {**alvo("", "apagar", d["id"]), "comparacao": d["id"],
            "quando": str(d.get("quando", "")), "perfis": len(perfis), "audios": len(prontas)}


def _apagar_voz(p):
    item = p["item"]
    v = next((x for x in motor.ler("vozes").get("vozes", []) if x.get("id") == item), None)
    if v is None:
        _erro("item_inexistente", 404)
    if item in _ocupadas():
        _erro("item_na_fila")
    return {**alvo("", "apagar", item), "item": item, "nome": limpo(v.get("nome")),
            "quando": str(v.get("quando", "")), "demo": v.get("tipo") == "demo"}


def _apagar_semana(p):
    """A lista do que sai vem da prévia do próprio Replay ("Limpar demos da semana"), recalculada a cada leitura."""
    semana, jogador = p["semana"], p.get("jogador", "")
    com_sem, com_soltas = p["com_sem_veredito"], p["com_soltas"]
    previa = motor.previa_limpeza(semana, jogador)
    if not previa.get("confere_ids"):             # Replay antigo ignoraria a lista e apagaria o que ele recalculasse
        _erro("replay_desatualizado")
    saem = sorted(({"id": str(i["id"]), "decidida": bool(i["decidida"]), "demo_mb": i["demo_mb"], "replay_mb": i["replay_mb"]}
                   for i in previa.get("partidas", []) if not i["ocupada"] and (i["decidida"] or com_sem)), key=lambda i: i["id"])
    soltas = previa.get("soltas", 0) if com_soltas else 0
    if not saem and not soltas:
        _erro("nada_para_apagar")
    mb = sum(i["demo_mb"] + i["replay_mb"] for i in saem) + (previa.get("mb_soltas", 0) if soltas else 0)
    f = {"semana": semana, "jogador": jogador, "com_sem_veredito": com_sem, "com_soltas": com_soltas, "partidas": saem,
         "soltas": soltas, "mb": mb}
    ids = ",".join(sorted(i["id"] for i in saem))
    return {**alvo("", "apagar", "semana", semana, jogador, ids, soltas), **f}


_FOTOS = {"planilha": _planilha, "drive_prova": _drive_prova, "drive_smurf": _drive_smurf, "apagar_semana": _apagar_semana,
          "drive_prova_pronta": _drive_prova_pronta, "nome": _nome,
          "apagar_voz": _apagar_voz, "apagar_smurf": _apagar_smurf}


def foto(acao, pedido):
    """O que a confirmação mostra, lido AGORA: `conta` (identificador numérico do alvo), `chave` do registro e os dados."""
    exigir_replay_com_trava()
    f = _FOTOS[acao](pedido)
    if not re.fullmatch(r"[1-9][0-9]{0,19}", f["conta"]):
        _erro("alvo_invalido")
    return f


def _validar(acao, corpo):
    obrigatorios, opcionais = CAMPOS[acao]
    p = campos({k: v for k, v in corpo.items() if k != "acao"}, obrigatorios, opcionais)
    if acao == "nome":
        for c in ("nome", "nick"):               # a mesma arrumação do Replay: é com este texto que ele calcula a chave
            v = re.sub(r"\s+", " ", p[c]).strip()[:40] if isinstance(p[c], str) else ""
            if not v or not v.isprintable():
                raise ErroDeRota(400, c + "_invalido")
            p[c] = v
        return p
    if acao == "drive_prova_pronta":
        if p["tipo"] not in ("avulsa", "chat"):
            raise ErroDeRota(400, "tipo_invalido")
        texto(p["ref"], RE_ITEM_VOZ if p["tipo"] == "avulsa" else RE_PARTIDA, "ref_invalida")
        if not texto(p["titulo"], voz.RE_TITULO, "titulo_invalido").strip(". "):
            raise ErroDeRota(400, "titulo_invalido")
        return p
    for nome, regra, codigo in (("semana", RE_SEMANA, "semana_invalida"), ("partida", RE_PARTIDA, "partida_invalida"),
                                ("ref", voz.RE_REF, "jogador_invalido"), ("item", RE_ITEM_VOZ, "item_invalido"),
                                ("comparacao", smurf.RE_COMPARACAO, "comparacao_invalida"), ("jogador", RE_JOGADOR, "jogador_invalido")):
        if nome in p:
            texto(p[nome], regra, codigo)
    if acao == "apagar_semana":
        p = {"com_sem_veredito": False, "com_soltas": False, **p}
        if not all(type(p[c]) is bool for c in ("com_sem_veredito", "com_soltas")) or (p["com_soltas"] and p.get("jogador")):
            raise ErroDeRota(400, "campo_invalido")
    return p


def rota_rascunho(corpo):
    if not isinstance(corpo, dict) or corpo.get("acao") not in TIPOS:
        raise ErroDeRota(400, "acao_invalida")
    acao = corpo["acao"]
    pedido = _validar(acao, corpo)
    f = foto(acao, pedido)
    e = Escrita("c_" + secrets.token_urlsafe(18), acao, pedido, _agora())
    with _trava:
        for caso in [c for c, v in _guardadas.items() if e.criado - v.criado > VALIDADE_S]:
            del _guardadas[caso]
        while len(_guardadas) >= MAXIMO:
            del _guardadas[next(iter(_guardadas))]
        _guardadas[e.caso] = e
    return ok(caso=e.caso, tipo=TIPOS[acao], decisao=DECISAO, letras=["A"],
              foto={k: v for k, v in f.items() if k not in ("chave", "conta", "assinatura")})


def buscar(caso):
    with _trava:
        e = _guardadas.get(caso)
        if e is None or _agora() - e.criado > VALIDADE_S:
            return None
        return copy.deepcopy(e)


# ---------------------------------------------------------------- andamento (a gravação da planilha leva minutos)
_andamento = {"caso": "", "estado": "nada", "mensagem": "", "link": ""}


def andar(caso, estado, mensagem="", link=""):
    with _trava:
        _andamento.update(caso=caso, estado=estado, mensagem=mensagem, link=link)


def rota_andamento(params):
    p = campos(params, ("caso",))
    with _trava:
        a = dict(_andamento)
    if p["caso"] != a.pop("caso"):
        return ok(estado="nada", mensagem="", link="")
    return ok(**a)


ROTAS_LER = {"rascunho": rota_rascunho, "andamento": rota_andamento}
