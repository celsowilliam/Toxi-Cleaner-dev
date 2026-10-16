"""
Ponto de entrada do GC ToxiCleaner (usado por `python app.py`, pelo build.bat e pelo .spec).

A interface e o robô ficam em toxi_flet.py. O protótipo antigo está em legado/.
"""
import flet as ft

from toxi_flet import main

if __name__ == "__main__":
    ft.app(target=main)
