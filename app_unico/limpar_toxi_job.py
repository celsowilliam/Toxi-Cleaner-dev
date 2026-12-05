"""Limpeza em segundo plano do Limpar Toxi (contrato "Limpar Toxi de verdade" em CONTRATO_TOXI_F2_B4.md).

Um job por vez. Roda numa thread, um report por vez, na ordem que o motor devolve. Para na 1ª dúvida/erro, na 1ª falha
depois de um clique gravador (`incerta`, não repete) ou quando alguém pede parada (vale ao fim do report atual).

O MOTOR é injetado (`Motor`): `casos(data)` -> lista de `c_...`; `resolver(caso)` -> `{"ok", "duvida", "motivo", "gravou"}`;
`gravar_ultimo_dia(data)` -> bool. O motor real (o fluxo do Limpar Toxi antigo, reusado de modulos/toxi) NÃO está ligado
aqui; em testes é falso. Sem motor = 503 `motor_indisponivel` (quem chama é a seção).

Log: só estado e código. Nada de caso, nick ou número de report.
"""
from __future__ import annotations

import logging
import threading
import uuid
from dataclasses import dataclass
from typing import Callable, Optional, Protocol

from app_unico.lote_limpar import rodar_lote

log = logging.getLogger("app_unico.limpar_toxi")


class Motor(Protocol):
    def casos(self, data: str) -> list: ...
    def resolver(self, caso: str) -> dict: ...
    def gravar_ultimo_dia(self, data: str) -> bool: ...


class JaRodando(RuntimeError):
    pass


class NadaRodando(RuntimeError):
    pass


@dataclass
class Estado:
    estado: str = "parado"          # parado | rodando | parando | terminou | parou | incerta | erro
    data: Optional[str] = None
    feitos: int = 0
    parou_em: Optional[str] = None
    motivo: Optional[str] = None
    ultimo_dia_gravado: Optional[bool] = None

    def como_dict(self) -> dict:
        return {"estado": self.estado, "data": self.data, "feitos": self.feitos, "parou_em": self.parou_em,
                "motivo": self.motivo, "ultimo_dia_gravado": self.ultimo_dia_gravado}


class Job:
    def __init__(self, motor: Motor):
        self._motor = motor
        self._trava = threading.Lock()
        self._estado = Estado()
        self._parar = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self.id: Optional[str] = None

    # -- leitura ----------------------------------------------------------------------------------
    def estado(self) -> dict:
        with self._trava:
            return self._estado.como_dict()

    def rodando(self) -> bool:
        with self._trava:
            return self._estado.estado in ("rodando", "parando")

    # -- ações ------------------------------------------------------------------------------------
    def iniciar(self, data: str, quantidade: Optional[int]) -> str:
        with self._trava:
            if self._estado.estado in ("rodando", "parando"):
                raise JaRodando()
            self._parar.clear()
            self.id = uuid.uuid4().hex
            self._estado = Estado(estado="rodando", data=data)
            self._thread = threading.Thread(target=self._rodar_e_fechar, args=(data, quantidade), daemon=True)
            self._thread.start()
            return self.id

    def parar(self) -> None:
        with self._trava:
            if self._estado.estado != "rodando":
                raise NadaRodando()
            self._parar.set()
            self._estado.estado = "parando"

    # -- miolo (thread) ---------------------------------------------------------------------------
    def _rodar_e_fechar(self, data: str, quantidade: Optional[int]) -> None:
        """Fecha o motor (navegador) em qualquer saída: terminou, parou, incerta ou erro."""
        try:
            self._rodar(data, quantidade)
        finally:
            fechar = getattr(self._motor, "fechar", None)
            if callable(fechar):
                try:
                    fechar()
                except Exception as erro:
                    log.warning("fechar o motor falhou (%s)", type(erro).__name__)

    def _rodar(self, data: str, quantidade: Optional[int]) -> None:
        try:
            fila = list(self._motor.casos(data))
        except Exception as erro:
            log.warning("leitura do dia falhou (%s)", type(erro).__name__)
            self._fechar("erro", motivo="leitura_falhou")
            return

        def resolver(caso: str) -> dict:
            if self._parar.is_set():                       # parada: não começa o próximo report
                return {"ok": False, "duvida": False, "motivo": "parado_pelo_staff"}
            r = self._motor.resolver(caso)
            if not isinstance(r, dict):
                return {"ok": False, "duvida": True, "motivo": "sem_resposta", "gravou": False}
            if r.get("gravou") and not r.get("ok"):          # falhou depois de um clique gravador: incerta
                return {"ok": False, "duvida": False, "motivo": "incerta", "gravou": True}
            return r

        try:
            resultado = rodar_lote(fila, quantidade, resolver)
        except Exception as erro:
            log.warning("lote falhou (%s)", type(erro).__name__)
            self._fechar("erro", motivo="lote_falhou")
            return

        with self._trava:
            self._estado.feitos = len(resultado["feitos"])
        motivo = resultado["motivo"]
        if resultado["parou_em"] is None:
            gravado = self._gravar(data)
            self._fechar("terminou", ultimo=gravado)
        elif motivo == "parado_pelo_staff":
            self._fechar("parou", parou_em=resultado["parou_em"], motivo="parado_pelo_staff")
        elif motivo == "incerta":
            self._fechar("incerta", parou_em=resultado["parou_em"], motivo="incerta")
        else:
            self._fechar("parou", parou_em=resultado["parou_em"], motivo=motivo)

    def _gravar(self, data: str) -> bool:
        try:
            return bool(self._motor.gravar_ultimo_dia(data))
        except Exception as erro:
            log.warning("gravação do último dia falhou (%s)", type(erro).__name__)
            return False

    def _fechar(self, estado: str, parou_em=None, motivo=None, ultimo=None) -> None:
        with self._trava:
            self._estado.estado = estado
            self._estado.parou_em = parou_em
            self._estado.motivo = motivo
            self._estado.ultimo_dia_gravado = ultimo
