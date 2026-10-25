"""Alça arrastável da barra lateral: largura livre (fica onde soltar), arrasto em tempo real, clique, estado lembrado e flyout."""
from types import SimpleNamespace
from unittest.mock import MagicMock

import flet as ft
import pytest

from app import menu_arrasto as MA
from app import shell, tema
from tests.toxi.test_shell_submenu import _carregador, _montar, _todos


def test_a_barra_fica_onde_foi_solta_so_esconde_perto_de_zero():
    assert MA.modo_para_largura(300) == "expandido" and MA.modo_para_largura(100) == "expandido"   # sem encaixe em ícones
    assert MA.modo_para_largura(MA.LIMIAR_OCULTO) == "expandido" and MA.modo_para_largura(MA.LIMIAR_OCULTO - 1) == "oculto"
    assert MA.modo_para_largura(0) == "oculto"
    assert MA.LIMIAR_OCULTO < MA.LARGURA_ARRASTO_MIN < tema.LARGURA_MENU_ICONES < MA.LIMIAR_TEXTO < MA.LARGURA_COMPLETA_MIN
    assert MA.texto_visivel(MA.LIMIAR_TEXTO) and not MA.texto_visivel(MA.LIMIAR_TEXTO - 1)


def test_largura_livre_so_e_limitada_pelo_minimo_e_pelo_teto():
    assert MA.limitar_completa(100) == 100 and MA.limitar_completa(300) == 300      # o que o usuário soltou é respeitado
    assert MA.limitar_completa(10) == MA.LARGURA_ARRASTO_MIN
    assert MA.limitar_completa(9999) == MA.LARGURA_COMPLETA_MAX == 560
    assert MA.limitar_completa("lixo") == MA.LARGURA_COMPLETA_MIN
    assert MA.largura_maxima(1600) == 560 and MA.largura_maxima(800) == 480        # 60% da janela
    assert MA.largura_maxima(300) == MA.LARGURA_COMPLETA_MIN_ESTREITA              # nunca abaixo do piso
    assert MA.largura_do_modo("oculto") == 0 and MA.largura_do_modo("icones") == tema.LARGURA_MENU_ICONES


def test_estado_salvo_nunca_confia_no_armazenamento():
    assert MA.estado_salvo("icones", 300) == ("icones", 300)
    assert MA.estado_salvo("qualquer", None) == ("expandido", MA.LARGURA_COMPLETA_MIN)
    assert MA.estado_salvo("expandido", -5)[1] == MA.LARGURA_ARRASTO_MIN
    assert MA.alternar("expandido") == "icones" and MA.alternar("icones") == "expandido" and MA.alternar("oculto") == "expandido"


# ---- a alça no shell ----
def _arrastar(h, *deltas):
    a = h["arrasto"]
    a["inicio"](None)
    for d in deltas:
        a["move"](SimpleNamespace(delta_x=d))
    a["fim"](None)


def test_alca_tem_cursor_de_redimensionar_e_realce_no_hover():
    page, h = _montar()
    alca = h["alca"]
    assert alca.mouse_cursor == ft.MouseCursor.RESIZE_LEFT_RIGHT
    assert h["linha_alca"].bgcolor == tema.BORDER_COLOR
    alca.on_enter(None)
    assert h["linha_alca"].bgcolor == tema.COLOR_ACCENT
    alca.on_exit(None)
    assert h["linha_alca"].bgcolor == tema.BORDER_COLOR


def test_arrastar_redimensiona_em_tempo_real_dentro_dos_limites():
    page, h = _montar()
    a = h["arrasto"]
    a["inicio"](None)
    a["move"](SimpleNamespace(delta_x=40))
    assert h["menu"].width == tema.LARGURA_MENU + 40 and h["estado_menu"]["modo"] == "expandido"
    a["move"](SimpleNamespace(delta_x=900))
    assert h["menu"].width == MA.LARGURA_COMPLETA_MAX == 560           # esticar mais não passa do teto
    a["fim"](None)
    page.client_storage.set.assert_any_call("shell.menu_largura", 560)


def test_arrastar_segue_o_mouse_sem_degraus_e_hide_so_perto_de_zero():
    page, h = _montar()
    a = h["arrasto"]
    a["inicio"](SimpleNamespace(global_x=300))
    for x in (290, 260, 230, 200, 170, 140, 110, 80, 50, 20, 0):          # cada evento: a barra vai exatamente até o mouse
        a["move"](SimpleNamespace(global_x=x))
        assert h["menu"].width == max(0, tema.LARGURA_MENU + x - 300)
        assert h["estado_menu"]["modo"] == "expandido"                  # nenhum encaixe no meio do arrasto
        assert h["menu"].animate is None
    a["fim"](None)
    assert h["estado_menu"]["modo"] == "oculto" and h["menu"].width == 0


