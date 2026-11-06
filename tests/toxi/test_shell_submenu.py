"""Item de menu com sub-opções (Devolver RP): expansão ao clicar e, só com ícones, flyout ao passar o mouse. Página falsa."""
import time
from types import SimpleNamespace
from unittest.mock import MagicMock

import flet as ft

from app import shell
from app.contexto import Visao


def _visoes_falsas(page, ctx):
    mk = lambda i, r: Visao(id=i, rotulo=r, icone=ft.Icons.PAID_ROUNDED, controle=ft.Container(),
                            grupo_menu="Devolver RP", icone_grupo=ft.Icons.PAID_ROUNDED)
    return [Visao(id="toxi.triagem", rotulo="Triagem", icone=ft.Icons.FACT_CHECK_ROUNDED, controle=ft.Container()),
            mk("toxi.rp_partida", "Por partida"), mk("toxi.rp_jogador", "Por jogador")]


def _carregador(page, ctx):
    return {"toxi": {"titulo": "TOXICLEANER", "visoes": _visoes_falsas(page, ctx), "erro": None},
            "garga": {"titulo": "GARGA", "visoes": [], "erro": "teste"}}


def _montar():
    page = MagicMock()
    page.overlay = []
    h = shell.montar(page, carregador=_carregador)
    return page, h


def _todos(c, acc=None):
    acc = [] if acc is None else acc
    acc.append(c)
    for attr in ("controls",):
        for f in getattr(c, attr, None) or []:
            _todos(f, acc)
    f = getattr(c, "content", None)
    if f is not None and not isinstance(f, str):
        _todos(f, acc)
    return acc


def test_grupo_vira_um_unico_item_com_duas_subopcoes_nos_dois_lugares():
    page, h = _montar()
    detectores = [c for c in _todos(h["menu"]) if isinstance(c, ft.GestureDetector)]
    assert len(detectores) == 1                         # só "Devolver RP" tem sub-opções
    assert len(page.overlay) == 1                       # o flyout fica no overlay da página
    assert len(h["itens"]["toxi.rp_partida"]) == 2      # item no menu expansível + item no flyout
    assert len(h["itens"]["toxi.rp_jogador"]) == 2
    assert "toxi.rp_partida" in h["envoltorios"] and "toxi.rp_jogador" in h["envoltorios"]


def test_menu_completo_nao_abre_flyout_junto_com_as_opcoes_expandidas():
    page, h = _montar()
    det = [c for c in _todos(h["menu"]) if isinstance(c, ft.GestureDetector)][0]
    det.content.on_click(None)
    det.on_enter(SimpleNamespace(global_y=320, local_y=18))
    assert page.overlay[0].visible is False


def test_mouse_sobre_o_item_abre_o_flyout_alinhado_e_sair_fecha():
    page, h = _montar()
    h["definir_menu"]("icones")
    det = [c for c in _todos(h["menu"]) if isinstance(c, ft.GestureDetector)][0]
    flyout = page.overlay[0]
    assert flyout.visible is False
    det.on_enter(SimpleNamespace(global_y=320, local_y=18))
    assert flyout.visible is True and flyout.top == 296   # alinhado ao topo do item (menos uma folga)
    det.on_exit(None)
    assert flyout.visible is True                          # tolerância para o mouse chegar ao flyout
    flyout.on_hover(SimpleNamespace(data="true"))          # o mouse entrou no flyout: cancela o fechamento
    time.sleep(0.4)
    assert flyout.visible is True
    flyout.on_hover(SimpleNamespace(data="false"))
    time.sleep(0.5)
    assert flyout.visible is False


def test_clicar_no_item_expande_e_recolhe_as_opcoes_abaixo():
    page, h = _montar()
    coluna = [c for c in _todos(h["menu"]) if isinstance(c, ft.Column) and any(isinstance(x, ft.GestureDetector) for x in c.controls)][0]
    pai = coluna.controls[0].content
    sub = coluna.controls[1]
    assert sub.visible is False
    pai.on_click(None)
    assert sub.visible is True
    pai.on_click(None)
    assert sub.visible is False


