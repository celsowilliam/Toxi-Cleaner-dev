"""Passo 8a: preparar e confirmar uma ação real em dois passos. NENHUM caminho real está registrado.

Três portas precisam abrir para algo acontecer, e hoje as três estão fechadas: `config.ACOES_REAIS_LIGADAS`, o dono do tipo
em `toxigarga_core/acoes/donos.py` e um `Caminho` registrado (só os testes registram, com executor falso).

A tela manda tipo, caso (identificador opaco criado pelo Python), decisão e letras. O alvo é montado aqui, pelo caminho, a
partir do caso. Ordem do confirmar: token (uso único, conferido pelo servidor) -> mesmo pedido do preparar -> texto de
confirmação -> trava de 15 s -> ficha remontada e igual -> ficha lida há no máximo 5 min -> contas não punidas há 30 min ->
`conferir_alvo` (186184) -> reserva no registro -> executor. Qualquer dúvida para antes da reserva.

Log: só tipo, código e tipo da exceção (E1/E2). Nunca caso, report, Steam, nick ou token.
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
import secrets
import threading
import time
from dataclasses import dataclass
from typing import Callable, Dict, Optional, Tuple

from toxigarga_core.acoes import donos
from toxigarga_core.acoes.registro import NadaAplicado, RegistroAcoes, RegistroIndisponivel

from . import config
from .contrato import ErroDeRota

log = logging.getLogger("app_unico.acoes")

TEXTO_CONFIRMACAO = "Entendo que não pode ser desfeita"
TRAVA_S = 15              # depois de aceitar uma execução, nenhuma outra entra por este tempo
JA_PUNIDO_S = 30 * 60     # contas de uma execução aceita: nada novo para elas por este tempo
LEITURA_MAX_S = 5 * 60    # confirmar só com a ficha lida há até isto
_CAMPOS = ("tipo", "caso", "decisao", "letras")
_CASO = re.compile(r"^c_[A-Za-z0-9_-]{16,64}$")      # opaco: um número de report ou um Steam não passa
_LETRA = re.compile(r"^[A-F]$")


@dataclass(frozen=True)
class Pedido:
    """O alvo montado pelo Python a partir do caso. `resumo` é o que a tela mostra; `ficha_lida_em` é epoch."""
    report: Optional[str]
    steams: Tuple[str, ...]
    resumo: dict
    ficha_lida_em: float
    chave_alternativa: Optional[str] = None


@dataclass(frozen=True)
class Caminho:
    """Um tipo de ação. `conferir_alvo(pedido)` relê o site NA HORA e só devolve True com o alvo provado."""
    decisoes: Tuple[str, ...]
    montar: Callable[[str, str, Tuple[str, ...]], Pedido]
    conferir_alvo: Callable[[Pedido], bool]
    executar: Callable[[Pedido], object]


def _alvo(tipo: str, decisao: str, p: Pedido) -> str:
    """O que identifica a ação: se qualquer parte mudar entre preparar e confirmar, nada é feito."""
    dados = [tipo, decisao, p.report, sorted(str(s) for s in p.steams), p.chave_alternativa]
    return hashlib.sha256(json.dumps(dados).encode("utf-8")).hexdigest()


class Fluxo:
    def __init__(self, tokens, caminhos: Optional[Dict[str, Caminho]] = None,
                 registro: Callable[[], RegistroAcoes] = RegistroAcoes, agora: Callable[[], float] = time.time):
        self.tokens = tokens
        self.caminhos = dict(caminhos or {})
        self._registro, self._agora = registro, agora
        self._pendentes: Dict[str, dict] = {}
        self._punidas: Dict[str, float] = {}
        self._travado_ate = 0.0
        self._executando = threading.Lock()
        self._trava = threading.Lock()

    # -- entrada ---------------------------------------------------------------------------------------
    def _entrada(self, corpo: dict, extras: Tuple[str, ...] = ()) -> Tuple[dict, Caminho]:
        if set(corpo) != set(_CAMPOS + extras):          # campo a mais (report, steam, id...) é recusado, não ignorado
            raise ErroDeRota(400, "campos_invalidos")
        tipo, caso, decisao, letras = (corpo[c] for c in _CAMPOS)
        if not isinstance(tipo, str) or tipo not in self.caminhos or donos.quem_aplica(tipo) != donos.NOVO:
            raise ErroDeRota(501, "acao_real_desligada")
        if not isinstance(caso, str) or not _CASO.match(caso):
            raise ErroDeRota(400, "caso_invalido")
        caminho = self.caminhos[tipo]
        if not isinstance(decisao, str) or decisao not in caminho.decisoes:
            raise ErroDeRota(400, "decisao_invalida")
        if (not isinstance(letras, list) or not letras or not all(isinstance(x, str) and _LETRA.match(x) for x in letras)
                or len(set(letras)) != len(letras)):
            raise ErroDeRota(400, "letras_invalidas")
        return {"tipo": tipo, "caso": caso, "decisao": decisao, "letras": tuple(sorted(letras))}, caminho

    def _montar(self, e: dict, caminho: Caminho) -> Pedido:
        try:
            p = caminho.montar(e["caso"], e["decisao"], e["letras"])
            if not isinstance(p, Pedido) or not p.steams:
                raise ValueError
        except ErroDeRota:
            raise
        except Exception as erro:
            log.warning("ficha indisponível (%s)", type(erro).__name__)
            raise ErroDeRota(409, "sem_ficha") from None
        return p

    # -- passo 1 ---------------------------------------------------------------------------------------
    def preparar(self, corpo: dict) -> dict:
        e, caminho = self._entrada(corpo)
        p = self._montar(e, caminho)
        alvo = _alvo(e["tipo"], e["decisao"], p)
        ident = f"{alvo}.{secrets.token_hex(8)}"          # cada preparar é um pedido: o token de uma aba não serve noutra
        token, vence = self.tokens.emitir_acao(ident)
        with self._trava:
            agora = self._agora()
            self._pendentes = {k: v for k, v in self._pendentes.items() if v["vence"] >= agora}
            self._pendentes[ident] = {**e, "alvo": alvo, "vence": agora + config.VALIDADE_S["acao"]}
        return {"token": token, "expira_em": vence, "resumo": p.resumo}

    # -- passo 2 ---------------------------------------------------------------------------------------
    def confirmar(self, corpo: dict, ident: str) -> dict:
        """`ident` vem do token `acao` já validado e consumido pelo servidor."""
        with self._trava:
            guardado = self._pendentes.pop(str(ident), None)
        e, caminho = self._entrada(corpo, extras=("confirmacao",))
        if guardado is None or any(guardado[c] != e[c] for c in _CAMPOS):
            raise ErroDeRota(403, "pedido_diferente")
        if guardado["vence"] < self._agora():
            raise ErroDeRota(401, "pedido_vencido")
        if corpo["confirmacao"] != TEXTO_CONFIRMACAO:
            raise ErroDeRota(400, "confirmacao_ausente")
        if not self._executando.acquire(blocking=False):
            raise ErroDeRota(409, "outra_acao_em_andamento")
        try:
            return self._executar(e, caminho, guardado["alvo"])
        finally:
            self._executando.release()

    def _executar(self, e: dict, caminho: Caminho, alvo: str) -> dict:
        if self._agora() < self._travado_ate:
            raise ErroDeRota(409, "aguarde_15s")
        p = self._montar(e, caminho)
        if _alvo(e["tipo"], e["decisao"], p) != alvo:
            raise ErroDeRota(409, "ficha_mudou")
        agora = self._agora()
        if not isinstance(p.ficha_lida_em, (int, float)) or not 0 <= agora - p.ficha_lida_em <= LEITURA_MAX_S:
            raise ErroDeRota(409, "ficha_velha")
        self._punidas = {s: t for s, t in self._punidas.items() if agora - t < JA_PUNIDO_S}
        if any(str(s) in self._punidas for s in p.steams):
            raise ErroDeRota(409, "conta_punida_ha_pouco")
        try:
            conferido = caminho.conferir_alvo(p)
        except Exception as erro:
            log.warning("conferência do alvo falhou (%s)", type(erro).__name__)
            conferido = False
        if conferido is not True:                         # só True prova o alvo (186184)
            raise ErroDeRota(409, "alvo_nao_conferido")

        comecou = []

        def agir():
            comecou.append(True)
            self._travado_ate = self._agora() + TRAVA_S   # já reservado: antes do primeiro clique
            for s in p.steams:
                self._punidas[str(s)] = self._agora()
            try:
                return caminho.executar(p)
            except NadaAplicado:
                for s in p.steams:                        # nada aconteceu: pode tentar de novo
                    self._punidas.pop(str(s), None)
                raise

        try:
            executou, reserva, _ = self._registro().executar_uma_vez(
                e["tipo"], p.report, p.steams, agir, chave_alternativa=p.chave_alternativa)
        except NadaAplicado:
            raise ErroDeRota(409, "nada_aplicado") from None
        except Exception as erro:
            log.warning("ação não concluída (%s)", type(erro).__name__)
            if comecou:                                   # inclui o registro falhar DEPOIS de agir: nunca "nada foi feito"
                raise ErroDeRota(502, "resultado_incerto") from None
            if isinstance(erro, RegistroIndisponivel):
                raise ErroDeRota(503, "registro_indisponivel") from None
            raise ErroDeRota(409, "sem_ficha") from None  # ex.: report ou Steam que o registro não aceita
        if not executou:
            return {"executada": False, "estado": reserva.estado, "hora": time.strftime("%H:%M", time.localtime(reserva.desde))}
        return {"executada": True, "estado": "feito"}