def test_ao_soltar_a_barra_fica_exatamente_onde_esta_sem_encaixe():
    page, h = _montar()
    a = h["arrasto"]
    for destino in (120, 180, 275, 410):                               # larguras livres, inclusive bem estreitas
        a["inicio"](SimpleNamespace(global_x=500))
        a["move"](SimpleNamespace(global_x=500 + destino - h["menu"].width))
        a["fim"](None)
        assert h["estado_menu"]["modo"] == "expandido" and h["menu"].width == destino and h["estado_menu"]["largura"] == destino
        assert h["menu"].animate is None                               # nada se mexe depois de soltar
    page.client_storage.set.assert_any_call("shell.menu_largura", 410)


def test_a_barra_nunca_some_por_completo_e_a_alca_reabre():
    page, h = _montar()
    assert MA.LARGURA_ALCA >= MA.LARGURA_MIN_VISIVEL >= 10 and MA.LARGURA_ALCA_OCULTA >= MA.LARGURA_MIN_VISIVEL
    a = h["arrasto"]
    a["inicio"](SimpleNamespace(global_x=300))
    a["move"](SimpleNamespace(global_x=-500))                          # arrastar muito além da borda
    assert h["menu"].width == 0 and h["corpo_alca"].width >= MA.LARGURA_MIN_VISIVEL     # no meio do arrasto
    a["fim"](None)
    assert h["estado_menu"]["modo"] == "oculto" and h["menu"].width + h["corpo_alca"].width >= MA.LARGURA_MIN_VISIVEL
    assert h["corpo_alca"].content is not h["linha_alca"]              # com ícone de arrastar
    assert h["alca"].on_tap is not None and h["alca"].content.tooltip   # clicável, com dica
    h["definir_menu"]("oculto")
    h["alca"].on_tap(None)
    assert h["estado_menu"]["modo"] == "expandido"


def test_rotulos_aparecem_e_somem_com_fade_sem_trocar_visible_nem_quebrar_linha():
    page, h = _montar()
    textos = [c for c in _todos(h["menu"]) if isinstance(c, ft.Text)]
    assert textos and all("nowrap=True" in repr(t) for t in textos if t.value)        # nada quebra de linha durante a animação
    rotulos = [t for t in textos if t.animate_opacity is not None]
    assert len(rotulos) >= 6 and all(t.opacity in (None, 1) for t in rotulos)
    h["definir_menu"]("icones", salvar=False)
    assert all(t.opacity == 0 and t.visible is not False for t in rotulos)
    h["definir_menu"]("expandido", salvar=False)
    assert all(t.opacity == 1 for t in rotulos)
    a = h["arrasto"]                                                   # no arrasto, os rótulos somem ao cruzar o limiar
    a["inicio"](SimpleNamespace(global_x=300))
    a["move"](SimpleNamespace(global_x=300 - 20))
    assert all(t.opacity == 1 for t in rotulos)
    a["move"](SimpleNamespace(global_x=300 - (tema.LARGURA_MENU - MA.LIMIAR_TEXTO + 5)))
    assert all(t.opacity == 0 for t in rotulos)
    a["fim"](None)
    assert h["menu"].width == MA.LIMIAR_TEXTO - 5 and all(t.opacity == 0 for t in rotulos)   # estreita: só ícones, na largura solta


def test_icones_nao_se_mexem_entre_os_modos():
    page, h = _montar()
    def recuos():
        return {id(c): (c.padding.left, c.padding.right) for c in _todos(h["menu"]) if isinstance(c, ft.Container) and c.on_click}
    antes = recuos()
    h["definir_menu"]("icones", salvar=False)
    assert recuos() == antes                                           # mesmo padding: o ícone fica no lugar enquanto a largura anima


def test_clique_na_alca_alterna_completo_e_icones_e_duplo_clique_conta_uma_vez():
    page, h = _montar()
    h["alca"].on_tap(None)
    assert h["estado_menu"]["modo"] == "icones"
    h["alca"].on_tap(None)                                             # segundo toque do duplo clique
    assert h["estado_menu"]["modo"] == "icones"
    h["arrasto"]  # noqa: B018
    h["definir_menu"]("oculto")
    import time
    time.sleep(0.45)
    h["alca"].on_tap(None)                                             # oculta: clique reabre no completo
    assert h["estado_menu"]["modo"] == "expandido"


def test_nao_ha_mais_setinhas_de_recolher_no_menu():
    page, h = _montar()
    botoes = [c for c in _todos(h["menu"]) if isinstance(c, ft.IconButton)]
    assert botoes == []
    assert not any(isinstance(c, ft.Icon) and c.name in (ft.Icons.KEYBOARD_DOUBLE_ARROW_LEFT_ROUNDED,)
                   for c in _todos(h["menu"]))


