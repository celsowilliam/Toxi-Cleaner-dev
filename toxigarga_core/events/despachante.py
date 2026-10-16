"""Despacho de eventos para handlers por tipo. Tipo sem handler: log, sem excecao."""
from __future__ import annotations

import logging
from typing import Callable, Dict, Optional

from .contrato import Evento

log = logging.getLogger("toxigarga.events")

Handler = Callable[[Evento], None]


class Despachante:
    def __init__(self, handlers: Optional[Dict[str, Handler]] = None) -> None:
        self._handlers: Dict[str, Handler] = dict(handlers or {})

    def registrar(self, tipo: str, handler: Handler) -> None:
        self._handlers[tipo] = handler

    def despachar(self, evento: Evento) -> bool:
        """True se um handler tratou o evento. Erro no handler e registrado, nao propagado."""
        handler = self._handlers.get(evento.tipo)
        if handler is None:
            log.warning("Evento desconhecido: %r", evento.tipo)
            return False
        try:
            handler(evento)
            return True
        except Exception:
            log.exception("Erro ao tratar o evento %r", evento.tipo)
            return False
