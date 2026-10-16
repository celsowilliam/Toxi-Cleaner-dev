"""
Ponto de entrada do app unificado (uma janela, dois módulos).

Uso: `python app/main.py` de QUALQUER diretório. Rollback: `python app/main.py --toxi` abre só o
ToxiCleaner (janela própria, como antes). O Garga Intel mantém o próprio atalho enquanto a
janela única não for aprovada. A raiz do projeto entra no sys.path aqui, então `modulos.*`,
`app.*` e `credenciais` (opcional, ignorado no git) resolvem sem depender do cwd.
"""
import os
import sys

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if RAIZ not in sys.path:
    sys.path.insert(0, RAIZ)

import flet as ft  # noqa: E402


def _alvo():
    if "--toxi" in sys.argv:
        from modulos.toxi.toxi_flet import main as main_toxi
        return main_toxi
    from app.shell import main as main_unificado
    return main_unificado


if __name__ == "__main__":
    ft.app(target=_alvo())
