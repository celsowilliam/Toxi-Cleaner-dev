"""Limpeza em segundo plano do Limpar Toxi: uma por vez, numa thread. Quem limpa é o motor (modulos/toxi/limpar_app.py, que
roda o robô do antigo); aqui só ficam o andamento, o pedido de parada e a gravação do último dia quando chega ao fim.

Log: só estado e código. Nada de caso, nick ou número de report.
"""
from __future__ import annotations

import logging
import threading
import uuid
from dataclasses import dataclass
from typing import Callable, Optional, Protocol

log = logging.getLogger("app_unico.limpar_toxi")


class Motor(Protocol):
    def executar(self, data: str, quantidade, ao_contar: Callable[[int], None]) -> dict: ...
    def parar(self) -> None: ...
    def pausar(self) -> None: ...
    def retomar(self) -> None: ...
    def gravar_ultimo_dia(self, data: str) -> bool: ...


class JaRodando(RuntimeError):
    pass


class NadaRodando(RuntimeError):
    pass


@dataclass
class Estado:
    estado: str = "parado"          # parado | rodando | pausado | parando | terminou | parou | incerta | erro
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
        self._thread: Optional[threading.Thread] = None
        self.id: Optional[str] = None

    # -- leitura ----------------------------------------------------------------------------------
    def estado(self) -> dict:
        with self._trava:
            return {**self._estado.como_dict(), "reports": list(getattr(self._motor, "vistos", [])),
                    "drive_sem_login": bool(getattr(self._motor, "drive_sem_login", False)),
                    "analise": bool(getattr(self._motor, "analise", False)),
                    "cards": list(getattr(self._motor, "cards", []))}

    def rodando(self) -> bool:
        with self._trava:
            return self._estado.estado in ("rodando", "pausado", "parando")

    # -- ações ------------------------------------------------------------------------------------
    def iniciar(self, data: str, quantidade: Optional[int]) -> str:
        with self._trava:
            if self._estado.estado in ("rodando", "pausado", "parando"):
                raise JaRodando()
            self.id = uuid.uuid4().hex
            self._estado = Estado(estado="rodando", data=data)
            self._thread = threading.Thread(target=self._rodar_e_fechar, args=(data, quantidade), daemon=True)
            self._thread.start()
            return self.id

    def pausar(self) -> None:
        """Espera antes do próximo report, como no antigo: o que está em andamento termina."""
        with self._trava:
            if self._estado.estado != "rodando":
                raise NadaRodando()
            self._estado.estado = "pausado"
            self._motor.pausar()

    def retomar(self) -> None:
        with self._trava:
            if self._estado.estado != "pausado":
                raise NadaRodando()
            self._estado.estado = "rodando"
            self._motor.retomar()

    def parar(self) -> None:
        with self._trava:
            if self._estado.estado not in ("rodando", "pausado"):
                raise NadaRodando()
            self._estado.estado = "parando"
        self._motor.parar()                              # para depois do report atual, como no antigo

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
        def contar(n: int) -> None:
            with self._trava:
                self._estado.feitos = n

        try:
            r = self._motor.executar(data, quantidade, contar)
        except Exception as erro:
            log.warning("a limpeza falhou (%s)", type(erro).__name__)
            self._fechar("erro", motivo="lote_falhou")
            return
        gravado = self._gravar(data) if r["estado"] == "terminou" and not getattr(self._motor, "analise", False) else None
        self._fechar(r["estado"], motivo=r["motivo"], ultimo=gravado)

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
