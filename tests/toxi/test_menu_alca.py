"""Alça arrastável da barra lateral: limiares de snap, arrasto em tempo real, clique, estado lembrado e flyout com rótulos."""
from types import SimpleNamespace
from unittest.mock import MagicMock

import flet as ft
import pytest

from app import menu_arrasto as MA
from app import shell, tema
from tests.toxi.test_shell_submenu import _carregador, _montar, _todos


# ---- regras puras ----
def test_limiares_de_snap():
    assert MA.modo_para_largura(300) == "expandido" and MA.modo_para_largura(MA.LIMIAR_ICONES) == "expandido"
    assert MA.modo_para_largura(MA.LIMIAR_ICONES - 1) == "icones" and MA.modo_para_largura(MA.LIMIAR_OCULTO) == "icones"
    assert MA.modo_para_largura(MA.LIMIAR_OCULTO - 1) == "oculto" and MA.modo_para_largura(0) == "oculto"
    assert MA.LIMIAR_OCULTO < tema.LARGURA_MENU_ICONES < MA.LIMIAR_ICONES < MA.LARGURA_COMPLETA_MIN


def test_largura_completa_respeita_minimo_maximo_e_janela_estreita():
    assert MA.limitar_completa(100) == MA.LARGURA_COMPLETA_MIN and MA.limitar_completa(9999) == MA.LARGURA_COMPLETA_MAX == 320
    assert MA.limitar_completa(300) == 300 and MA.limitar_completa("lixo") == MA.LARGURA_COMPLETA_MIN
    assert MA.limitar_completa(9999, 1600) == 320                       # janela grande: vale o teto de 320
    assert MA.limitar_completa(9999, 1040) == 320 and MA.largura_maxima(1040) == 320   # 35% = 364 > 320
    assert MA.largura_maxima(800) == 200 and MA.limitar_completa(9999, 800) == 200     # janela estreita: ainda menor
    assert MA.largura_maxima(700) == 200                               # nunca abaixo do mínimo da janela estreita
    for larg in (700, 800, 1040, 1280, 1920):                          # o conteúdo principal sempre tem espaço utilizável
        assert larg - MA.largura_maxima(larg) >= min(MA.LARGURA_CONTEUDO_MIN, larg - MA.LARGURA_COMPLETA_MIN_ESTREITA)
        assert MA.largura_maxima(larg) <= max(MA.LARGURA_COMPLETA_MIN_ESTREITA, int(larg * MA.FRACAO_JANELA_MAX))
    assert MA.largura_do_modo("oculto") == 0 and MA.largura_do_modo("icones") == tema.LARGURA_MENU_ICONES


def test_estado_salvo_nunca_confia_no_armazenamento():
    assert MA.estado_salvo("icones", 300) == ("icones", 300)
    assert MA.estado_salvo("qualquer", None) == ("expandido", MA.LARGURA_COMPLETA_MIN)
    assert MA.estado_salvo("expandido", -5)[1] == MA.LARGURA_COMPLETA_MIN
    assert MA.alternar("expandido") == "icones" and MA.alternar("icones") == "expandido" and MA.alternar("oculto") == "expandido"


# ---- a alça no shell ----
@pytest.fixture(autouse=True)
def _sem_throttle_nos_testes_de_logica(request, monkeypatch):
    if "desempenho" not in request.node.name:
        monkeypatch.setattr(shell, "INTERVALO_ARRASTO_S", 0.0)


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
    a["move"](SimpleNamespace(delta_x=500))
    assert h["menu"].width == MA.LARGURA_COMPLETA_MAX == 320           # esticar mais não passa do teto
    a["fim"](None)
    page.client_storage.set.assert_any_call("shell.menu_largura", 320)


def test_arrastar_para_a_esquerda_encaixa_em_icones_depois_oculta_e_volta():
    page, h = _montar()
    a = h["arrasto"]
    a["inicio"](None)
    a["move"](SimpleNamespace(delta_x=-(tema.LARGURA_MENU - MA.LIMIAR_ICONES + 1)))
    assert h["estado_menu"]["modo"] == "icones" and h["menu"].width == tema.LARGURA_MENU_ICONES   # snap
    a["move"](SimpleNamespace(delta_x=-(MA.LIMIAR_ICONES - MA.LIMIAR_OCULTO + 1)))
    assert h["estado_menu"]["modo"] == "oculto" and h["menu"].width == 0
    assert h["corpo_alca"].width == MA.LARGURA_ALCA_OCULTA            # a aba fina continua na borda
    a["move"](SimpleNamespace(delta_x=MA.LIMIAR_ICONES + 10))         # arrastar de volta expande
    assert h["estado_menu"]["modo"] == "expandido" and h["menu"].width >= tema.LARGURA_MENU
    a["fim"](None)


