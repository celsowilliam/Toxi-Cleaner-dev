"""Conversao entre as tuplas de fila atuais e o contrato Evento.

Garga: bidirecional (tupla -> Evento -> tupla identica).
ToxiBot: so tupla -> Evento (o total de ``total_encontrado`` e lembrado).
Tupla desconhecida: log e ``None``; nunca excecao.
"""
from __future__ import annotations

import logging
from typing import Any, Optional, Sequence

from .contrato import (
    MODULO_GARGA, MODULO_SHELL, MODULO_TOXI, CanalResposta, Evento,
)

log = logging.getLogger("toxigarga.events")

# nome da tupla -> (tipo no contrato, modulo, campos posicionais, padroes de payload)
_GARGA = {
    # shell
    "progresso": ("progresso", MODULO_SHELL, ("atual", "total", "mensagem"), {}),
    "resultado": ("resultado", MODULO_SHELL, ("dados",), {}),
    "pedir_login": ("pedir_login", MODULO_SHELL, (), {"mensagem": ""}),
    "login_resolvido": ("login_resolvido", MODULO_SHELL, (), {}),
    "alvo": ("alvo", MODULO_SHELL, ("id", "estado", "detalhe"), {}),
    "toast": ("toast", MODULO_SHELL, ("mensagem", "nivel"), {}),
    "erro": ("erro", MODULO_SHELL, ("mensagem",), {}),
    "fim": ("fim", MODULO_SHELL, (), {"resumo": {}}),
    # dominio do Garga
    "progresso_extra": ("garga.progresso_extra", MODULO_GARGA, ("mensagem",), {}),
    "progresso_ban": ("garga.progresso_ban", MODULO_GARGA, ("mensagem", "atual", "total"), {}),
    "fim_ban": ("garga.fim_ban", MODULO_GARGA, ("smurfs", "principais", "main_id", "executadas"), {}),
    "placar": ("garga.placar", MODULO_GARGA, ("smurfs", "principais"), {}),
    "registro_salvo": ("garga.registro_salvo", MODULO_GARGA, ("id", "tipo", "status"), {}),
    "alerta_feito": ("garga.alerta_feito", MODULO_GARGA, ("alvo", "nome", "link"), {}),
    "intocada": ("garga.intocada", MODULO_GARGA, ("id",), {}),
    "popup_aviso": ("garga.popup_aviso", MODULO_GARGA, ("mensagem",), {}),
    "notificacao_planilha": ("garga.notificacao_planilha", MODULO_GARGA, ("mensagem",), {}),
    "fim_planilha": ("garga.fim_planilha", MODULO_GARGA, ("mensagem",), {}),
    "reset_planilha": ("garga.reset_planilha", MODULO_GARGA, (), {}),
    # pedido de punição vindo do Painel de Smurf (página no navegador); o app executa pelo mesmo caminho da tela Smurf
    "punicao_painel": ("garga.punicao_painel", MODULO_GARGA, ("cfg",), {}),
}
_GARGA_POR_TIPO = {tipo: (nome, campos) for nome, (tipo, _m, campos, _p) in _GARGA.items()}


def garga_para_evento(tupla: Sequence[Any]) -> Optional[Evento]:
    """('toast', 'msg', 'info') -> Evento. Desconhecida/invalida -> None (com log)."""
    try:
        nome, *args = tupla
        spec = _GARGA.get(nome)
        if spec is None:
            log.warning("Tupla desconhecida do Garga: %r", nome)
            return None
        tipo, modulo, campos, padrao = spec
        payload = {k: (v.copy() if hasattr(v, "copy") else v) for k, v in padrao.items()}
        payload.update(zip(campos, args))
        if len(args) > len(campos):
            payload["_extra"] = list(args[len(campos):])
        if len(args) < len(campos):
            log.debug("Tupla %r com %d argumentos (esperava %d)", nome, len(args), len(campos))
        return Evento(tipo=tipo, modulo=modulo, payload=payload)
    except Exception:
        log.exception("Falha ao converter tupla do Garga: %r", tupla)
        return None


def evento_para_garga(evento: Evento) -> Optional[tuple]:
    """Evento -> tupla da fila atual do Garga. Sem equivalente -> None (com log)."""
    try:
        spec = _GARGA_POR_TIPO.get(evento.tipo)
        if spec is None:
            log.warning("Evento sem equivalente na fila do Garga: %r", evento.tipo)
            return None
        nome, campos = spec
        # So os campos presentes, em ordem, ate o primeiro ausente (preserva aridade).
        args = []
        for c in campos:
            if c not in evento.payload:
                break
            args.append(evento.payload[c])
        args.extend(evento.payload.get("_extra", []))
        return (nome, *args)
    except Exception:
        log.exception("Falha ao converter evento para tupla do Garga: %r", evento)
        return None


class ToxiAdaptador:
    """Tupla do BotWorker do ToxiBot -> Evento. Guarda o ultimo total encontrado."""

    _NIVEL_TITULO = {"erro crítico": "error"}

    def __init__(self) -> None:
        self._total = 0

    def para_evento(self, tupla: Sequence[Any]) -> Optional[Evento]:
        try:
            nome, *a = tupla
            if nome == "log":
                return Evento("toxi.log", MODULO_TOXI, payload={"mensagem": a[0]})
            if nome == "total_encontrado":
                self._total = int(a[0])
                return Evento("progresso", MODULO_SHELL,
                              payload={"atual": 0, "total": self._total, "mensagem": ""})
            if nome == "contador":
                return Evento("progresso", MODULO_SHELL,
                              payload={"atual": int(a[0]), "total": self._total, "mensagem": ""})
            if nome == "resultado":
                chaves = ("numero", "status", "provas", "motivo", "id_partida", "nick", "id_original")
                return Evento("resultado", MODULO_SHELL, payload={"dados": dict(zip(chaves, a))})
            if nome == "login_necessario":
                return Evento("pedir_login", MODULO_SHELL, payload={"mensagem": ""})
            if nome == "login_ok":
                return Evento("login_resolvido", MODULO_SHELL, payload={})
            if nome == "notificar":
                titulo, mensagem = a[0], a[1]
                nivel = self._NIVEL_TITULO.get(str(titulo).strip().lower(), "warning")
                return Evento("toast", MODULO_SHELL,
                              payload={"mensagem": f"{titulo}: {mensagem}", "nivel": nivel,
                                       "titulo": titulo})
            if nome == "pedir_ok_manual":
                report_id, evento, resposta = a[0], a[1], a[2]
                return Evento("toxi.pedir_ok_manual", MODULO_TOXI,
                              payload={"report_id": report_id},
                              resposta=CanalResposta(evento, resposta))
            if nome == "fim":
                return Evento("fim", MODULO_SHELL,
                              payload={"resumo": {"processados": a[0], "total": a[1]}})
            log.warning("Tupla desconhecida do ToxiBot: %r", nome)
            return None
        except Exception:
            log.exception("Falha ao converter tupla do ToxiBot: %r", tupla)
            return None
