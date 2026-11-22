"""Instância única (A5): mutex nomeado do Windows. A segunda abertura só traz a janela para a frente.

A segunda abertura também sinaliza um evento nomeado; a primeira instância, ao ouvir, gera uma chave nova de uso único
(`Tokens.nova_abertura`) e recarrega a janela. Não sobe segundo servidor nem segundo dono do navegador.
"""
from __future__ import annotations

import ctypes
import sys
import threading
from typing import Callable, Optional

from . import config

ERROR_ALREADY_EXISTS = 183
SW_RESTORE = 9
WAIT_OBJECT_0 = 0
_EH_WINDOWS = sys.platform == "win32"


class InstanciaUnica:
    def __init__(self, nome_mutex: str = config.NOME_MUTEX, nome_evento: str = config.NOME_EVENTO_REABRIR,
                 titulo_janela: str = config.TITULO_JANELA):
        self._nome_mutex, self._nome_evento, self._titulo = nome_mutex, nome_evento, titulo_janela
        self._mutex = None
        self._evento = None
        self._parar = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self.sou_a_primeira = False

    def adquirir(self) -> bool:
        """True se esta é a primeira instância. False: já há outra (nada foi aberto aqui)."""
        if not _EH_WINDOWS:           # o app é só Windows; fora dele (CI) não há trava
            self.sou_a_primeira = True
            return True
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.CreateMutexW.restype = ctypes.c_void_p
        k.CreateEventW.restype = ctypes.c_void_p
        self._mutex = k.CreateMutexW(None, False, self._nome_mutex)
        if not self._mutex:
            raise OSError("mutex indisponível")
        ja_existia = ctypes.get_last_error() == ERROR_ALREADY_EXISTS
        self._evento = k.CreateEventW(None, False, False, self._nome_evento)      # auto-reset
        self.sou_a_primeira = not ja_existia
        if ja_existia:
            k.CloseHandle(ctypes.c_void_p(self._mutex))
            self._mutex = None
        return self.sou_a_primeira

    def avisar_a_primeira(self) -> None:
        """Chamado pela 2ª abertura: sinaliza a 1ª (chave nova + recarregar) e traz a janela para a frente."""
        if not _EH_WINDOWS or not self._evento:
            return
        k = ctypes.windll.kernel32
        k.SetEvent(ctypes.c_void_p(self._evento))
        self.trazer_janela_para_frente()

    def trazer_janela_para_frente(self) -> bool:
        if not _EH_WINDOWS:
            return False
        u = ctypes.windll.user32
        hwnd = u.FindWindowW(None, self._titulo)
        if not hwnd:
            return False
        u.ShowWindow(hwnd, SW_RESTORE)
        u.SetForegroundWindow(hwnd)
        return True

    def ouvir_reaberturas(self, ao_reabrir: Callable[[], None]) -> None:
        """Na 1ª instância: chama `ao_reabrir` toda vez que uma 2ª abertura sinaliza."""
        if not _EH_WINDOWS or not self._evento or self._thread is not None:
            return
        k = ctypes.windll.kernel32

        def laco():
            while not self._parar.is_set():
                if k.WaitForSingleObject(ctypes.c_void_p(self._evento), 300) == WAIT_OBJECT_0:
                    try:
                        ao_reabrir()
                    except Exception:
                        pass

        self._thread = threading.Thread(target=laco, name="ReaberturaApp", daemon=True)
        self._thread.start()

    def liberar(self) -> None:
        self._parar.set()
        if self._thread is not None:
            self._thread.join(2)
        if _EH_WINDOWS:
            k = ctypes.windll.kernel32
            for h in (self._mutex, self._evento):
                if h:
                    k.CloseHandle(ctypes.c_void_p(h))
        self._mutex = self._evento = None
