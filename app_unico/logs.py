"""Logs do app único (regra E).

E1: nada de ID de jogador, Steam, nick, voz, IP, e-mail, HWID, nome de PC, token, cookie ou chave. Pode: número do caso, tipo do
erro, código curto. Duas camadas: (1) o código nunca passa esses dados ao log (o servidor registra só método, rota-modelo,
status e tipo da exceção) e (2) o filtro abaixo apaga o que escapar (`logmask` + padrões de dados de jogador).
`achar_dado_proibido` é o VERIFICADOR usado pelos testes: devolve o que ainda parece dado proibido.
"""
from __future__ import annotations

import logging
import logging.handlers
import os
import re
from typing import List

from toxigarga_core.seguranca import logmask

_STEAM64 = re.compile(r"\b7656119\d{10}\b")
_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_IPV4 = re.compile(r"\b(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)\b")
_UUID = re.compile(r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b")
_TOKEN_LONGO = re.compile(r"\b[A-Za-z0-9_-]{32,}\b")
_MASCARA = "***"

# 127.0.0.1 (o próprio servidor) não é dado de jogador; o resto de IP é.
_IP_LOCAL = "127.0.0.1"


def _tira_ip_local(texto: str) -> str:
    return texto.replace(_IP_LOCAL, "")


def achar_dado_proibido(texto: str) -> List[str]:
    """Verificador de log (E1): lista de achados (tipo, nunca o valor). Vazio = limpo."""
    achados = []
    t = _tira_ip_local(texto)
    for nome, padrao in (("steam64", _STEAM64), ("email", _EMAIL), ("ip", _IPV4), ("uuid", _UUID), ("token", _TOKEN_LONGO)):
        if padrao.search(t):
            achados.append(nome)
    return achados


def mascarar(texto: str) -> str:
    texto = logmask.mascarar(texto)
    texto = _STEAM64.sub(_MASCARA, texto)
    texto = _EMAIL.sub(_MASCARA, texto)
    texto = _UUID.sub(_MASCARA, texto)
    texto = _TOKEN_LONGO.sub(_MASCARA, texto)
    # IP: troca todos menos o do próprio servidor
    texto = _IPV4.sub(lambda m: m.group(0) if m.group(0) == _IP_LOCAL else _MASCARA, texto)
    return texto


class FiltroApp(logging.Filter):
    """Aplica `mascarar` à mensagem pronta, aos argumentos e ao traceback."""

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            msg = record.getMessage()
        except Exception:
            msg = str(record.msg)
        record.msg, record.args = mascarar(msg), None
        if record.exc_info and not record.exc_text:
            # E2: traceback pode carregar texto de página; só o tipo da exceção vai ao log
            record.exc_text = "Exceção: " + getattr(record.exc_info[0], "__name__", "?")
        record.exc_info = None
        if record.exc_text:
            record.exc_text = mascarar(record.exc_text)
        record.stack_info = None
        return True


# Namespaces que as seções importam (modulos.garga, modulos.toxi, toxigarga_core.*): o que eles registram também vai para o
# arquivo do app e passa pelo MESMO filtro. O filtro fica no HANDLER (filtro de logger não vale para os loggers filhos).
NAMESPACES = ("app_unico", "modulos", "toxigarga_core")


def _com_filtro(h: logging.Handler) -> None:
    if not any(isinstance(f, FiltroApp) for f in h.filters):
        h.addFilter(FiltroApp())


def configurar(pasta_logs: str = None, nivel: int = logging.INFO) -> logging.Logger:
    """Arquivo rotativo (se `pasta_logs`) para "app_unico", "modulos" e "toxigarga_core", e o filtro em TODOS os handlers desses
    loggers e em todos os handlers do logger raiz (console incluído). Idempotente. Chame depois de criar os outros handlers."""
    log = logging.getLogger("app_unico")
    log.propagate = False
    handler = None
    if pasta_logs:
        os.makedirs(pasta_logs, exist_ok=True)
        caminho = os.path.abspath(os.path.join(pasta_logs, "app_unico.log"))
        handler = next((h for h in log.handlers if getattr(h, "baseFilename", "") == caminho), None)
        if handler is None:
            handler = logging.handlers.RotatingFileHandler(caminho, maxBytes=1_000_000, backupCount=3, encoding="utf-8")
            handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s"))
    for nome in NAMESPACES:
        lg = logging.getLogger(nome)
        if nome == "app_unico" or lg.level == logging.NOTSET or lg.level > nivel:
            lg.setLevel(nivel)
        if handler is not None and handler not in lg.handlers:
            lg.addHandler(handler)
        if not lg.handlers:
            lg.addHandler(logging.NullHandler())
        for h in lg.handlers:
            _com_filtro(h)
    for h in logging.getLogger().handlers:             # root: tudo que propaga até lá (bibliotecas, console, pytest)
        _com_filtro(h)
    return log


def desinstalar() -> None:
    """Desfaz `configurar` (usado pelos testes para não deixar filtro nem arquivo abertos em loggers de outras suítes)."""
    handlers = [h for nome in NAMESPACES for h in logging.getLogger(nome).handlers] + list(logging.getLogger().handlers)
    for h in handlers:
        for f in [f for f in h.filters if isinstance(f, FiltroApp)]:
            h.removeFilter(f)
    for nome in NAMESPACES:
        lg = logging.getLogger(nome)
        for h in list(lg.handlers):
            if isinstance(h, (logging.handlers.RotatingFileHandler, logging.NullHandler)):
                h.close()
                lg.removeHandler(h)
