"""
Ponto de entrada do app unificado (janela principal). Por ora abre apenas o módulo ToxiCleaner.

Uso: `python app/main.py` (ou `python -m app.main`) de QUALQUER diretório. A raiz do projeto
entra no sys.path aqui, então `modulos.*` e `credenciais` (opcional, ignorado no git) resolvem
sem depender do cwd. A interface e o robô do ToxiCleaner ficam em modulos/toxi/.
"""
import os
import sys

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if RAIZ not in sys.path:
    sys.path.insert(0, RAIZ)

import flet as ft  # noqa: E402

from modulos.toxi.toxi_flet import main  # noqa: E402

if __name__ == "__main__":
    ft.app(target=main)
