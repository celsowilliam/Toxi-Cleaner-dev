"""Caminhos reais de `garga.placar` (Corrigir número e Atualizar com a nuvem), `garga.planilha` (Enviar) e `emac.marcar` (Sim/Não no EMAC).

Ligado no código em 30/11/2026 (ordem do Celso): `caminho_novo.montar_fluxo` registra. Cada PC ainda precisa do dono
"novo" no registro (`--chave TIPO app`); sem ele o app responde 501.

Cada um grava uma vez, pela `Guarda`, reusando o código antigo (`core.corrigir_placar`, `core.GargaSheetAPIWorker`,
`painel_smurf.categorizar.marcar`). O alvo é relido antes e depois. Log: só tipo de erro.
"""
from __future__ import annotations

import logging
import os
import queue
import time
from typing import Callable, Optional, Tuple

from app_unico import acoes_fluxo as af
from app_unico import avisos_planilha
from app_unico.contrato import ErroDeRota
from app_unico.secoes.punir import api as secao
from app_unico.secoes.punir import escritas, rascunho
from app_unico.secoes.smurf import api as smurf
from toxigarga_core.acoes.registro import NadaAplicado

log = logging.getLogger("app_unico.caminho_escritas")

_marcar: Optional[Callable] = None       # teste troca; None = `categorizar.marcar`
_planilha: Optional[Callable] = None     # teste troca; None = `core.GargaSheetAPIWorker`
_agora: Callable[[], float] = time.time


def montar(tipo: str, caso: str, decisao: str, letras: Tuple[str, ...]) -> af.Pedido:
    e = escritas.buscar(caso)
    if e is None:
        raise ErroDeRota(404, "rascunho_vencido")
    if escritas.TIPOS[e.acao] != tipo:
        raise ErroDeRota(409, "tipo_diferente")
    f = escritas.foto(e.acao, e.pedido)
    resumo = {"acao": e.acao, "rascunho": e.caso, **f}
    return af.Pedido("", {"A": f["conta"]}, resumo, _agora())


def _foto_de(pedido: af.Pedido) -> dict:
    e = escritas.buscar(pedido.resumo["rascunho"])
    if e is None:
        raise ErroDeRota(404, "rascunho_vencido")
    return escritas.foto(e.acao, e.pedido)


def ler_alvo(pedido: af.Pedido) -> af.Prova:
    f = _foto_de(pedido)
    igual = all(pedido.resumo.get(k) == v for k, v in f.items())      # número, total ou par diferentes: não é prova
    return af.Prova("", {"A": f["conta"]} if igual else {})


def ler_conta(pedido: af.Pedido, letra: str) -> str:
    """O alvo da escrita é o próprio pedido (o admin ou o par): antes e depois do clique ele tem de continuar o mesmo
    rascunho. Os números mudam com a própria gravação, então não entram aqui (`ler_alvo` os confere antes da reserva)."""
    e = escritas.buscar(pedido.resumo["rascunho"])
    return "" if e is None else pedido.contas[letra]


def _placar(pedido: af.Pedido, guarda: af.Guarda, e) -> None:
    from modulos.garga import core
    admin, novo = e.pedido["admin_id"], e.pedido["smurfs"]
    if escritas._placar_de_hoje(admin) != pedido.resumo["atual"]:
        raise NadaAplicado("o placar mudou")

    def conferir():
        if escritas._placar_de_hoje(admin) != novo:
            raise RuntimeError("o placar não ficou com o número pedido")

    guarda.gravar("A", lambda: core.corrigir_placar(admin, novo), conferir)
    secao.avisar(f"Placar corrigido para {novo} neste PC; a nuvem é atualizada em segundo plano. "
                 "Se a planilha estiver diferente, ajuste a célula nela.")


