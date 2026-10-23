"""Mascaramento de segredos em logs (mensagens, argumentos e tracebacks).

Um ``logging.Filter`` que troca por ``***`` JWTs, chaves Google (AIza...), cabeçalhos
Authorization/Bearer, pares ``apikey=``/``key=``/``token=``/``senha=``/``password=``/``secret=``
(também em JSON e em query string) e cookies de sessão.
"""
from __future__ import annotations

import logging
import os
import re
from typing import Iterable

MASCARA = "***"

_PADROES = [
    (re.compile(r"eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{4,}"), MASCARA),
    (re.compile(r"AIza[0-9A-Za-z_-]{20,}"), MASCARA),
    (re.compile(r"(?i)\b(Bearer|Basic)\s+[A-Za-z0-9._~+/=-]{8,}"), r"\1 " + MASCARA),
    (re.compile(r"(?i)((?:api[_-]?key|apikey|access[_-]?token|refresh[_-]?token|token|secret|"
                r"client[_-]?secret|senha|password|passwd|key|auth|sessionid|session)"
                r"[\"']?\s*[:=]\s*[\"']?)([^\s\"'&,;}{]{4,})"), r"\1" + MASCARA),
    (re.compile(r"(?i)((?:Set-)?Cookie:\s*)[^\r\n]+"), r"\1" + MASCARA),
    (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----", re.S), MASCARA),
]


def _pasta_pessoal():
    try:
        return os.path.expanduser("~")
    except Exception:
        return ""


def mascarar(texto: str) -> str:
    for padrao, subst in _PADROES:
        texto = padrao.sub(subst, texto)
    casa = _pasta_pessoal()
    if len(casa) > 3:   # caminhos de tracebacks não expõem o nome do usuário do Windows
        for variante in {casa, casa.replace("\\", "/")}:
            texto = re.sub(re.escape(variante), "~", texto, flags=re.IGNORECASE)
    return texto


class FiltroMascara(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        try:
            msg = record.getMessage()
        except Exception:
            msg = str(record.msg)
        record.msg = mascarar(msg)
        record.args = None
        if record.exc_info and not record.exc_text:
            record.exc_text = logging.Formatter().formatException(record.exc_info)
        if record.exc_text:
            record.exc_text = mascarar(record.exc_text)
        if record.stack_info:
            record.stack_info = mascarar(record.stack_info)
        return True


def instalar_mascara(logger: logging.Logger = None, handlers: Iterable[logging.Handler] = ()) -> None:
    """Instala o filtro nos handlers do logger raiz (e nos extras). Idempotente."""
    logger = logger or logging.getLogger()
    alvos = list(logger.handlers) + list(handlers)
    for h in alvos:
        if not any(isinstance(f, FiltroMascara) for f in h.filters):
            h.addFilter(FiltroMascara())
