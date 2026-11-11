"""Tipo de punição: o menu lateral escolhe a categoria e, em Smurf, a tela lista as três opções.

O valor continua sendo o MODO_* do motor, que também fica gravado nos registros; aqui muda só o que o staff lê.
"""
import flet as ft
from flet import Colors as C

from .core import (
    MODO_ALERTA,
    MODO_COMPARTILHAMENTO,
    MODO_INVERSAO,
    MODO_SMURF,
    MODO_SMURF_SEM_PUNICAO,
    MODO_TOXICIDADE,
)
from .styles import DROPDOWN_STYLE

COR_RADIO = "#D4D4D4"

TIPOS = [
    (MODO_SMURF, "Smurf e punir a principal", "Bane as smurfs e dá cartão na conta principal."),
    (MODO_SMURF_SEM_PUNICAO, "Smurf sem punir a principal", "Bane as smurfs. A principal só recebe uma observação."),
    (MODO_COMPARTILHAMENTO, "Compartilhamento de conta", "Dá cartão nas contas que compartilharam o acesso."),
    (MODO_INVERSAO, "Inverter punição", "Desbane a conta punida, dá cartão nela e bane a outra como smurf."),
    (MODO_TOXICIDADE, "Toxicidade", "Dá cartão ou ban por algo que o jogador disse ou fez."),
    (MODO_ALERTA, "Alerta", "Manda uma mensagem ao jogador, sem punição."),
]
OPCOES_SMURF = [
    (MODO_SMURF, "Punir a principal"),
    (MODO_SMURF_SEM_PUNICAO, "Sem punir a principal"),
    (MODO_INVERSAO, "Inverter punição"),
]
GRUPO_SMURF = "Smurf"
CATEGORIAS = [
    (GRUPO_SMURF, None),
    ("Compartilhamento", MODO_COMPARTILHAMENTO),
    ("Toxicidade", MODO_TOXICIDADE),
    ("Alerta", MODO_ALERTA),
]
_MODOS_SMURF = {modo for modo, _ in OPCOES_SMURF}


def nome_do_tipo(modo):
    return next((nome for chave, nome, _ in TIPOS if chave == modo), modo)


def _explicacao(modo):
    return next((texto for chave, _, texto in TIPOS if chave == modo), "")


def _categoria(modo):
    if modo in _MODOS_SMURF:
        return GRUPO_SMURF
    return next(nome for nome, chave in CATEGORIAS if chave == modo)


class SeletorTipo:
    """Mesma interface que o Dropdown antigo dava à tela: `value` e `on_change`."""

    def __init__(self, valor):
        self.on_change = None
        self.travado = lambda: False      # o app liga: com o robô punindo, o tipo não troca
        self.ao_bloquear = None
        self._ultimo_smurf = MODO_SMURF
        self.titulo = ft.Text(size=18, weight=ft.FontWeight.BOLD)
        self.explicacao = ft.Text(_explicacao(valor), size=13, color=C.WHITE54)
        self.opcoes = ft.RadioGroup(
            content=ft.Column([self._opcao(modo, nome) for modo, nome in OPCOES_SMURF], spacing=10),
            on_change=self._mudou_opcao,
        )
        # Só no modo standalone (rollback), que não tem o menu lateral do app
        self.menu = ft.Dropdown(options=[ft.dropdown.Option(nome) for nome, _ in CATEGORIAS], width=250,
                                on_change=lambda e: self.ir_para(e.control.value), **DROPDOWN_STYLE)
        self.value = valor

    def _opcao(self, modo, nome):
        return ft.Column([
            ft.Radio(value=modo, label=nome, active_color=COR_RADIO, fill_color=COR_RADIO),
            ft.Container(ft.Text(_explicacao(modo), size=12, color=C.WHITE54), padding=ft.padding.only(left=40)),
        ], spacing=0)

    @property
    def value(self):
        return self._valor

    @value.setter
    def value(self, modo):
        categoria = _categoria(modo)     # modo fora da lista falha aqui: a tela nunca mostra um e executa outro
        self._valor = modo
        em_smurf = categoria == GRUPO_SMURF
        if em_smurf:
            self._ultimo_smurf = modo
            self.opcoes.value = modo
        self.titulo.value = categoria
        self.menu.value = categoria
        self.opcoes.visible = em_smurf
        self.explicacao.visible = not em_smurf
        self.explicacao.value = _explicacao(modo)

    def _escolher(self, modo):
        if modo != self._valor and self.travado():
            self.value = self._valor          # desfaz a marcação na tela: o que está rodando continua o que aparece
            if self.ao_bloquear:
                self.ao_bloquear()
            return
        if modo != self._valor:
            self.value = modo
            self.on_change()

    def ir_para(self, categoria):
        """Abre a categoria; em Smurf, volta para a última opção usada."""
        self._escolher(self._ultimo_smurf if categoria == GRUPO_SMURF else dict(CATEGORIAS)[categoria])

    def _mudou_opcao(self, e):
        self._escolher(self.opcoes.value)

    def controle(self, com_menu=False):
        itens = [self.menu] if com_menu else []
        return ft.Column(itens + [self.titulo, self.explicacao, self.opcoes], spacing=10)
