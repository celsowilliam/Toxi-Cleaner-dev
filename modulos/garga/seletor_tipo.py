"""Escolha do tipo de punição: Smurf, Compartilhamento, Toxicidade ou Alerta. Smurf abre as suas três opções.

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
from .styles import BORDER_COLOR

COR_ESCOLHIDO = "#4A4A4A"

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


def _categoria(modo):
    return GRUPO_SMURF if modo in _MODOS_SMURF else next((nome for nome, chave in CATEGORIAS if chave == modo), GRUPO_SMURF)


def _seletor(opcoes, ao_mudar):
    return ft.SegmentedButton(
        segments=[ft.Segment(value=valor, label=ft.Text(texto, size=13)) for valor, texto in opcoes],
        selected={opcoes[0][0]}, allow_multiple_selection=False, allow_empty_selection=False,
        show_selected_icon=False, on_change=ao_mudar,
        style=ft.ButtonStyle(bgcolor={ft.ControlState.SELECTED: COR_ESCOLHIDO, ft.ControlState.DEFAULT: C.TRANSPARENT}, side=ft.BorderSide(1, BORDER_COLOR),
                             shape=ft.RoundedRectangleBorder(radius=8)),
    )


class SeletorTipo:
    """Mesma interface que o Dropdown antigo dava à tela: `value` e `on_change`."""

    def __init__(self, valor):
        self.on_change = None
        self._ultimo_smurf = MODO_SMURF
        self.categoria = _seletor([(nome, nome) for nome, _ in CATEGORIAS], self._mudou_categoria)
        self.opcao_smurf = _seletor(OPCOES_SMURF, self._mudou_opcao)
        self.explicacao = ft.Text(size=12, color=C.WHITE54)
        self.value = valor

    @property
    def value(self):
        return self._valor

    @value.setter
    def value(self, modo):
        self._valor = modo
        em_smurf = modo in _MODOS_SMURF
        if em_smurf:
            self._ultimo_smurf = modo
            self.opcao_smurf.selected = {modo}
        self.categoria.selected = {_categoria(modo)}
        self.opcao_smurf.visible = em_smurf
        self.explicacao.value = next((texto for chave, _, texto in TIPOS if chave == modo), "")

    def _escolher(self, modo):
        if modo != self._valor:
            self.value = modo
            self.on_change()

    def escolher_categoria(self, nome):
        self._escolher(self._ultimo_smurf if nome == GRUPO_SMURF else dict(CATEGORIAS)[nome])

    def _mudou_categoria(self, e):
        self.escolher_categoria(next(iter(self.categoria.selected)))

    def _mudou_opcao(self, e):
        self._escolher(next(iter(self.opcao_smurf.selected)))

    def controle(self):
        return ft.Column([self.categoria, self.opcao_smurf, self.explicacao], spacing=10)
