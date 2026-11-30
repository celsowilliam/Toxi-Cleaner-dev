"""Presença por report: avisa "outro admin está neste report agora" (migration 0006).

É só AVISO. Nunca destrava, autoriza nem substitui a conferência no site antes de gravar. Sem equipe conectada, sem
internet, sem a migration ou com qualquer erro, a resposta é "não deu para saber", nunca "ninguém". Nada aqui bloqueia
o robô: a vigia roda em segundo plano. Log: só o tipo do erro; o nome do outro admin só vai para a tela.
"""
from __future__ import annotations

import logging
import re
import threading
from dataclasses import dataclass
from typing import Callable, Optional, Tuple

log = logging.getLogger("toxigarga_core.presenca")

INTERVALO_SEG = 45              # o servidor vence a presença em 150 s: aguenta duas batidas perdidas
TIMEOUT_SEG = 8.0
INDISPONIVEL = "Presença indisponível: não deu para saber se outro admin está neste report."


@dataclass(frozen=True)
class Situacao:
    sabe: bool                          # False: não deu para saber
    outros: Tuple[str, ...] = ()        # nomes dos outros admins neste report

    @property
    def aviso(self) -> str:
        """Frase para a tela. Vazia só quando a nuvem respondeu que não há mais ninguém."""
        if not self.sabe:
            return INDISPONIVEL
        if not self.outros:
            return ""
        quem = ", ".join(self.outros)
        if len(self.outros) == 1:
            return f"Outro admin está neste report agora: {quem}."
        return f"Outros admins estão neste report agora: {quem}."


NAO_SEI = Situacao(False)


def _cliente_padrao():
    from . import conexao

    cliente = conexao.cliente_equipe()
    if cliente is not None:
        cliente.definir_timeout(TIMEOUT_SEG)
    return cliente


def _report(numero) -> str:
    texto = str(numero or "").strip()
    return texto if re.fullmatch(r"[0-9]{1,12}", texto) else ""


def bater(numero, criar_cliente: Optional[Callable] = None) -> Situacao:
    """Uma batida: marca este admin no report e devolve quem mais está. Nunca levanta."""
    report = _report(numero)
    if not report:
        return NAO_SEI
    try:
        cliente = (criar_cliente or _cliente_padrao)()
        if cliente is None:
            return NAO_SEI
        linhas = cliente.presenca_bater(report)
        if not isinstance(linhas, list):
            return NAO_SEI
        nomes = []
        for linha in linhas:
            nome = " ".join(str(linha["nome"]).split())[:80]
            if not nome:
                return NAO_SEI
            nomes.append(nome)
        return Situacao(True, tuple(nomes))
    except Exception as erro:
        log.warning("presença indisponível (%s)", type(erro).__name__)
        return NAO_SEI


def sair(numero, criar_cliente: Optional[Callable] = None) -> None:
    """Tira a presença deste admin, se der. A validade no servidor cobre o que falhar."""
    report = _report(numero)
    if not report:
        return
    try:
        cliente = (criar_cliente or _cliente_padrao)()
        if cliente is not None:
            cliente.presenca_sair(report)
    except Exception as erro:
        log.warning("não tirei a presença (%s)", type(erro).__name__)


class Vigia:
    """O report aberto neste app: bate agora e a cada `intervalo`, e entrega cada `Situacao` a `ao_mudar(report, s)`.

    Um report por vez: `abrir` outro fecha o anterior. A saída é feita pela própria thread, depois da última batida, para
    uma batida atrasada não recolocar a presença."""

    def __init__(self, ao_mudar: Callable[[str, Situacao], None], criar_cliente: Optional[Callable] = None,
                 intervalo: float = INTERVALO_SEG):
        self._ao_mudar, self._criar, self._intervalo = ao_mudar, criar_cliente, intervalo
        self._trava = threading.Lock()
        self._atual: Optional[Tuple[str, threading.Event, threading.Thread]] = None

    def abrir(self, numero) -> None:
        report = _report(numero)
        with self._trava:
            if self._atual and self._atual[0] == report:
                return
            self._parar()
            if not report:
                return
            parar = threading.Event()
            thread = threading.Thread(target=self._rodar, args=(report, parar), daemon=True, name="presenca-report")
            self._atual = (report, parar, thread)
            thread.start()

    def fechar(self, esperar: float = 0.0) -> None:
        """Não bloqueia (a não ser que se peça `esperar`, ao fechar o app)."""
        with self._trava:
            thread = self._parar()
        if thread is not None and esperar > 0:
            thread.join(esperar)

    def _parar(self) -> Optional[threading.Thread]:
        if not self._atual:
            return None
        _, parar, thread = self._atual
        self._atual = None
        parar.set()
        return thread

    def _rodar(self, report: str, parar: threading.Event) -> None:
        while not parar.is_set():
            situacao = bater(report, self._criar)
            if parar.is_set():
                break                   # fechou durante a batida: o resultado não é mais desta tela
            try:
                self._ao_mudar(report, situacao)
            except Exception as erro:
                log.warning("aviso de presença não chegou à tela (%s)", type(erro).__name__)
            parar.wait(self._intervalo)
        sair(report, self._criar)
