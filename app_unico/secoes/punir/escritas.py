"""Rascunho das escritas do Garga e do Painel: Corrigir número, Atualizar com a nuvem, Enviar para a planilha e Marcar no
EMAC. SÓ LEITURA.

Como na punição: aqui o pedido é validado e guardado com um identificador opaco; quem grava é `/api/acao/*`, que hoje
responde 501 para estes tipos. A foto (`foto`) é relida na hora de agir: mudou, não executa.
"""
from __future__ import annotations

import copy
import re
import secrets
import threading
import time
from dataclasses import dataclass
from typing import Mapping

from app_unico.contrato import ErroDeRota
from app_unico.secoes.punir import rascunho, registros
from app_unico.secoes.smurf import api as smurf
from modulos.garga import core

TIPOS = {"placar": "garga.placar", "nuvem": "garga.placar", "planilha": "garga.planilha", "emac": "emac.marcar"}
CAMPOS = {"placar": {"admin_id", "smurfs"}, "nuvem": {"admin_id"}, "planilha": {"admin_id", "planilha"},
          "emac": {"marca", "resposta", "invisivel"}}
RESPOSTAS = {"sim": "Sim (é smurf)", "nao": "Não (não é smurf)"}
MAX_PLACAR = 100000


@dataclass(frozen=True)
class Escrita:
    caso: str
    acao: str
    pedido: Mapping            # o que a tela escolheu
    criado: float


_guardadas = {}
_trava = threading.Lock()
_agora = time.time


def _erro(codigo, status=400):
    raise ErroDeRota(status, codigo)


def _entrada_de_hoje(admin: str) -> dict:
    dados = registros._ler(core.LOCAL_DATA_FILE, {})
    dia = dados.get("scores", {}).get(time.strftime("%Y-%m-%d", time.localtime(_agora())), {})
    return dia.get(admin, {})


def _placar_de_hoje(admin: str) -> int:
    return int(_entrada_de_hoje(admin).get("smurfs", 0))


def foto(acao: str, pedido: Mapping) -> dict:
    """O que a confirmação mostra, lido AGORA: `conta` (identificador numérico do alvo), `chave` do registro e os dados."""
    dia = time.strftime("%Y%m%d", time.localtime(_agora()))
    if acao == "placar":
        admin = pedido["admin_id"]
        return {"conta": admin, "chave": f"placar-{dia}-{pedido['smurfs']}",
                "atual": _placar_de_hoje(admin), "novo": pedido["smurfs"]}
    if acao == "nuvem":
        admin = pedido["admin_id"]
        entrada = _entrada_de_hoje(admin)
        if entrada.get("corrigido"):                    # a nuvem só sobe: não pode devolver o número antigo
            _erro("placar_corrigido", 409)
        return {"conta": admin, "chave": f"nuvem-{dia}-{pedido['nonce']}",       # cada rascunho vale uma sincronização
                "smurfs": int(entrada.get("smurfs", 0)), "principais": int(entrada.get("principais", 0))}
    if acao == "planilha":
        admin, nome = pedido["admin_id"], pedido["planilha"]
        total = _placar_de_hoje(admin)
        if total <= 0:
            _erro("nada_para_enviar", 409)
        enviado = core.get_planilha_enviado(admin, nome)
        ordem = registros.PLANILHAS.index(nome)
        return {"conta": admin, "chave": f"planilha-{ordem}-{dia}-{total}", "planilha": nome, "total": total,
                "ja_enviado": enviado}
    motor = smurf.motor()
    par_lido = motor.estado_par.foto()
    steams = list(par_lido.get("steams") or [])
    if len(steams) < 2 or pedido["marca"] != rascunho.marca_do_par(steams):
        _erro("par_mudou", 409)
    pid, dois = par_lido.get("id"), steams[:2]
    # a mesma regra do Painel (`_decidir`): só um par DESTA busca, com as mesmas Steam; Comparar contas não marca nada
    par = next((p for p in motor.estado.foto().get("pares") or [] if p.get("id") == pid), None)
    if pid is None or par is None or {par.get("steam_a"), par.get("steam_b")} != set(dois):
        _erro("sem_par_do_emac", 409)
    if pid in motor.decididos:
        _erro("par_ja_decidido", 409)
    if not re.fullmatch(r"[0-9]{1,12}", str(pid)) or str(pid) == "0":
        _erro("sem_par_do_emac", 409)
    return {"conta": str(pid), "chave": f"emac-{pid}", "steam_a": par["steam_a"],
            "steam_b": par["steam_b"], "resposta": pedido["resposta"], "rotulo": RESPOSTAS[pedido["resposta"]]}


def criar(corpo: dict) -> dict:
    acao = corpo.get("acao")
    if acao not in TIPOS:
        _erro("acao_invalida")
    opcionais = CAMPOS[acao] & {"invisivel"}
    if not CAMPOS[acao] - opcionais <= set(corpo) - {"acao"} <= CAMPOS[acao]:
        _erro("campos_invalidos")
    pedido = {k: corpo[k] for k in corpo if k != "acao"}
    if "admin_id" in pedido and (not isinstance(pedido["admin_id"], str)
                                 or not re.fullmatch(r"[1-9][0-9]{0,11}", pedido["admin_id"])):
        _erro("admin_invalido")
    if acao == "placar" and (type(pedido["smurfs"]) is not int or not 0 <= pedido["smurfs"] <= MAX_PLACAR):
        _erro("numero_invalido")
    if acao == "planilha" and pedido["planilha"] not in registros.PLANILHAS:
        _erro("planilha_invalida")
    if acao == "emac":
        if pedido.get("resposta") not in RESPOSTAS:
            _erro("resposta_invalida")
        pedido.setdefault("invisivel", False)
        if not isinstance(pedido["invisivel"], bool) or not isinstance(pedido["marca"], str):
            _erro("campo_invalido")
    if acao == "nuvem":
        pedido["nonce"] = secrets.token_hex(6)          # gerado aqui: a tela não escolhe a chave do registro
    agora_lida = foto(acao, pedido)
    e = Escrita("c_" + secrets.token_urlsafe(18), acao, pedido, _agora())
    with _trava:
        for caso in [c for c, v in _guardadas.items() if e.criado - v.criado > rascunho.VALIDADE_S]:
            del _guardadas[caso]
        while len(_guardadas) >= rascunho.MAX_RASCUNHOS:
            del _guardadas[next(iter(_guardadas))]
        _guardadas[e.caso] = e
    return {"caso": e.caso, "tipo": TIPOS[acao], "decisao": rascunho.DECISAO, "letras": ["A"],
            "foto": {k: v for k, v in agora_lida.items() if k not in ("chave", "conta")}}


def buscar(caso: str):
    with _trava:
        e = _guardadas.get(caso)
        if e is None or _agora() - e.criado > rascunho.VALIDADE_S:
            return None
        return copy.deepcopy(e)
