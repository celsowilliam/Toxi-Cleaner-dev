"""Logo da GC no menu e ícone da janela/.exe: arquivos existem, entram no pacote e o menu respeita o recolhimento."""
import os
import struct

import flet as ft

from app import tema
from tests.toxi.test_shell_submenu import _montar

RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
LOGO = os.path.join(RAIZ, "app", "assets", "logo")


def test_arquivos_do_logo_existem_e_o_ico_tem_varios_tamanhos():
    for nome in ("gc_logo.png", "gc_logo_256.png", "gc_logo_128.png", "gc_logo_64.png", "gc_logo_32.png", "app_icone_gc.ico"):
        assert os.path.getsize(os.path.join(LOGO, nome)) > 0, nome
    dados = open(os.path.join(LOGO, "app_icone_gc.ico"), "rb").read()
    assert dados[:4] == b"\x00\x00\x01\x00" and struct.unpack("<H", dados[4:6])[0] >= 4


def test_janela_usa_o_icone_da_gc_dentro_da_pasta_de_assets():
    page, _ = _montar()
    assert page.window.icon == tema.ICONE_JANELA
    assert os.path.isfile(os.path.join(RAIZ, tema.PASTA_ASSETS, tema.ICONE_JANELA))


def test_menu_mostra_o_emblema_e_o_recolhimento_o_mantem_como_botao_de_expandir():
    page, h = _montar()
    cab = h["menu"].content.controls[0]
    logo = cab.controls[0]
    assert isinstance(logo.content, ft.Image) and logo.content.src_base64   # emblema, não o escudo antigo
    h["definir_menu"]("icones", salvar=False)
    assert logo.visible and logo.tooltip == "Expandir o menu" and logo.on_click is not None
    logo.on_click(None)
    assert h["estado_menu"]["modo"] == "expandido" and logo.on_click is None
    h["definir_menu"]("oculto", salvar=False)
    assert not cab.visible


def test_spec_do_pyinstaller_usa_o_ico_e_embute_a_pasta_de_assets():
    spec = open(os.path.join(RAIZ, "ToxiCleaner.spec"), encoding="utf-8").read()
    assert "app_icone_gc.ico" in spec and '("app/assets", "app/assets")' in spec
