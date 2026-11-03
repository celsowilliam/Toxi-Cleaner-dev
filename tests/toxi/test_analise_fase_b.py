"""Redesenho da Análise, fase B: segmentos coloridos, cartão do jogador (barra de estado, linha recolhida com punição
ativa), concluir jogador (auto-recolher, próximo pendente, rolagem) e prova com radio visual."""
import time
from types import SimpleNamespace

import flet as ft

from app import tema
from modulos.toxi import analise_painel as ap
from tests.toxi.test_analisar_ui import DADOS, _achar
from tests.toxi.test_antecedentes import HTML_OBS, HTML_PUNICOES, HOJE
from tests.toxi import test_antecedentes_card as card


def _p(n=3, **kw):
    dados = dict(DADOS, jogadores=[{"id": str(100 + i), "nick": f"N{i}"} for i in range(n)])
    return ap.construir_painel(5, dados, lambda: "Celso", {}, lambda x: None, **{"hoje": HOJE, **kw})


def test_segmentos_tem_uma_cor_por_acao_e_clique_chama_on_change():
    p = _p(1)
    seg = p.jogadores[0]["seg"]
    cores = {}
    for valor in ("nada", "alerta", "1", "3", "5", "ban"):
        seg.selected = {valor}
        caixa = seg._caixas[valor]
        cores[valor] = (caixa.bgcolor, caixa.content.color)
    assert cores["nada"] == (tema.COLOR_NADA, tema.TEXT_MAIN) and cores["alerta"][0] == tema.COLOR_WARN
    assert cores["1"][0] == cores["3"][0] == cores["5"][0] == tema.COLOR_DANGER and cores["ban"] == (tema.COLOR_BAN, "#ffffff")
    seg.selected = set()
    assert all(c.bgcolor == tema.BG_INPUT for c in seg._caixas.values())
    seg._caixas["3"].on_click(None)                                  # clique no botão
    assert p.jogadores[0]["acao"] == "3" and seg.selected == {"3"}


def test_barra_lateral_do_cartao_amarela_pendente_e_verde_julgado():
    p = _p(1)
    j = p.jogadores[0]
    assert j["cartao"].border.left.color == tema.COLOR_WARN and j["cartao"].border.left.width == 4
    p.definir_acao("100", "nada")
    assert j["cartao"].border.left.color == tema.COLOR_SUCCESS
    assert j["icone_estado"].name == ft.Icons.CHECK_CIRCLE_ROUNDED and j["cabeca"].height == 56
    assert j["cartao"].key == "jog-100"


def test_clicar_na_linha_inteira_expande_e_recolhe():
    p = _p(1)
    j = p.jogadores[0]
    j["cabeca"].on_click(None)
    assert j["recolhido"] and not j["corpo"].visible
    j["cabeca"].on_click(None)
    assert not j["recolhido"] and j["corpo"].visible


def test_punicao_ativa_e_antecedentes_ficam_na_linha_com_o_cartao_recolhido():
    from modulos.toxi import antecedentes as ant
    p = _p(1)
    p.aplicar_antecedentes("100", card._info())
    j = p.jogadores[0]
    p.recolher("100", True)
    assert j["chip_ativa"].visible and "C2" in j["chip_ativa"].content.controls[1].value
    assert j["chip_ant"].visible and "3 punição(ões)" in j["chip_ant"].content.value
    p2 = _p(1)
    p2.aplicar_antecedentes("100", {"nick": "X", "punicoes": [], "observacoes": []})
    assert not p2.jogadores[0]["chip_ativa"].visible and p2.jogadores[0]["chip_ant"].content.value == "Sem antecedentes"
    assert p2.jogadores[0]["chip_ant"].bgcolor == tema.COLOR_SUCCESS


def test_concluir_recolhe_depois_do_prazo_abre_o_proximo_pendente_e_rola_ate_ele():
    rolou = []
    p = _p(3, ao_rolar=rolou.append)
    a, b, c = p.jogadores
    p.definir_acao("100", "nada")
    p.concluir_jogador("100", atraso=0.05)
    assert not a["recolhido"]                                         # ainda dentro do prazo
    time.sleep(0.3)
    assert a["recolhido"] and b["recolhido"] is False and rolou == ["jog-101"]


def test_reabrir_antes_do_prazo_cancela_o_auto_recolher():
    p = _p(2)
    a = p.jogadores[0]
    p.definir_acao("100", "nada")
    p.concluir_jogador("100", atraso=0.2)
    p.recolher("100", False)
    time.sleep(0.4)
    assert not a["recolhido"]


def test_concluir_exige_julgado_e_mostra_o_motivo_do_bloqueio():
    p = _p(1)
    j = p.jogadores[0]
    p.definir_acao("100", "alerta")
    j["tf_obs"].value = ""
    p.recalcular()
    assert j["btn_concluir"].disabled and j["motivo_bloqueio"].visible and j["motivo_bloqueio"].value.startswith("Falta:")
    j["tf_obs"].value = "obs"
    p.recalcular()
    assert not j["btn_concluir"].disabled and not j["motivo_bloqueio"].visible


def test_prova_selecionada_tem_radio_marcado_borda_e_fundo_de_destaque():
    p = _p(1)
    j = p.jogadores[0]
    assert j["radio_report"].name == ft.Icons.RADIO_BUTTON_CHECKED_ROUNDED and j["radio_nova"].name == ft.Icons.RADIO_BUTTON_UNCHECKED_ROUNDED
    assert j["card_report"].bgcolor == tema.ACCENT_BG and j["card_report"].border.top.color == tema.COLOR_ACCENT
    p.definir_prova("100", "nova")
    assert j["radio_nova"].name == ft.Icons.RADIO_BUTTON_CHECKED_ROUNDED and j["card_nova"].bgcolor == tema.ACCENT_BG
    assert j["card_report"].bgcolor == tema.BG_INPUT
    j["card_report"].on_click(None)                                   # troca por clique no card inteiro
    assert j["prova"] == "report"
