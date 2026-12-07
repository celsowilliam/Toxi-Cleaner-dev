"""Tokens por escopo (A2) e chave de abertura de uso único (A3). Tudo em memória: nada em disco, nada em log.

- `ler`:     sessão; vence com 12 h sem uso. Nunca executa ação.
- `arquivo`: 10 min, preso a UM caso.
- `acao`:    uso único, 120 s, preso ao pedido preparado.
- chave de abertura: uso único; troca por uma sessão `ler`. Uma abertura nova do app invalida as sessões anteriores.
"""
from __future__ import annotations

import secrets
import threading
import time
from typing import Callable, Dict, Optional, Tuple

from . import config

ESCOPOS = ("ler", "arquivo", "acao")


class Tokens:
    def __init__(self, agora: Callable[[], float] = time.time):
        self._agora = agora
        self._trava = threading.Lock()
        self._tokens: Dict[str, dict] = {}
        self._chaves: Dict[str, float] = {}
        self._geracao = 0
        self._usados = {}            # token `acao` já gasto -> quando vence (para responder 403 'já usado', não 401)

    # -- chave de abertura (A3) ----------------------------------------------------------------------
    def nova_abertura(self) -> str:
        """Cada abertura do app gera uma chave de uso único e derruba todos os tokens anteriores, inclusive `acao` (M6)."""
        with self._trava:
            self._geracao += 1
            self._chaves.clear()
            self._limpar_vencidos()
            self._tokens.clear()
            chave = secrets.token_urlsafe(24)
            self._chaves[chave] = self._agora() + config.VALIDADE_S["acao"] * 5      # 10 min para trocar
            return chave

    def trocar_chave(self, chave: str) -> Optional[Tuple[str, float]]:
        """Troca a chave de abertura por uma sessão `ler`. Segunda troca da mesma chave: None."""
        with self._trava:
            vence = self._chaves.pop(str(chave or ""), None)
            if vence is None or vence < self._agora():
                return None
            return self._emitir("ler")

    # -- emissão e validação -----------------------------------------------------------------------
    def _limpar_vencidos(self) -> None:
        """Token vencido nunca mais vale: sai da memória na próxima emissão, sem esperar alguém usá-lo (chamar com a trava)."""
        agora = self._agora()
        for t in [t for t, d in self._tokens.items() if d["vence"] < agora]:
            del self._tokens[t]
        for k in [k for k, v in self._chaves.items() if v < agora]:
            del self._chaves[k]
        for k in [k for k, v in self._usados.items() if v < agora]:
            del self._usados[k]

    def _emitir(self, escopo: str, **extra) -> Tuple[str, float]:
        self._limpar_vencidos()
        token = secrets.token_urlsafe(32)
        vence = self._agora() + config.VALIDADE_S[escopo]
        self._tokens[token] = {"escopo": escopo, "vence": vence, "geracao": self._geracao, **extra}
        return token, vence

    def emitir_arquivo(self, caso: str) -> Tuple[str, float]:
        with self._trava:
            return self._emitir("arquivo", caso=str(caso))

    def emitir_acao(self, pedido: str) -> Tuple[str, float]:
        with self._trava:
            return self._emitir("acao", pedido=str(pedido))

    def validar(self, token: str, escopo: str, consumir: bool = False) -> Tuple[str, Optional[dict]]:
        """("ok", dados) | ("ausente", None) inexistente/vencido (401) | ("usado", None) `acao` já gasto (403) | ("escopo", None) escopo errado (403).

        `acao` é de uso único: consumido já na PRIMEIRA validação, mesmo que a ação depois falhe."""
        with self._trava:
            agora = self._agora()
            for k in [k for k, v in self._usados.items() if v < agora]:
                del self._usados[k]
            if str(token or "") in self._usados:
                return "usado", None
            d = self._tokens.get(str(token or ""))
            if d is None:
                return "ausente", None
            if d["vence"] < self._agora():
                self._tokens.pop(token, None)
                return "ausente", None
            if d["escopo"] != escopo:
                return "escopo", None
            if d["escopo"] == "ler":                         # em uso, a sessão se renova: janela aberta não "termina"
                self._tokens[token]["vence"] = agora + config.VALIDADE_S["ler"]
            if d["escopo"] == "acao" or consumir:
                self._tokens.pop(token, None)
                self._usados[token] = d["vence"]
            return "ok", dict(d)
