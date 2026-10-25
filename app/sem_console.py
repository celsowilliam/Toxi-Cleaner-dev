"""Nenhum cmd/terminal pode aparecer no app: todo processo filho (driver do Edge, node do Playwright, taskkill,
powershell, attrib) nasce sem janela de console. Instalado uma vez na abertura (`instalar()`)."""
import subprocess
import sys

CREATE_NO_WINDOW = 0x08000000
DETACHED_PROCESS = 0x00000008
CREATE_NEW_CONSOLE = 0x00000010

_instalado = False


def instalar():
    global _instalado
    if _instalado or sys.platform != "win32":
        return
    original = subprocess.Popen.__init__

    def __init__(self, *args, **kwargs):
        flags = kwargs.get("creationflags", 0) or 0
        if not flags & (DETACHED_PROCESS | CREATE_NEW_CONSOLE):
            kwargs["creationflags"] = flags | CREATE_NO_WINDOW
        original(self, *args, **kwargs)

    subprocess.Popen.__init__ = __init__
    _instalado = True
