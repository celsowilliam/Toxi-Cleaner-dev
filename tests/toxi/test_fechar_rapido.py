"""Fechar a janela é imediato: esconde primeiro, limpa em segundo plano com prazo curto e encerra o processo
(e seus filhos). Medições com página falsa; `finalizar_processo` é trocado para não encerrar o pytest."""
import threading
import time
from types import SimpleNamespace
from unittest.mock import MagicMock

import flet as ft

from app import shell
from app.contexto import Visao

def _app_com_visao_lenta(monkeypatch, segundos, robo=None):
    chamadas = {"fechou": threading.Event(), "finalizou": threading.Event(), "destroy": []}

    def lenta():
        time.sleep(segundos)
        chamadas["fechou"].set()

    def carregador(page, ctx):
        v = Visao(id="toxi.triagem", rotulo="T", icone=ft.Icons.FACT_CHECK_ROUNDED, controle=ft.Container(), ao_fechar=lenta,
                  ocupado=(lambda: True) if robo else None)
        return {"toxi": {"titulo": "TOXI", "visoes": [v], "erro": None}, "garga": {"titulo": "G", "visoes": [], "erro": "x"}}

    page = MagicMock()
    page.overlay = []
    page.window.destroy.side_effect = lambda: chamadas["destroy"].append(time.monotonic())
    monkeypatch.setattr(shell, "finalizar_processo", lambda: chamadas["finalizou"].set())
    return page, shell.montar(page, carregador=carregador), chamadas


def test_fechar_retorna_na_hora_mesmo_com_limpeza_lenta(monkeypatch):
    monkeypatch.setattr(shell, "TEMPO_LIMITE_FECHAR", 0.3)
    page, h, c = _app_com_visao_lenta(monkeypatch, segundos=3)
    page.update.reset_mock()
    t0 = time.perf_counter()
    h["encerrar"]()
    gasto = time.perf_counter() - t0
    assert gasto < 0.1                                           # o clique no X não espera a limpeza
    assert page.window.visible is False                          # a janela some primeiro
    assert page.update.call_count <= 1                           # no máximo o update que esconde
    assert c["finalizou"].wait(1.5)                              # o processo é encerrado pelo prazo, sem esperar os 3 s
    assert not c["fechou"].is_set()                              # a visão lenta ficou para trás (daemon)
    assert time.perf_counter() - t0 < 1.5


def test_fechar_rapido_quando_nao_ha_nada_a_limpar(monkeypatch):
    page, h, c = _app_com_visao_lenta(monkeypatch, segundos=0)
    t0 = time.perf_counter()
    h["encerrar"]()
    assert c["finalizou"].wait(1.0)
    assert time.perf_counter() - t0 < 0.5                        # tempo entre o clique e o fim
    assert len(c["destroy"]) == 1


def test_fechar_duas_vezes_nao_repete_a_limpeza(monkeypatch):
    page, h, c = _app_com_visao_lenta(monkeypatch, segundos=0)
    h["encerrar"]()
    h["encerrar"]()
    assert c["finalizou"].wait(1.0)
    time.sleep(0.1)
    assert len(c["destroy"]) == 1


def test_evento_de_fechar_sem_robo_fecha_direto(monkeypatch):
    page, h, c = _app_com_visao_lenta(monkeypatch, segundos=0)
    h["ao_evento_janela"](SimpleNamespace(data="close"))
    assert c["finalizou"].wait(1.0)


def test_com_robo_rodando_pede_confirmacao_e_depois_fecha_sem_atualizar_a_tela(monkeypatch):
    page, h, c = _app_com_visao_lenta(monkeypatch, segundos=0, robo=True)
    h["ao_evento_janela"](SimpleNamespace(data="close"))
    assert not c["finalizou"].is_set()                           # primeiro a confirmação rápida existente
    dialogo = page.open.call_args[0][0]
    confirmar = next(b for b in dialogo.actions if getattr(b, "text", "") == "Fechar mesmo assim")
    page.update.reset_mock()
    confirmar.on_click(None)
    assert c["finalizou"].wait(1.0)
    assert page.update.call_count <= 1                           # só o update que esconde a janela


def test_finalizar_processo_nao_faz_nada_sob_o_pytest():
    assert shell.finalizar_processo() is None                    # protege o próprio pytest (PYTEST_CURRENT_TEST)


