"""Janela "Ver logs" das automações de punição (Garga e aplicação feita pela Análise).

Mostra as últimas linhas do garga_system.log (segredos já mascarados) com Copiar e Abrir pasta, para o staff não precisar
sair do app quando uma automação falha e pede "ver logs".
"""
import os

import flet as ft

from . import core

LINHAS = 200


def abrir_dialogo_log(page, linhas=LINHAS):
    """Abre o diálogo com o fim do log. Devolve o diálogo (para testes)."""
    texto = core.ultimas_linhas_do_log(linhas) or (
        "O log ainda está vazio. Ele registra a partir da próxima automação (punição, alerta, inversão ou resultado do report).")
    caixa = ft.Column([ft.Text(texto, size=11, font_family="Consolas", selectable=True)], scroll=ft.ScrollMode.AUTO, expand=True)

    def _copiar(e=None):
        page.set_clipboard(texto)

    def _abrir_pasta(e=None):
        try:
            os.makedirs(os.path.dirname(core.LOG_PATH), exist_ok=True)
            os.startfile(os.path.dirname(core.LOG_PATH))   # só existe no Windows
        except Exception:
            pass

    def _fechar(e=None):
        dlg.open = False
        page.update()

    dlg = ft.AlertDialog(
        modal=False, title=ft.Text("Log da automação de punições", weight=ft.FontWeight.BOLD),
        content=ft.Container(caixa, width=860, height=440),
        actions=[ft.TextButton("Copiar", on_click=_copiar), ft.TextButton("Abrir pasta", on_click=_abrir_pasta),
                 ft.TextButton("Fechar", on_click=_fechar)])
    page.open(dlg)
    try:
        caixa.scroll_to(offset=-1, duration=0)   # começa no fim, onde está o erro mais recente
    except Exception:
        pass
    return dlg