def test_estado_e_largura_ficam_salvos_e_voltam_ao_reabrir():
    page, h = _montar()
    _arrastar(h, 50)
    page.client_storage.set.assert_any_call("shell.menu", "expandido")
    page.client_storage.set.assert_any_call("shell.menu_largura", tema.LARGURA_MENU + 50)
    p2 = MagicMock()
    p2.overlay = []
    valores = {"shell.menu": "expandido", "shell.menu_largura": 130}
    p2.client_storage.get.side_effect = lambda k: valores.get(k)
    h2 = shell.montar(p2, carregador=_carregador)
    assert h2["menu"].width == 130 and h2["estado_menu"]["modo"] == "expandido"       # largura livre volta como estava
    valores.update({"shell.menu": "oculto", "shell.menu_largura": "lixo"})
    p3 = MagicMock()
    p3.overlay = []
    p3.client_storage.get.side_effect = lambda k: valores.get(k)
    h3 = shell.montar(p3, carregador=_carregador)
    assert h3["menu"].width == 0 and h3["estado_menu"]["largura"] == MA.LARGURA_COMPLETA_MIN   # valor inválido não quebra


def test_janela_pequena_limita_a_largura_do_menu_completo():
    page = MagicMock()
    page.overlay = []
    page.width = 700
    page.client_storage.get.side_effect = lambda k: {"shell.menu": "expandido", "shell.menu_largura": 560}.get(k)
    h = shell.montar(page, carregador=_carregador)
    assert h["menu"].width == MA.largura_maxima(700) == 420            # valor salvo maior que o máximo atual: reduz
    page.width = 1600
    h["definir_menu"]("expandido", largura=310)
    assert h["menu"].width == 310
    page.width = 500
    page.on_resized(None)                                              # janela encolhida: o menu acompanha
    assert h["menu"].width == MA.largura_maxima(500) == 300
    page.width = 1600
    h["definir_menu"]("expandido", largura=9999)
    assert h["menu"].width == 560


def test_clique_na_alca_volta_do_so_icones_com_largura_que_cabe_o_texto():
    page, h = _montar()
    _arrastar(h, -150)                                                 # largura livre estreita (86 px): só ícones
    assert h["menu"].width == tema.LARGURA_MENU - 150 and not MA.texto_visivel(h["menu"].width)
    h["alca"].on_tap(None)                                             # -> só ícones
    assert h["estado_menu"]["modo"] == "icones"
    import time
    time.sleep(0.45)
    h["alca"].on_tap(None)                                             # volta: usa uma largura em que os rótulos cabem
    assert h["estado_menu"]["modo"] == "expandido" and MA.texto_visivel(h["menu"].width)


def test_flyout_do_devolver_rp_mostra_icone_e_rotulo_mesmo_com_a_barra_em_icones():
    page, h = _montar()
    h["definir_menu"]("icones", salvar=False)
    flyout = page.overlay[0]
    textos = {t.value: t.visible for t in _todos(flyout) if isinstance(t, ft.Text)}
    assert textos.get("Devolver RP") is not False and textos["Por partida"] is not False and textos["Por jogador"] is not False
    assert all(not isinstance(c, ft.Container) or c.tooltip is None for c in _todos(flyout))   # sem tooltip cobrindo
    icones = [c for c in _todos(flyout) if isinstance(c, ft.Icon)]
    assert len(icones) >= 2


# ---- desempenho/fluidez do arrasto: cada evento move a barra, sem limite de taxa e sem tocar na página ----
def test_arrasto_cada_evento_aplica_a_posicao_do_mouse_sem_limite_de_taxa():
    import time
    page, h = _montar()
    contagem = {"menu": 0}
    h["menu"].update = lambda: contagem.__setitem__("menu", contagem["menu"] + 1)
    page.update.reset_mock()
    a = h["arrasto"]
    t0 = time.perf_counter()
    a["inicio"](SimpleNamespace(global_x=300))
    for i in range(200):
        a["move"](SimpleNamespace(global_x=300 + (i % 40)))
    gasto = time.perf_counter() - t0
    assert contagem["menu"] == 200 and h["arrasto_estado"]["atualizacoes"] == 200   # nenhum evento é descartado
    assert page.update.call_count == 0                                 # nunca a página inteira durante o arrasto
    assert h["menu"].width == tema.LARGURA_MENU + 39                   # termina exatamente onde o mouse está
    assert gasto < 0.5
    page.client_storage.set.reset_mock()
    a["fim"](None)
    assert page.client_storage.set.call_count == 2                     # persiste uma única vez, ao soltar


def test_alca_pede_todos_os_eventos_de_arrasto_ao_cliente():
    page, h = _montar()
    assert h["alca"].drag_interval == 0
