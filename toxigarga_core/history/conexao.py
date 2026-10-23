"""Ponte entre o app e a conexão com a equipe (código único + admin GCID/nome guardados no cofre DPAPI do PC).

Todos os envios/leituras da nuvem passam por aqui: com o PC conectado usam as RPC (tabelas fechadas); sem conexão o app
segue como antes (fila local; envio direto pelo .env só se existir). O código nunca é logado nem devolvido em texto.
"""
from __future__ import annotations

import logging
import threading
from typing import Callable, List, Optional

log = logging.getLogger("toxigarga.conexao")

_ouvintes: List[Callable[[], None]] = []
_lock = threading.Lock()


def config_equipe(cofre=None):
    """ConfigEquipe deste PC ou None (não conectado ou cofre indisponível)."""
    try:
        from ..cofre import pareamento

        return pareamento.carregar(cofre)
    except Exception:
        log.warning("Cofre indisponível ao ler a conexão com a equipe")
        return None


def conectado(cofre=None) -> bool:
    return config_equipe(cofre) is not None


def cliente_equipe(cofre=None):
    """ClienteEquipe pronto (com o admin deste PC) ou None."""
    cfg = config_equipe(cofre)
    if cfg is None:
        return None
    from .equipe import ClienteEquipe

    return ClienteEquipe(cfg.url, cfg.chave, cfg.codigo, cfg.gcid, cfg.nome)


def criar_enviador(url_env: Optional[str] = None, chave_env: Optional[str] = None, cofre=None):
    """Enviador da fila do histórico: RPC com o código da equipe se conectado; senão o INSERT antigo pelo .env; senão None."""
    from .nuvem import EnviadorSupabase

    cfg = config_equipe(cofre)
    if cfg is not None:
        return EnviadorSupabase(cfg.url, cfg.chave, codigo=cfg.codigo, admin_gcid=cfg.gcid, admin_nome=cfg.nome)
    if url_env and chave_env:
        return EnviadorSupabase(url_env, chave_env)
    return None


def ao_mudar(ouvinte: Callable[[], None]) -> None:
    """Registra quem precisa reiniciar o envio quando a conexão muda (conectar, trocar o código, desconectar)."""
    with _lock:
        if ouvinte not in _ouvintes:
            _ouvintes.append(ouvinte)


def notificar_mudanca() -> None:
    with _lock:
        ouvintes = list(_ouvintes)
    for o in ouvintes:
        try:
            o()
        except Exception:
            log.exception("Falha ao reiniciar o envio após mudar a conexão com a equipe")


_ouvintes_revogado: List[Callable[[], None]] = []


def ao_revogar(ouvinte: Callable[[], None]) -> None:
    """Registra quem deve bloquear a interface quando o servidor disser que o código da equipe foi revogado/trocado."""
    with _lock:
        if ouvinte not in _ouvintes_revogado:
            _ouvintes_revogado.append(ouvinte)


def notificar_revogado() -> None:
    with _lock:
        ouvintes = list(_ouvintes_revogado)
    for o in ouvintes:
        try:
            o()
        except Exception:
            log.exception("Falha ao tratar código da equipe revogado")
