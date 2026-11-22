"""F4: um perfil do navegador, um dono. Mutex nomeado do Windows POR PERFIL, valendo entre processos.

MORA EM `toxigarga_core` (e não em `app_unico`) porque o `core.py` antigo e as automações do Garga importam daqui: se o .exe sair
sem `app_unico`, a trava entre processos não pode sumir em silêncio. Este módulo só usa a biblioteca padrão. `app_unico/perfil_lock.py`
é apenas um re-export, para quem já importava do caminho antigo.

Hoje o Painel antigo (outro processo), o app novo e as automações (Selenium, Playwright, CDP) disputam o mesmo `PerfilGarga`;
o `_lock_navegador` de `modulos/garga/core.py` é um `threading.Lock`, que só vale DENTRO de um processo. Esta reserva soma os
dois: primeiro o mutex entre processos, depois o lock local. Quem não usa esta reserva (o Painel antigo, enquanto ninguém mexer
nele) continua fora da exclusão: ver "Pendente" em app_unico/LEIAME.md.

- O nome do mutex vem do caminho REAL do perfil (minúsculo), então `PerfilGarga` e `PerfilApp` são donos diferentes e o mesmo
  perfil por dois caminhos (atalho, maiúsculas) é um dono só.
- O mutex do Windows é do THREAD que o pegou: `adquirir` e `liberar` têm de ser chamados na mesma thread. Se o processo dono
  morre, o próximo recebe o mutex como "abandonado" e segue (não trava até reiniciar o PC).
- Nunca espera para sempre: `adquirir(espera_s)` devolve False ao fim da espera e quem chamou NÃO mexe no navegador.
"""
from __future__ import annotations

import contextlib
import ctypes
import hashlib
import os
import sys
import threading
import time
from typing import Callable, Optional

_EH_WINDOWS = sys.platform == "win32"
WAIT_OBJECT_0, WAIT_ABANDONED, WAIT_TIMEOUT = 0, 0x80, 0x102
ESPERA_PADRAO_S = 25.0            # mesma espera do `ESPERA_LIBERAR_NAVEGADOR` do core


class PerfilOcupado(Exception):
    """Outro processo (ou outra automação) está com este perfil. Nada foi aberto."""


def nome_do_mutex(perfil: str) -> str:
    real = os.path.realpath(perfil).lower()
    return "Local\\ToxiGargaPerfil." + hashlib.sha1(real.encode("utf-8")).hexdigest()[:20]


class ReservaPerfil:
    def __init__(self, perfil: str, lock_local: Optional[threading.Lock] = None, nome: Optional[str] = None):
        self.perfil = perfil
        self.nome = nome or nome_do_mutex(perfil)
        self._local = lock_local
        self._handle = None
        self._tem_mutex = False
        self._tem_local = False

    def adquirir(self, espera_s: float = ESPERA_PADRAO_S, dormir: Callable[[float], None] = time.sleep) -> bool:
        if _EH_WINDOWS:
            k = ctypes.WinDLL("kernel32", use_last_error=True)
            k.CreateMutexW.restype = ctypes.c_void_p
            self._handle = k.CreateMutexW(None, False, self.nome)
            if not self._handle:
                raise OSError("mutex do perfil indisponível")
            r = k.WaitForSingleObject(ctypes.c_void_p(self._handle), int(max(espera_s, 0) * 1000))
            if r not in (WAIT_OBJECT_0, WAIT_ABANDONED):          # WAIT_ABANDONED: o dono anterior morreu; o mutex é nosso
                k.CloseHandle(ctypes.c_void_p(self._handle))
                self._handle = None
                return False
            self._tem_mutex = True
        if self._local is not None and not self._local.acquire(timeout=max(espera_s, 0)):
            self.liberar()
            return False
        self._tem_local = self._local is not None
        return True

    def liberar(self) -> None:
        if self._tem_local and self._local is not None:
            self._local.release()
        self._tem_local = False
        if _EH_WINDOWS and self._handle:
            k = ctypes.WinDLL("kernel32", use_last_error=True)
            if self._tem_mutex:
                k.ReleaseMutex(ctypes.c_void_p(self._handle))
            k.CloseHandle(ctypes.c_void_p(self._handle))
        self._handle, self._tem_mutex = None, False


@contextlib.contextmanager
def usar_perfil(perfil: str, espera_s: float = ESPERA_PADRAO_S, lock_local: Optional[threading.Lock] = None):
    """`with usar_perfil(pasta):` o corpo só roda com o perfil só seu; ocupado além da espera: PerfilOcupado (nada é aberto)."""
    reserva = ReservaPerfil(perfil, lock_local)
    if not reserva.adquirir(espera_s):
        raise PerfilOcupado("O navegador deste perfil já está em uso por outra automação.")
    try:
        yield reserva
    finally:
        reserva.liberar()
