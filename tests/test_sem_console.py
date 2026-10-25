import subprocess
import sys

import pytest

from app import sem_console

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="só no Windows")


def test_processo_filho_nasce_sem_janela_de_console(monkeypatch):
    visto = {}
    monkeypatch.setattr(sem_console, "_instalado", False)
    original = subprocess.Popen.__init__

    def espiao(self, *a, **kw):
        visto.update(kw)

    monkeypatch.setattr(subprocess.Popen, "__init__", espiao)
    sem_console.instalar()                      # embrulha o espião
    try:
        subprocess.Popen(["x"])
        assert visto["creationflags"] & sem_console.CREATE_NO_WINDOW
        subprocess.Popen(["x"], creationflags=sem_console.DETACHED_PROCESS)
        assert not visto["creationflags"] & sem_console.CREATE_NO_WINDOW   # desanexado: não mexe
    finally:
        monkeypatch.setattr(subprocess.Popen, "__init__", original)
