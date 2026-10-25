"""Redesenho da Análise, fase A: tokens, painel em três áreas (topo fixo, corpo que rola, rodapé fixo),
blocos sem círculo numerado e rodapé com motivo, erros em linhas e botão final."""
from types import SimpleNamespace

import flet as ft
import pytest

from app import tema
from modulos.toxi import analise_painel
from tests.toxi.test_analisar_ui import DADOS, _achar, _esperar, toxi  # noqa: F401  (fixture)


def _painel(n_jogadores=3, **kw):
    dados = dict(DADOS, jogadores=[{"id": str(1000 + i), "nick": f"N{i}"} for i in range(n_jogadores)])
    env = []
    return analise_painel.construir_painel(7, dados, lambda: "Celso", {}, env.append, **kw), env


def test_tokens_novos_com_os_hex_da_tabela():
    esperado = {"BG_HOVER_CAMPO": "#2C3340", "ACCENT_BG": "#2B2850", "WARN_BG": "#3A3324", "SUCCESS_BG": "#1B3328",
                "DANGER_BG": "#3A2226", "COLOR_BAN": "#D14B55", "COLOR_NADA": "#434A58", "BTN_OFF_BG": "#272C36",
                "BTN_OFF_FG": "#6B7280", "BORDER_FOCUS": "#9D8CFF", "TEXT_MUTED": "#9AA1AF"}
    for nome, hex_ in esperado.items():
        assert getattr(tema, nome) == hex_, nome


@pytest.mark.parametrize("n", [1, 3, 6])
def test_painel_monta_com_1_3_e_6_jogadores_em_tres_areas(n):
    p, _ = _painel(n)
    assert len(p.jogadores) == n
    for area in (p.topo, p.corpo, p.rodape):
        assert area is not None
    assert [c for c in p.controle.controls] == [p.topo, p.corpo, p.rodape]     # `controle` mantido por compatibilidade
    # botão final e motivo estão no rodapé, fora do corpo que rola
    assert p.btn_final in _achar(p.rodape, ft.FilledButton) and p.btn_final not in _achar(p.corpo, ft.FilledButton)
    assert p.txt_faltam in _achar(p.rodape, ft.Text) and p.txt_faltam not in _achar(p.corpo, ft.Text)
    assert p.txt_faltam.value.startswith(f"Faltam {n} jogador")


def test_topo_tem_id_chips_contador_barra_e_botoes_de_icone():
    chamados = []
    p, _ = _painel(2, abrir_report=lambda: chamados.append("abrir"), copiar_url=lambda: chamados.append("copiar"))
    textos = [t.value for t in _achar(p.topo, ft.Text)]
    assert "#7" in textos and "ANTIJOGO" in textos and "LOBBY" in textos and "0 de 2 jogadores julgados" in textos
    assert isinstance(p.barra_prog, ft.ProgressBar) and p.barra_prog.value == 0 and p.barra_prog.height == 4
    botoes = {b.tooltip: b for b in _achar(p.topo, ft.IconButton)}
    botoes["Abrir este report na GC"].on_click(None)
    botoes["Copiar o link deste report"].on_click(None)
    assert chamados == ["abrir", "copiar"]
    p.definir_acao("1000", "nada")
    assert p.barra_prog.value == 0.5
    p.definir_acao("1001", "nada")
    assert p.barra_prog.value == 1 and p.barra_prog.color == tema.COLOR_SUCCESS


