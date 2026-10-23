"""Página única 'Histórico' do shell: as telas de histórico viram abas (pílulas); nada some e as rotas antigas valem."""
from unittest.mock import MagicMock

import flet as ft

from app import shell
from app.contexto import Visao


def _aba(vid, rotulo, ordem, chamadas, badge=None):
    return Visao(id=vid, rotulo=rotulo, icone=ft.Icons.HISTORY, controle=ft.Container(), aba_de="historico",
                 rotulo_aba=rotulo, ordem_aba=ordem, ao_mostrar=lambda: chamadas.append(vid), badge=badge)


def _carregador(chamadas, badge=None):
    def carregar(page, ctx):
        return {"toxi": {"titulo": "TOXICLEANER", "erro": None, "visoes": [
                    Visao(id="toxi.triagem", rotulo="Triagem", icone=ft.Icons.FACT_CHECK, controle=ft.Container()),
                    _aba("toxi.historico", "Reports GC", 1, chamadas, badge)]},
                "garga": {"titulo": "GARGA", "erro": None, "visoes": [
                    Visao(id="garga.registros", rotulo="Registros", icone=ft.Icons.FOLDER_OPEN, controle=ft.Container()),
                    _aba("garga.historico", "Equipe", 2, chamadas)]}}
    return carregar


def _montar(chamadas, badge=None, salva=None):
    page = MagicMock()
    page.overlay = []
    page.client_storage.get.return_value = salva
    return page, shell.montar(page, carregador=_carregador(chamadas, badge))


def test_menu_tem_uma_unica_entrada_historico_e_as_abas_nao_tem_item_proprio():
    _, h = _montar([])
    assert len(h["itens"]["historico"]) == 1
    for vid in ("toxi.historico", "garga.historico"):
        assert vid not in h["itens"] and vid not in h["envoltorios"]
        assert vid in h["por_id"]                       # a visão continua existindo (ao_fechar, ocupado)
    assert "garga.registros" in h["itens"] and "garga.registros" in h["envoltorios"]   # Registros segue no menu


def test_rota_antiga_abre_a_pagina_historico_na_aba_certa():
    chamadas = []
    _, h = _montar(chamadas)
    h["mostrar"]("garga.historico")
    assert [k for k, w in h["envoltorios"].items() if w.visible] == ["historico"]
    assert chamadas[-1] == "garga.historico"            # a aba carregou os dados ao aparecer
    h["mostrar"]("toxi.historico")
    assert chamadas[-1] == "toxi.historico"


def test_lembra_a_ultima_aba_e_mostra_o_contador():
    chamadas = []
    page, h = _montar(chamadas, badge=lambda: 7, salva="garga.historico")
    h["mostrar"]("historico")
    assert chamadas[-1] == "garga.historico"            # abriu na aba salva
    h["mostrar"]("toxi.historico")
    page.client_storage.set.assert_called_with("shell.historico_aba", "toxi.historico")
