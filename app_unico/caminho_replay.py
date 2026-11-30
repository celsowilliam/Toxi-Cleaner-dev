"""Caminhos reais de `replay.planilha`, `replay.drive` e `replay.apagar`.

NÃO LIGADOS: nenhum `montar_fluxo` os registra e os tipos estão fora de `donos.PODE_SER_DO_APP`, então o app responde 501.
Ligar é uma mudança separada, depois da revisão do Cyber, da trava no Replay clássico e da ordem do Celso.

Quem age é o Replay GC aberto (o código antigo: ele copia a aba, grava e confere; ele recalcula o que apagar). Cada ação é um
item ("A") e grava uma vez, pela `Guarda`. O alvo é relido antes do clique. Antes do pedido ao Replay, falha = nada aplicado;
depois dele, sem confirmação = incerta. Log: só tipo de erro.
"""
from __future__ import annotations

import time
from typing import Tuple

from app_unico import acoes_fluxo as af
from app_unico.contrato import ErroDeRota
from app_unico.secoes.replay import escritas, motor
from toxigarga_core.acoes.registro import NadaAplicado

PRAZO_PLANILHA_S = 25 * 60        # o Replay espera até 15 min pelo login do Google
PAUSA_S = 2.0
FALHAS_SEGUIDAS = 5

_agora = time.time
_dormir = time.sleep              # teste troca


def _escrita(pedido_ou_caso) -> escritas.Escrita:
    caso = pedido_ou_caso if isinstance(pedido_ou_caso, str) else pedido_ou_caso.resumo["rascunho"]
    e = escritas.buscar(caso)
    if e is None:
        raise ErroDeRota(404, "rascunho_vencido")
    return e


def montar(tipo: str, caso: str, decisao: str, letras: Tuple[str, ...]) -> af.Pedido:
    e = _escrita(caso)
    if escritas.TIPOS[e.acao] != tipo:
        raise ErroDeRota(409, "tipo_diferente")
    f = escritas.foto(e.acao, e.pedido)
    return af.Pedido("", {"A": f["conta"]}, {"acao": e.acao, "rascunho": e.caso, **f}, _agora())


def _igual(pedido: af.Pedido) -> bool:
    e = _escrita(pedido)
    f = escritas.foto(e.acao, e.pedido)
    return all(pedido.resumo.get(k) == v for k, v in f.items())


def ler_alvo(pedido: af.Pedido) -> af.Prova:
    return af.Prova("", dict(pedido.contas) if _igual(pedido) else {})


def ler_conta(pedido: af.Pedido, letra: str) -> str:
    """Depois do clique o alvo muda por causa da própria ação (a demo sai, a semana fica gravada): aqui só vale o rascunho.
    O conteúdo é conferido por `ler_alvo` antes da reserva e outra vez pelo executor, na hora de agir."""
    return pedido.contas[letra] if escritas.buscar(pedido.resumo["rascunho"]) else ""


def _gravar_planilha(pedido):
    semana = pedido.resumo["semana"]

    def esperar():
        fim, falhas = _agora() + PRAZO_PLANILHA_S, 0
        while _agora() < fim:
            try:
                e = motor.estado()
                rodando = [str(f.get("id")) for f in e["fila"] + ([e["atual"]] if e["atual"] else [])]
                if semana not in rodando:
                    if escritas.semana_do_report(semana).get("situacao") != "gravada":
                        raise RuntimeError("o Replay não confirmou a gravação")
                    return
                falhas = 0
            except ErroDeRota:
                falhas += 1
                if falhas >= FALHAS_SEGUIDAS:
                    raise
            _dormir(PAUSA_S)
        raise RuntimeError("a gravação não terminou no prazo")

    return (lambda: motor.agir("planilha", {"semana": semana, "reserva": pedido.resumo["chave"]}), esperar,
            f"{semana} gravada na planilha.")


def _drive_prova(pedido):
    pedida = _escrita(pedido).pedido
    corpo = {"id": pedida["partida"], "nome": escritas.nome_da_prova(pedida),      # lido antes do clique
             "reserva": pedido.resumo["chave"]}
    achado = {}

    def clicar():
        achado.update(motor.agir("drive_prova", corpo))

    def conferir():
        if not str(achado.get("link", "")).startswith("https://"):
            raise RuntimeError("sem link do Drive")

    return clicar, conferir, lambda: ("Prova enviada ao Drive.", str(achado["link"]))


def _drive_smurf(pedido):
    corpo = {"id": pedido.resumo["comparacao"], "drive": escritas.drive_escolhido(), "reserva": pedido.resumo["chave"]}
    achado = {}

    def clicar():
        achado.update(motor.agir("drive_smurf", corpo))

    def conferir():
        if achado.get("erro") or not achado.get("drive"):
            raise RuntimeError("o Replay não copiou ao Drive")

    def fim():
        link = str(achado.get("link", ""))
        link = link if link.startswith("https://") else ""
        return ("Enviado ao Drive." if link else "Copiado ao Drive; o link ainda não saiu."), link

    return clicar, conferir, fim


