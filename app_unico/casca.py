"""Casca PyWebView: janela única apontando para o servidor local. O import do `webview` é tardio (testes não abrem janela)."""
from __future__ import annotations

import os
import webbrowser
from typing import Callable, Optional

from . import config


def identificar_na_barra() -> None:
    """Nome próprio na barra de tarefas, para o ícone ser o do app e não o do Python."""
    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(config.ID_NA_BARRA)
    except (AttributeError, OSError):
        pass                                             # fora do Windows


class Casca:
    def __init__(self, titulo: str = config.TITULO_JANELA):
        self.titulo = titulo
        self._janela = None

    def abrir(self, url: str, ao_fechar: Optional[Callable[[], None]] = None) -> None:
        """Abre a janela e BLOQUEIA até ela fechar. O armazenamento da página (localStorage) fica em %LOCALAPPDATA%."""
        import webview                                   # pywebview

        identificar_na_barra()
        pasta = os.path.join(config.pasta_dados(), "webview")
        os.makedirs(pasta, exist_ok=True)
        self._janela = webview.create_window(self.titulo, url, width=1360, height=860, min_size=(960, 600))
        if ao_fechar is not None:
            self._janela.events.closed += ao_fechar
        icone = config.ICONE if os.path.isfile(config.ICONE) else None
        webview.start(private_mode=False, storage_path=pasta, icon=icone)

    def recarregar(self, url: str) -> None:
        """Chamada pela 2ª abertura (instância única): chave nova, mesma janela."""
        if self._janela is not None:
            self._janela.load_url(url)


def abrir_no_navegador_padrao(url: str) -> None:
    """Só para desenvolvimento (`--navegador`): a casca real é a janela do PyWebView."""
    webbrowser.open(url)
