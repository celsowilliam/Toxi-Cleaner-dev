"""Contrato entre o shell (app/shell.py) e os módulos (modulos/<m>/visoes.py).

Cada módulo expõe `criar_visoes(page, ctx) -> list[Visao]` e NÃO mexe em janela, tema, título
nem faz page.add: só devolve controles. O shell lê as visões por atributos (getattr com padrão),
então um módulo que defina a própria classe `Visao` com os campos básicos também funciona.
"""
from __future__ import annotations

import logging
import os
from dataclasses import dataclass, field
from typing import Any, Callable, Optional

import flet as ft

RAIZ_PROJETO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@dataclass
class Visao:
    id: str                      # único, com prefixo do módulo: "toxi.triagem", "garga.scanner"
    rotulo: str                  # texto do item de menu
    icone: Any                   # ft.Icons.*
    controle: ft.Control         # a tela; fica MONTADA, o shell só alterna a visibilidade
    ao_mostrar: Optional[Callable[[], None]] = None   # chamado quando a visão passa a ser exibida
    ao_fechar: Optional[Callable[[], None]] = None    # para threads/navegadores com segurança
    # Extras opcionais (aditivos; ignorados se ausentes):
    ocupado: Optional[Callable[[], bool]] = None      # True se há robô rodando (aviso ao fechar)
    acao: Optional[Callable[[], None]] = None         # item de menu que executa algo em vez de trocar de tela
    secao_config: bool = False                        # True: vai para a página Configurações, não para o menu
    dica: str = ""                                    # tooltip do item de menu
    grupo_menu: str = ""                              # visões com o mesmo grupo viram UM item com sub-opções
    icone_grupo: Any = None                           # ícone do item do grupo (padrão: o da primeira visão)
    tela_de: str = ""                                 # item de menu que abre a tela de outra visão; o ao_mostrar ajusta o conteúdo
    # Aba de uma página do shell (ex.: aba_de="historico"): sem item próprio no menu; a tela aparece como aba
    # da página e o id continua valendo em mostrar(id). `badge` devolve um número (ou None) para o contador.
    aba_de: str = ""
    rotulo_aba: str = ""
    icone_aba: Any = None
    ordem_aba: int = 0
    badge: Optional[Callable[[], Optional[int]]] = None


@dataclass
class Contexto:
    """Serviços compartilhados criados pelo shell. Campos None = serviço ainda não disponível."""
    config: Any = None           # configuração em camadas (toxigarga_core.config)
    cofre: Any = None            # cofre de segredos (toxigarga_core.secrets)
    fila_historico: Any = None   # fila de envio do histórico (toxigarga_core.history)
    nuvem: Any = None            # cliente do canal compartilhado (Supabase etc.)
    navegar: Any = None          # navegar(id_da_visao): o shell troca de tela (ex.: da Análise para o Devolver RP)
    log: logging.Logger = field(default_factory=lambda: logging.getLogger("toxigarga.app"))
    raiz: str = RAIZ_PROJETO