def _apagar_semana(pedido):
    r = pedido.resumo
    corpo = {"semana": r["semana"], "jogador": r["jogador"], "com_sem_veredito": r["com_sem_veredito"], "com_soltas": r["com_soltas"],
             "ids": [p["id"] for p in r["partidas"]], "soltas": r["soltas"],       # o Replay recusa se a lista dele for outra
             "reserva": r["chave"]}
    achado = {}

    def conferir():
        if achado.get("partidas") != len(r["partidas"]) or achado.get("sem_resumo"):
            raise RuntimeError("a limpeza não saiu como a prévia")

    return (lambda: achado.update(motor.agir("apagar_semana", corpo)), conferir,
            lambda: f"{achado['partidas']} partidas limpas, {achado.get('mb', 0)} MB liberados.")


def _apagar_voz(pedido):
    item = pedido.resumo["item"]

    def conferir():
        if any(v.get("id") == item for v in motor.ler("vozes").get("vozes", [])):
            raise RuntimeError("o áudio continua na lista")

    return lambda: motor.agir("apagar_voz", {"id": item, "reserva": pedido.resumo["chave"]}), conferir, "Áudio excluído."


def _apagar_smurf(pedido):
    ident = pedido.resumo["comparacao"]

    def conferir():
        if any(d.get("id") == ident for d in motor.ler("smurf").get("comparacoes", [])):
            raise RuntimeError("a comparação continua na lista")

    return (lambda: motor.agir("apagar_smurf", {"id": ident, "reserva": pedido.resumo["chave"]}), conferir,
            "Comparação excluída.")


def _drive_prova_pronta(pedido):
    pedida = _escrita(pedido).pedido
    corpo = {"tipo": pedida["tipo"], "ref": pedida["ref"], "titulo": pedida["titulo"], "reserva": pedido.resumo["chave"]}
    achado = {}

    def clicar():
        achado.update(motor.agir("drive_prova_pronta", corpo))

    def conferir():
        if not achado.get("drive"):
            raise RuntimeError("o Replay não copiou ao Drive")

    def fim():
        link = str(achado.get("link", ""))
        link = link if link.startswith("https://") else ""
        return ("Prova enviada ao Drive." if link else "Copiado ao Drive; o link ainda não saiu."), link

    return clicar, conferir, fim


def _nome(pedido):
    pedida = _escrita(pedido).pedido
    corpo = {"nome": pedida["nome"], "nick": pedida["nick"], "reserva": pedido.resumo["chave"]}

    def conferir():
        perfil = (motor.estado().get("time") or {}).get("perfil") or {}
        if (perfil.get("nome"), perfil.get("nick")) != (corpo["nome"], corpo["nick"]):
            raise RuntimeError("o Replay não guardou o nome")

    return lambda: motor.agir("nome", corpo), conferir, "Nome publicado no quadro do time."


_ACOES = {"planilha": _gravar_planilha, "drive_prova": _drive_prova, "drive_smurf": _drive_smurf,
          "drive_prova_pronta": _drive_prova_pronta, "nome": _nome,
          "apagar_semana": _apagar_semana, "apagar_voz": _apagar_voz, "apagar_smurf": _apagar_smurf}


def executar(pedido: af.Pedido, guarda: af.Guarda):
    try:
        acao = _escrita(pedido).acao
        if not _igual(pedido):
            raise NadaAplicado("o alvo mudou")
        clicar, conferir, fim = _ACOES[acao](pedido)
    except ErroDeRota:
        raise NadaAplicado("não deu para conferir o alvo") from None
    caso, ok = pedido.resumo["rascunho"], False
    escritas.andar(caso, "executando")
    try:
        guarda.gravar("A", clicar, conferir)
        fim = fim() if callable(fim) else fim
        mensagem, link = fim if isinstance(fim, tuple) else (fim, "")
        escritas.andar(caso, "feito", mensagem, link)
        ok = True
        return {"acao": acao}
    finally:
        if not ok:
            escritas.andar(caso, "erro", "Sem confirmação do Replay. Confira antes de tentar de novo.")


def _caminho(tipo: str) -> af.Caminho:
    return af.Caminho(
        decisoes=(escritas.DECISAO,), espaco="replay",
        montar=lambda caso, decisao, letras: montar(tipo, caso, decisao, letras), ler_alvo=ler_alvo, executar=executar,
        ler_conta=ler_conta, letras_validas="A", chave=lambda p: p.resumo["chave"],
    )


CAMINHOS = {tipo: _caminho(tipo) for tipo in sorted(set(escritas.TIPOS.values()))}