def test_resumo_compacto_descricao_em_3_linhas_provas_com_icones_e_email_no_tooltip():
    longa = dict(DADOS, descricao="x" * 400, jogadores=[])
    p = analise_painel.construir_painel(7, longa, lambda: "Celso", {}, lambda x: None)
    desc = next(t for t in _achar(p.corpo, ft.Text) if t.value == "x" * 400)
    assert desc.max_lines == 3
    ver_mais = next(b for b in _achar(p.corpo, ft.TextButton) if b.text == "ver mais")
    assert ver_mais.visible
    ver_mais.on_click(None)
    assert not desc.max_lines and ver_mais.text == "ver menos"
    ver_mais.on_click(None)
    assert desc.max_lines == 3 and ver_mais.text == "ver mais"
    reportante = next(t for t in _achar(p.corpo, ft.Text) if t.value == "1412514")
    assert reportante.tooltip == "a@b.c"                                    # e-mail sai da linha visível
    dicas = [b.tooltip for b in _achar(p.corpo, ft.IconButton)]
    assert "Copiar o link" in dicas and "Abrir no navegador padrão" in dicas


def test_erros_aparecem_em_faixa_no_rodape_um_por_linha():
    p, env = _painel(1, )
    p.definir_acao("1000", "nada")
    nome_vazio = analise_painel.construir_painel(7, dict(DADOS, jogadores=[{"id": "1"}]), lambda: "", {}, env.append)
    nome_vazio.definir_acao("1", "nada")
    assert nome_vazio.faixa_erro.visible is False
    nome_vazio.dd_resultado.value = ""
    nome_vazio.simular(None)
    assert nome_vazio.faixa_erro.visible and nome_vazio.faixa_erro in _achar(nome_vazio.rodape, ft.Container)
    linhas = nome_vazio.msg.value.splitlines()
    assert len(linhas) >= 2 and "Nome do admin é obrigatório" in linhas and "Escolha o resultado da análise" in linhas
    nome_vazio.recalcular()
    assert nome_vazio.faixa_erro.visible is False


def test_clicar_no_motivo_leva_ao_primeiro_pendente():
    p, _ = _painel(3)
    for j in p.jogadores:
        p.recolher(j["id"], True)
    p.definir_acao("1000", "nada")
    p.ir_ao_primeiro_pendente()
    assert p.jogadores[0]["recolhido"] is True and p.jogadores[1]["recolhido"] is False   # abriu o 1001, que é o 1º pendente


def test_chip_sugerido_e_aviso_de_nivel_acima_de_c3():
    p, _ = _painel(2)
    assert p.chip_sugerido.visible is False and p.aviso_nivel.visible is False
    p.definir_acao("1000", "3")
    assert p.chip_sugerido.visible and p.chip_sugerido.content.value == "sugerido: Cartão 3" and not p.aviso_nivel.visible
    p.definir_acao("1000", "5")
    assert p.aviso_nivel.visible
    p.dd_resultado.value = "Inválido"
    p.dd_resultado.on_change(None)
    assert p.chip_sugerido.visible is False                                   # só vale enquanto o valor é o sugerido


def test_tela_fixa_topo_e_rodape_e_so_o_miolo_rola(toxi):  # noqa: F811
    toxi.fila_eventos.put(("dados_report", 10, dict(DADOS)))
    toxi.fila_eventos.put(("resultado", 10, "Para analisar", "link", "", "55", "x", None))
    assert _esperar(lambda: toxi.resultados_globais)
    toxi.selecao["id"] = 10
    toxi.renderizar_detalhe()
    painel = toxi.paineis[10]
    assert toxi.topo_slot.visible and toxi.topo_slot.content is painel.topo
    assert toxi.rodape_slot.visible and toxi.rodape_slot.content is painel.rodape
    assert toxi.detalhe_corpo.controls == [painel.corpo]
    coluna = toxi.painel_detalhe.content
    assert coluna.scroll is None and coluna.expand is True                     # a coluna externa não rola
    assert coluna.controls == [toxi.topo_slot, toxi.detalhe_corpo, toxi.rodape_slot]
    assert isinstance(toxi.detalhe_corpo, ft.ListView) and toxi.detalhe_corpo.expand
    # report que não é de análise: sem topo nem rodapé fixos
    toxi.selecao["id"] = None
    toxi.resultados_globais.clear()
    toxi.renderizar_detalhe()
    assert not toxi.topo_slot.visible and not toxi.rodape_slot.visible
