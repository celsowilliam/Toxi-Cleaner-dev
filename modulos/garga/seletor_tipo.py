"""Escolha do tipo de punição: um cartão por tipo, com o nome simples e o que ele faz.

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
from .styles import BG_INPUT, BORDER_COLOR

TIPOS = [
    (MODO_SMURF, "Smurf e punir a principal", "Bane as smurfs e dá cartão na conta principal."),
    (MODO_SMURF_SEM_PUNICAO, "Smurf sem punir a principal", "Bane as smurfs. A principal só recebe uma observação."),
    (MODO_COMPARTILHAMENTO, "Compartilhamento de conta", "Dá cartão nas contas que compartilharam o acesso."),
    (MODO_INVERSAO, "Inverter punição", "Desbane a conta punida, dá cartão nela e bane a outra como smurf."),
    (MODO_TOXICIDADE, "Toxicidade", "Dá cartão ou ban por algo que o jogador disse ou fez."),
    (MODO_ALERTA, "Alerta", "Manda uma mensagem ao jogador, sem punição."),
]
POR_LINHA = 3


def nome_do_tipo(modo):
    return next((nome for chave, nome, _ in TIPOS if chave == modo), modo)


class SeletorTipo:
    """Mesma interface que o Dropdown antigo dava à tela: `value` e `on_change`."""

    def __init__(self, valor):
        self.on_change = None
        self._cards = {modo: self._card(nome, explicacao) for modo, nome, explicacao in TIPOS}
        self.value = valor

    def _card(self, nome, explicacao):
        return ft.Container(
            content=ft.Column([
                ft.Text(nome, size=13, weight=ft.FontWeight.BOLD),
                ft.Text(explicacao, size=12, color=C.WHITE54),
            ], spacing=4),
            height=84, padding=12, border_radius=10,
        )

    @property
    def value(self):
        return self._valor

    @value.setter
    def value(self, modo):
        self._valor = modo
        for chave, card in self._cards.items():
            escolhido = chave == modo
            card.bgcolor = BG_INPUT if escolhido else None
            card.border = ft.border.all(1, C.WHITE54 if escolhido else BORDER_COLOR)

    def _clicar(self, modo):
        if modo != self._valor:
            self.value = modo
            self.on_change()

    def controle(self):
        botoes = [ft.GestureDetector(content=self._cards[modo], expand=True, mouse_cursor=ft.MouseCursor.CLICK,
                                     on_tap=lambda _, m=modo: self._clicar(m)) for modo, _, _ in TIPOS]
        linhas = [ft.Row(botoes[i:i + POR_LINHA], spacing=10) for i in range(0, len(botoes), POR_LINHA)]
        return ft.Container(ft.Column(linhas, spacing=10), padding=ft.padding.only(right=14))   # não fica sob a barra de rolagem
