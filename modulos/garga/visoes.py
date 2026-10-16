"""Visões do Garga Intel para a janela única (contrato `criar_visoes(page, ctx)`).

Não toca em janela, tema, título nem faz page.add: só devolve controles. O dono da janela
é app/shell.py; o main() standalone (main.py) segue funcionando como rollback.

Visões: Scanner, Punição (garga.enforcement), Registros (+ `garga.config`, painel da página
Configurações com o Modo Fantasma, `secao_config=True`, sem scroll/expand nem título próprio).

Toxicidade e Alerta NÃO são mais visões: são modos do formulário de Punição, escolhidos no dropdown
'AUTOMAÇÃO DE PUNIÇÕES' (ids garga.toxicidade e garga.alerta deixaram de existir).
"""
import flet as ft

from .main import GargaApp

try:  # contrato do shell (app/contexto.py)
    from app.contexto import Visao
except ImportError:  # pragma: no cover - fora do app unificado
    from dataclasses import dataclass
    from typing import Any, Callable, Optional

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
    """Constrói o Garga e devolve as visões. `ctx` (Contexto do shell) é só guardado; a fila de
    histórico/nuvem segue em nucleo.py (iniciada pelo shell ou pelo main())."""
    app = GargaApp(page, ctx)
    fechar = app.encerrar  # idempotente: pode ser chamado por qualquer visão

    visoes = [
        Visao("garga.scanner", "Scanner", ft.Icons.RADAR, app.controle_scanner(),
              ao_fechar=fechar, ocupado=app.ocupado_scanner, dica="Varredura OSINT e análise de hardware"),
        # Uma tela só: o modo (Ban por Smurf, Compartilhamento, Inversão, Toxicidade, Alerta) é escolhido
        # no dropdown 'AUTOMAÇÃO DE PUNIÇÕES' do formulário.
        Visao("garga.enforcement", "Punição", ft.Icons.GAVEL, app.controle_enforcement(),
              ao_fechar=fechar, ocupado=app.ocupado_enforcement,
              dica="Ban por smurf, compartilhamento, inversão, toxicidade e alerta"),
        Visao("garga.registros", "Registros", ft.Icons.FOLDER_OPEN, app.controle_registros(),
              ao_fechar=fechar, dica="Placar na nuvem, sessão e links"),
        Visao("garga.config", "Garga Intel", ft.Icons.TUNE, app.controle_modo_fantasma(),
              ao_fechar=fechar, secao_config=True, dica="Modo Fantasma do robô do Garga"),
    ]
    app.iniciar_servicos()
    return visoes
