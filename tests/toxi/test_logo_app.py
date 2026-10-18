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


def _botoes(c, acc=None):
    acc = [] if acc is None else acc
    if isinstance(c, ft.IconButton):
        acc.append(c)
    for f in getattr(c, "controls", None) or []:
        _botoes(f, acc)
    f = getattr(c, "content", None)
    if f is not None and not isinstance(f, str):
        _botoes(f, acc)
    return acc


def _visivel(c):
    return c.visible is not False


def _controles_visiveis(h):
    """Botões do cabeçalho que o usuário enxerga (todos os ancestrais visíveis)."""
    cab_exp, cab_ico, btn_abrir, lista = h["menu"].content.controls
    achados = []
    for bloco in (cab_exp, cab_ico, btn_abrir):
        if _visivel(bloco):
            achados += [b for b in _botoes(bloco) if _visivel(b)]
    return {b.tooltip for b in achados}


def test_menu_mostra_o_emblema_do_logo():
    page, h = _montar()
    cab = h["menu"].content.controls[0]
    logo = cab.controls[0]
    assert isinstance(logo.content, ft.Image) and logo.content.src_base64   # emblema, não o escudo antigo


def test_controles_do_menu_estao_sempre_visiveis_nos_tres_estados():
    page, h = _montar()
    h["definir_menu"]("expandido", salvar=False)
    assert {"Recolher o menu (só ícones)", "Ocultar o menu"} <= _controles_visiveis(h)
    h["definir_menu"]("icones", salvar=False)        # regressão: aqui os dois sumiam
    assert {"Expandir o menu", "Ocultar o menu"} <= _controles_visiveis(h)
    h["definir_menu"]("oculto", salvar=False)        # aba fina na borda para reabrir
    assert "Mostrar o menu" in _controles_visiveis(h) and h["menu"].width < 60


def test_controles_do_modo_so_icones_cabem_na_barra_e_funcionam():
    page, h = _montar()
    h["definir_menu"]("icones", salvar=False)
    cab_ico = h["menu"].content.controls[1]
    expandir = next(b for b in _botoes(cab_ico) if b.tooltip == "Expandir o menu")
    ocultar = next(b for b in _botoes(cab_ico) if b.tooltip == "Ocultar o menu")
    ocultar.on_click(None)
    assert h["estado_menu"]["modo"] == "oculto"
    abrir = next(b for b in _botoes(h["menu"].content.controls[2]) if b.tooltip == "Mostrar o menu")
    abrir.on_click(None)
    assert h["estado_menu"]["modo"] == "expandido"
    h["definir_menu"]("icones", salvar=False)
    expandir.on_click(None)
    assert h["estado_menu"]["modo"] == "expandido"


def test_item_do_grupo_nao_tem_tooltip_que_cubra_o_flyout():
    page, h = _montar()
    pais = [p for p in page.overlay if isinstance(p, ft.Container)]
    assert pais and all(getattr(p, "tooltip", None) is None for p in pais)
    # o texto "passe o mouse..." não existe mais em nenhum item do menu
    textos = [b.tooltip for b in _botoes(h["menu"])]
    assert not any("passe o mouse" in (t or "") for t in textos)


def test_spec_do_pyinstaller_usa_o_ico_e_embute_a_pasta_de_assets():
    spec = open(os.path.join(RAIZ, "ToxiCleaner.spec"), encoding="utf-8").read()
    assert "app_icone_gc.ico" in spec and '("app/assets", "app/assets")' in spec
