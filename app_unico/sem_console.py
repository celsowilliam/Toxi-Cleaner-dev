"""Nenhuma janela preta (ordem do Celso, 30/11/2026). Aberto por `pythonw`, o app não tem console, e cada filho de console
(ffmpeg, taskkill, attrib, PowerShell, o driver do navegador) abriria um. Vale para o processo inteiro; programa com janela
(navegador, Explorer) não muda. Chamado só pelo `__main__`, ao abrir o app.
"""
from __future__ import annotations

import os
import subprocess

CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)


def aplicar() -> bool:
    """Idempotente. Usa a mesma marca do `pastas.py` do Replay, para os dois não se empilharem."""
    if os.name != "nt" or getattr(subprocess.Popen, "_sem_janela", False):
        return False
    original = subprocess.Popen.__init__

    def sem_janela(self, *args, **kw):
        kw["creationflags"] = kw.get("creationflags", 0) | CREATE_NO_WINDOW
        original(self, *args, **kw)

    subprocess.Popen.__init__ = sem_janela
    subprocess.Popen._sem_janela = True
    return True