def test_snap_anima_e_o_arrasto_livre_nao():
    page, h = _montar()
    a = h["arrasto"]
    a["inicio"](None)
    a["move"](SimpleNamespace(delta_x=30))
    assert h["menu"].animate is None                                   # em tempo real, sem atraso
    a["move"](SimpleNamespace(delta_x=-200))                           # cruza o limiar: encaixe animado
    assert h["menu"].animate is not None and h["estado_menu"]["modo"] == "icones"
    a["fim"](None)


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
    valores = {"shell.menu": "expandido", "shell.menu_largura": 300}
    p2.client_storage.get.side_effect = lambda k: valores.get(k)
    h2 = shell.montar(p2, carregador=_carregador)
    assert h2["menu"].width == 300 and h2["estado_menu"]["modo"] == "expandido"
    valores.update({"shell.menu": "oculto", "shell.menu_largura": "lixo"})
    p3 = MagicMock()
    p3.overlay = []
    p3.client_storage.get.side_effect = lambda k: valores.get(k)
    h3 = shell.montar(p3, carregador=_carregador)
    assert h3["menu"].width == 0 and h3["estado_menu"]["largura"] == MA.LARGURA_COMPLETA_MIN   # valor inválido não quebra


def test_janela_estreita_limita_a_largura_do_menu_completo():
    page = MagicMock()
    page.overlay = []
    page.width = 700
    page.client_storage.get.side_effect = lambda k: {"shell.menu": "expandido", "shell.menu_largura": 600}.get(k)
    h = shell.montar(page, carregador=_carregador)
    assert h["menu"].width == MA.largura_maxima(700) == 200            # valor salvo maior que o máximo atual: reduz
    page.width = 1600
    h["definir_menu"]("expandido", largura=310)
    assert h["menu"].width == 310
    page.width = 800
    page.on_resized(None)                                              # janela encolhida: o menu acompanha
    assert h["menu"].width == MA.largura_maxima(800)
    page.width = 1600
    h["definir_menu"]("expandido", largura=9999)
    assert h["menu"].width == 320


def test_flyout_do_devolver_rp_mostra_icone_e_rotulo_mesmo_com_a_barra_em_icones():
    page, h = _montar()
    h["definir_menu"]("icones", salvar=False)
    flyout = page.overlay[0]
    textos = {t.value: t.visible for t in _todos(flyout) if isinstance(t, ft.Text)}
    assert textos.get("Devolver RP") is not False and textos["Por partida"] is not False and textos["Por jogador"] is not False
    assert all(not isinstance(c, ft.Container) or c.tooltip is None for c in _todos(flyout))   # sem tooltip cobrindo
    icones = [c for c in _todos(flyout) if isinstance(c, ft.Icon)]
    assert len(icones) >= 2


# ---- desempenho do arrasto: leve, coalescido e sem tocar na página ----
def test_arrasto_desempenho_200_eventos_em_rajada_geram_poucas_atualizacoes():
    import time
    page, h = _montar()
    contagem = {"menu": 0}
    h["menu"].update = lambda: contagem.__setitem__("menu", contagem["menu"] + 1)
    page.update.reset_mock()
    a = h["arrasto"]
    t0 = time.perf_counter()
    a["inicio"](SimpleNamespace(global_x=300))
    for i in range(200):                                              # rajada: todos dentro da mesma janela de 33 ms
        a["move"](SimpleNamespace(global_x=300 + (i % 40), delta_x=1))
    gasto = time.perf_counter() - t0
    assert page.update.call_count == 0                                 # nunca a página inteira durante o arrasto
    assert contagem["menu"] <= 3 and h["arrasto_estado"]["atualizacoes"] <= 3
    assert gasto < 0.5
    a["fim"](None)
    assert page.update.call_count <= 2                                 # só ao soltar (assentamento + persistência)


def test_arrasto_desempenho_eventos_espalhados_respeitam_30hz_e_nao_persistem_no_meio():
    import time
    page, h = _montar()
    contagem = {"menu": 0}
    h["menu"].update = lambda: contagem.__setitem__("menu", contagem["menu"] + 1)
    page.client_storage.set.reset_mock()
    a = h["arrasto"]
    a["inicio"](SimpleNamespace(global_x=0))
    t0 = time.perf_counter()
    for i in range(200):
        a["move"](SimpleNamespace(global_x=i % 70))                     # vai e volta dentro do modo completo
        time.sleep(0.002)
    decorrido = time.perf_counter() - t0
    assert contagem["menu"] <= int(decorrido * 30) + 3                # no máximo ~30 por segundo
    assert page.client_storage.set.call_count == 0                    # nada de I/O durante o arrasto
    assert h["menu"].animate is None                                  # sem animação a cada pixel
    a["fim"](None)
    assert page.client_storage.set.call_count == 2 and h["menu"].animate is not None   # persiste e anima só ao soltar


def test_arrasto_usa_a_posicao_absoluta_do_mouse_e_o_ultimo_evento_pendente_nao_se_perde():
    page, h = _montar()
    a = h["arrasto"]
    a["inicio"](SimpleNamespace(global_x=500))
    a["move"](SimpleNamespace(global_x=520))                           # aplica
    shell.INTERVALO_ARRASTO_S = 10.0                                   # a partir daqui tudo é coalescido
    try:
        a["move"](SimpleNamespace(global_x=540))                       # fica pendente
        assert h["menu"].width == tema.LARGURA_MENU + 20
        a["fim"](None)                                                 # soltar aplica o último valor
    finally:
        shell.INTERVALO_ARRASTO_S = 1 / 30
    assert h["menu"].width == tema.LARGURA_MENU + 40


def test_desempenho_alca_pede_ao_cliente_para_limitar_os_eventos_de_arrasto():
    page, h = _montar()
    assert h["alca"].drag_interval and 16 <= h["alca"].drag_interval <= 50
