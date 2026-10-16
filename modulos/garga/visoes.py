"""Visões do Garga Intel para a janela única (contrato `criar_visoes(page, ctx)`).

Não toca em janela, tema, título nem faz page.add: só devolve controles. O dono da janela
é app/shell.py; o main() standalone (main.py) segue funcionando como rollback.

Visões: Scanner, Enforcement, Registros, Toxicidade, Alerta (+ `garga.config`, painel da página
Configurações com o Modo Fantasma, `secao_config=True`, sem scroll/expand nem título próprio).

Enforcement, Toxicidade e Alerta são os 3 modos do MESMO formulário, que existe uma só vez.
Cada visão tem o seu próprio contêiner (o shell monta um por visão) e o formulário é levado
para o contêiner da visão exibida em `ao_mostrar` (o Flet remove/readiciona o controle no
mesmo update), ajustando o modo.
"""
import flet as ft

from .core import MODO_ALERTA, MODO_TOXICIDADE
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

_IDS_FORMULARIO = ("garga.enforcement", "garga.toxicidade", "garga.alerta")


def criar_visoes(page: ft.Page, ctx=None):
    """Constrói o Garga e devolve as visões. `ctx` (Contexto do shell) é só guardado; a fila de
    histórico/nuvem segue em nucleo.py (iniciada pelo shell ou pelo main())."""
    app = GargaApp(page, ctx)
    formulario = app.controle_enforcement()
    fechar = app.encerrar  # idempotente: pode ser chamado por qualquer visão

    slots = {vid: ft.Container(expand=True) for vid in _IDS_FORMULARIO}
    slots["garga.enforcement"].content = formulario

    def levar_formulario(vid, modo):
        destino = slots[vid]
        if destino.content is not formulario:
            for s in slots.values():
                if s.content is formulario:
                    s.content = None
            page.update()  # desmonta do contêiner anterior antes de remontar no novo
            destino.content = formulario
        app.mostrar_modo(modo)

    visoes = [
        Visao("garga.scanner", "Scanner", ft.Icons.RADAR, app.controle_scanner(),
              ao_fechar=fechar, ocupado=app.ocupado_scanner, dica="Varredura OSINT e análise de hardware"),
        Visao("garga.enforcement", "Enforcement", ft.Icons.GAVEL, slots["garga.enforcement"],
              ao_mostrar=lambda: levar_formulario("garga.enforcement", None), ao_fechar=fechar,
              ocupado=app.ocupado_enforcement, dica="Ban por smurf, compartilhamento e inversão"),
        Visao("garga.registros", "Registros", ft.Icons.FOLDER_OPEN, app.controle_registros(),
              ao_fechar=fechar, dica="Placar na nuvem, sessão e links"),
        Visao("garga.toxicidade", "Toxicidade", ft.Icons.WARNING_AMBER, slots["garga.toxicidade"],
              ao_mostrar=lambda: levar_formulario("garga.toxicidade", MODO_TOXICIDADE), ao_fechar=fechar,
              ocupado=app.ocupado_enforcement, dica="Punição por toxicidade, com nível por jogador"),
        Visao("garga.alerta", "Alerta", ft.Icons.NOTIFICATIONS_ACTIVE, slots["garga.alerta"],
              ao_mostrar=lambda: levar_formulario("garga.alerta", MODO_ALERTA), ao_fechar=fechar,
              ocupado=app.ocupado_enforcement, dica="Alerta com print enviado ao Drive"),
        Visao("garga.config", "Garga Intel", ft.Icons.TUNE, app.controle_modo_fantasma(),
              ao_fechar=fechar, secao_config=True, dica="Modo Fantasma do robô do Garga"),
    ]
    app.iniciar_servicos()
    return visoes
