"""Visões do Garga Intel para a janela única (contrato `criar_visoes(page, ctx)`).

Não toca em janela, tema, título nem faz page.add: só devolve controles. O dono da janela
é app/shell.py; o main() standalone (main.py) segue funcionando como rollback.

Visões: Scanner, Enforcement, Registros, Toxicidade, Alerta (+ `garga.config`, um painel para
a página Configurações com o Modo Fantasma, marcado `secao_config=True`).

ATENÇÃO (shell): Enforcement, Toxicidade e Alerta são os 3 modos do MESMO formulário, que
existe uma única vez. As três visões devolvem o MESMO objeto em `controle`; o `ao_mostrar` de
cada uma ajusta o modo. O shell deve montar esse controle uma só vez (identidade do objeto) e
apenas alternar a visibilidade.
"""
from dataclasses import dataclass, field
from typing import Any, Callable, Optional

import flet as ft

from .core import MODO_ALERTA, MODO_TOXICIDADE
from .main import GargaApp

try:  # contrato do shell (Toxico); fora do app unificado usa um equivalente local
    from app.contexto import Visao
except ImportError:  # pragma: no cover - só quando app/contexto.py não existe
    @dataclass
    class Visao:
        id: str
        rotulo: str
        icone: Any
        controle: ft.Control
        ao_mostrar: Optional[Callable[[], None]] = None
        ao_fechar: Optional[Callable[[], None]] = None
        ocupado: Optional[Callable[[], bool]] = None
        acao: Optional[Callable[[], None]] = None
        secao_config: bool = False
        dica: str = ""


def criar_visoes(page: ft.Page, ctx=None):
    """Constrói o Garga e devolve as visões. `ctx` (Contexto do shell) é opcional e só é guardado;
    a fila de histórico/nuvem continua a cargo de nucleo.py (iniciada pelo shell ou pelo main())."""
    app = GargaApp(page, ctx)
    formulario = app.controle_enforcement()  # um só objeto para Enforcement/Toxicidade/Alerta
    fechar = app.encerrar  # idempotente: pode ser chamado por qualquer visão

    visoes = [
        Visao("garga.scanner", "Scanner", ft.Icons.RADAR, app.controle_scanner(),
              ao_fechar=fechar, ocupado=app.ocupado, dica="Varredura OSINT e análise de hardware"),
        Visao("garga.enforcement", "Enforcement", ft.Icons.GAVEL, formulario,
              ao_mostrar=lambda: app.mostrar_modo(None), ao_fechar=fechar,
              ocupado=app.ocupado_enforcement, dica="Ban por smurf, compartilhamento e inversão"),
        Visao("garga.registros", "Registros", ft.Icons.FOLDER_OPEN, app.controle_registros(),
              ao_fechar=fechar, dica="Placar na nuvem, sessão e links"),
        Visao("garga.toxicidade", "Toxicidade", ft.Icons.WARNING_AMBER, formulario,
              ao_mostrar=lambda: app.mostrar_modo(MODO_TOXICIDADE), ao_fechar=fechar,
              ocupado=app.ocupado_enforcement, dica="Punição por toxicidade, com nível por jogador"),
        Visao("garga.alerta", "Alerta", ft.Icons.NOTIFICATIONS_ACTIVE, formulario,
              ao_mostrar=lambda: app.mostrar_modo(MODO_ALERTA), ao_fechar=fechar,
              ocupado=app.ocupado_enforcement, dica="Alerta com print enviado ao Drive"),
        Visao("garga.config", "Garga Intel", ft.Icons.TUNE, app.controle_modo_fantasma(),
              ao_fechar=fechar, secao_config=True, dica="Modo Fantasma do robô do Garga"),
    ]
    app.iniciar_servicos()
    return visoes
