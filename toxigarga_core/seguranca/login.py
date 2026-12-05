"""F3: login é do staff. O robô NUNCA digita senha nem código; quando a página pede login, PARA e espera o staff entrar.

MORA EM `toxigarga_core` pelo mesmo motivo do `perfil_lock` (o core antigo importa daqui; `app_unico/login.py` é só um re-export).

`esperar_login` só OBSERVA (`esta_logado()`), nunca age na página: não digita, não clica, não navega (na dúvida, não navega).
Limite de 10 min; passado isso, desiste com `LoginNaoFeito` e nenhuma ação real é feita.
"""
from __future__ import annotations

import contextlib
import threading
import time
from typing import Callable

ESPERA_LOGIN_S = 10 * 60           # F3: 10 min
PASSO_LOGIN_S = 2.0


_esperando = 0
_trava_aviso = threading.Lock()


@contextlib.contextmanager
def em_espera():
    """Marca, enquanto durar, que alguém deste processo está esperando o staff entrar (a tela mostra o aviso)."""
    global _esperando
    with _trava_aviso:
        _esperando += 1
    try:
        yield
    finally:
        with _trava_aviso:
            _esperando -= 1


def aguardando() -> bool:
    return _esperando > 0


class LoginNaoFeito(Exception):
    """O staff não entrou a tempo. A ação foi cancelada antes de qualquer clique."""


def esperar_login(esta_logado: Callable[[], bool], espera_max_s: float = ESPERA_LOGIN_S, passo_s: float = PASSO_LOGIN_S,
                  agora: Callable[[], float] = time.monotonic, dormir: Callable[[float], None] = time.sleep,
                  aviso: Callable[[], None] = lambda: None) -> None:
    """Volta quando `esta_logado()` for True. Se já estiver logado, volta na hora sem esperar. `aviso` é chamado UMA vez, ao
    notar que o login é necessário (a tela mostra "faça login na janela do navegador")."""
    if _confere(esta_logado):
        return
    with em_espera():
        aviso()
        fim = agora() + espera_max_s
        while agora() < fim:
            dormir(passo_s)
            if _confere(esta_logado):
                return
        raise LoginNaoFeito("Login não feito a tempo.")


def _confere(esta_logado: Callable[[], bool]) -> bool:
    try:
        return bool(esta_logado())
    except Exception:                 # leitura que falhou não é "logado": na dúvida continua esperando (nunca age)
        return False