def _nuvem(pedido: af.Pedido, guarda: af.Guarda, e) -> None:
    from modulos.garga import core
    admin = e.pedido["admin_id"]
    if escritas._entrada_de_hoje(admin).get("corrigido"):
        raise NadaAplicado("placar corrigido hoje")
    if not core._cliente_equipe() and not core.get_supabase():
        raise NadaAplicado("sem conexão com a nuvem")
    saida = []

    def sincronizar():
        saida.append(core.sincronizar_dados_nuvem_para_local(admin, exigir_nuvem=True))

    guarda.gravar("A", sincronizar, lambda: None)
    smurfs, principais = saida[0]
    secao.avisar(f"Placar atualizado com a nuvem: {smurfs} smurfs e {principais} principais.")


def _enviar(pedido: af.Pedido, guarda: af.Guarda, e) -> None:
    from modulos.garga import core
    if _planilha is None and not os.path.exists(core.CRED_PATH):
        avisos_planilha.avisar("Planilha: FALHOU", "Nada foi enviado: falta a credencial da planilha neste PC.", avisos_planilha.ERRO)
        raise NadaAplicado("sem credencial da planilha")
    fila: queue.Queue = queue.Queue()
    worker = (_planilha or core.GargaSheetAPIWorker)(
        e.pedido["planilha"], pedido.resumo["total"], fila, admin_id=e.pedido["admin_id"],
        ja_enviado=pedido.resumo["ja_enviado"])

    def enviar():
        worker.run()
        eventos = list(fila.queue)
        fim = [x[1] for x in eventos if x[0] == "fim_planilha"]
        erros = [str(x[1]) for x in eventos if x[0] == "erro"]
        if erros or not fim:
            avisos_planilha.avisar("Planilha: FALHOU", "O placar do Garga não foi confirmado na planilha.\n\nPor quê: "
                                   + (erros[-1] if erros else "a planilha não respondeu") + "\n\nConfira a linha de hoje antes de repetir.",
                                   avisos_planilha.ERRO)
            raise RuntimeError("a planilha não confirmou o envio")
        secao.avisar(str(fim[-1]))
        avisos_planilha.avisar("Planilha: enviado", str(fim[-1]), avisos_planilha.OK)

    guarda.gravar("A", enviar, lambda: None)


def _emac(pedido: af.Pedido, guarda: af.Guarda, e) -> None:
    if _marcar is None:
        from modulos.garga.painel_smurf import categorizar
        marcar = categorizar.marcar
    else:
        marcar = _marcar
    f = pedido.resumo

    def clicar():
        ok, mensagem = marcar(f["steam_a"], f["steam_b"], f["resposta"], invisivel=e.pedido["invisivel"])
        secao.avisar(str(mensagem))
        if not ok:
            raise RuntimeError("o EMAC não confirmou a marcação")

    guarda.gravar("A", clicar, lambda: None)
    smurf.motor().decididos.add(int(pedido.contas["A"]))         # o par sai da lista, como no Painel


_ACOES = {"placar": _placar, "nuvem": _nuvem, "planilha": _enviar, "emac": _emac}


def executar(pedido: af.Pedido, guarda: af.Guarda):
    e = escritas.buscar(pedido.resumo["rascunho"])
    if e is None:
        raise NadaAplicado("rascunho vencido")
    secao.iniciar_andamento(e.caso, ["A"])
    ok = False
    try:
        _ACOES[e.acao](pedido, guarda, e)
        ok = True
        secao.marcar_alvo("A", "concluido", "Feito")
        return {"acao": e.acao}
    finally:
        secao.encerrar_andamento("feito" if ok else "erro")


def _caminho(tipo: str) -> af.Caminho:
    return af.Caminho(
        decisoes=(rascunho.DECISAO,), espaco=tipo.split(".")[-1],
        montar=lambda caso, decisao, letras: montar(tipo, caso, decisao, letras), ler_alvo=ler_alvo, executar=executar,
        ler_conta=ler_conta, letras_validas="A", chave=lambda p: p.resumo["chave"], pune=False,
    )


CAMINHOS = {tipo: _caminho(tipo) for tipo in escritas.TIPOS.values()}