def test_escolher_opcao_no_flyout_troca_de_tela_e_realca_o_grupo():
    page, h = _montar()
    flyout = page.overlay[0]
    flyout.visible = True
    botao = flyout.content.controls[2]          # "Por jogador" (o 0 é o título do grupo)
    botao.on_click(None)
    assert flyout.visible is False
    assert [k for k, w in h["envoltorios"].items() if w.visible] == ["toxi.rp_jogador"]
    g = h["menu"]
    # o item do grupo fica realçado enquanto uma sub-opção está aberta
    det = [c for c in _todos(g) if isinstance(c, ft.GestureDetector)][0]
    assert det.content.bgcolor is not None
    h["mostrar"]("toxi.triagem")
    assert det.content.bgcolor is None


def test_menu_e_inicio_do_garga_so_tem_scanner_punicao_e_registros():
    page, h = _montar()          # módulo do Garga ausente: só os placeholders
    ids = [i for i in h["por_id"] if i.startswith("garga.")]
    assert ids == ["garga.scanner", "garga.enforcement", "garga.registros"]
    assert "garga.toxicidade" not in h["por_id"] and "garga.alerta" not in h["por_id"]
    rotulos = [v.rotulo for v in h["por_id"].values() if v.id in ids]
    assert rotulos == ["Scanner", "Punição", "Registros"]
    inicio = " ".join(str(getattr(c, "text", "") or "") for c in _todos(h["por_id"]["inicio"].controle))
    assert "Toxicidade" not in inicio and "Alerta" not in inicio


def test_menu_recolhe_para_icones_oculta_e_volta_lembrando_o_estado():
    from app import tema
    page, h = _montar()
    menu = h["menu"]
    assert menu.width == tema.LARGURA_MENU and menu.animate is not None   # largura animada (desliza)
    h["definir_menu"]("icones")
    assert menu.width == tema.LARGURA_MENU_ICONES and h["estado_menu"]["modo"] == "icones"
    page.client_storage.set.assert_any_call("shell.menu", "icones")
    flyout = page.overlay[0]
    assert flyout.left == tema.LARGURA_MENU_ICONES + h["corpo_alca"].width - 6   # o flyout acompanha a largura
    h["definir_menu"]("oculto")
    assert menu.width == 0                                                     # some; sobra a alça na borda
    h["definir_menu"]("expandido")
    assert menu.width == tema.LARGURA_MENU and flyout.left == tema.LARGURA_MENU + h["corpo_alca"].width - 6


def test_menu_reabre_no_modo_salvo():
    page = MagicMock()
    page.overlay = []
    page.client_storage.get.return_value = "icones"
    from app import tema
    h = shell.montar(page, carregador=_carregador)
    assert h["menu"].width == tema.LARGURA_MENU_ICONES


def test_item_com_tela_de_abre_a_tela_de_outra_visao():
    abertos = []

    def carregador(page, ctx):
        visoes = [Visao("garga.enforcement", "Smurf", ft.Icons.GAVEL, ft.Container(), grupo_menu="Punição"),
                  Visao("garga.toxicidade", "Toxicidade", ft.Icons.GAVEL, ft.Container(), grupo_menu="Punição",
                        tela_de="garga.enforcement", ao_mostrar=lambda: abertos.append("tox"))]
        return {"toxi": {"titulo": "TOXICLEANER", "visoes": [], "erro": None},
                "garga": {"titulo": "GARGA", "visoes": visoes, "erro": None}}

    page = MagicMock()
    page.overlay = []
    h = shell.montar(page, carregador=carregador)
    assert "garga.toxicidade" not in h["envoltorios"]
    h["mostrar"]("garga.toxicidade")
    assert [k for k, w in h["envoltorios"].items() if w.visible] == ["garga.enforcement"]
    assert abertos == ["tox"]
    h["mostrar"]("inicio")
    atalhos = [c.text for c in _todos(h["por_id"]["inicio"].controle) if isinstance(c, ft.OutlinedButton)]
    assert "Punição" in atalhos and "Smurf" not in atalhos and "Toxicidade" not in atalhos
