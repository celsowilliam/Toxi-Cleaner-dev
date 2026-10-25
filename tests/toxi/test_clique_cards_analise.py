"""Clique nos cartões de report da lista da Análise: o clique tem que sempre trocar o painel, mesmo com o robô
mandando resultados e refazendo a lista. Página falsa, worker falso, sem navegador e sem rede."""
import threading
import time

import flet as ft
import pytest

from modulos.toxi import visoes
from tests.toxi.test_analisar_ui import DADOS, _achar, _esperar, _ids_da_lista, toxi  # noqa: F401  (fixture)


def _gesto(toxi, rid):
    for c in toxi.lista_resultados.controls:
        if isinstance(c, ft.GestureDetector) and c.key == f"card-{rid}":
            return c
    return None


def _tocar(toxi, rid):
    g = _gesto(toxi, rid)
    assert g is not None, f"card {rid} não está na lista"
    g.on_tap(None)


def _painel_mostrado(toxi):
    """Id do report que está no painel (pelo topo: '#<id>' é o primeiro texto do cabeçalho)."""
    textos = [t.value for t in _achar(toxi.topo_slot, ft.Text) if str(t.value or "").startswith("#")]
    return int(textos[0][1:]) if textos else None


def _alimentar(toxi, *resultados):
    for rid, st in resultados:
        toxi.fila_eventos.put(("dados_report", rid, dict(DADOS)))
        toxi.fila_eventos.put(("resultado", rid, st, "gamersclub.com.br/highlight/1", "", "28066362", "x", None))
    assert _esperar(lambda: len(toxi.resultados_globais) >= len(resultados))


def test_clique_troca_o_painel_mesmo_depois_de_a_lista_ser_refeita(toxi):
    toxi.iniciar_triagem(None)
    _alimentar(toxi, (10, "válido ✅"), (11, "inválido ❌"))
    _tocar(toxi, 10)
    assert _esperar(lambda: toxi.selecao["id"] == 10)
    toxi.fila_eventos.put(("resultado", 12, "válido ✅", "l", "", "5", "x", None))
    toxi.fila_eventos.put(("processando", 13))
    assert _esperar(lambda: _gesto(toxi, 12) is not None)
    _tocar(toxi, 11)
    assert _esperar(lambda: toxi.selecao["id"] == 11)
    assert _esperar(lambda: _painel_mostrado(toxi) == 11)


def test_clique_no_card_que_ja_estava_selecionado_nao_quebra_e_o_outro_responde(toxi):
    toxi.iniciar_triagem(None)
    _alimentar(toxi, (10, "válido ✅"), (11, "inválido ❌"))
    _tocar(toxi, 10)
    _tocar(toxi, 10)                                      # duplo clique / toque repetido
    _tocar(toxi, 11)
    assert toxi.selecao["id"] == 11


def test_clique_depois_de_trocar_filtro_e_voltar(toxi):
    toxi.iniciar_triagem(None)
    _alimentar(toxi, (10, "válido ✅"), (11, "inválido ❌"))
    toxi.chips["invalido"][0].on_click(None)
    assert _ids_da_lista(toxi) == ["#11"]
    _tocar(toxi, 11)
    assert _esperar(lambda: toxi.selecao["id"] == 11)
    toxi.chips["todos"][0].on_click(None)
    _tocar(toxi, 10)
    assert _esperar(lambda: toxi.selecao["id"] == 10)


def test_cartao_selecionado_continua_com_o_mesmo_gesto_quando_a_lista_e_refeita(toxi):
    toxi.iniciar_triagem(None)
    _alimentar(toxi, (10, "válido ✅"))
    antes = _gesto(toxi, 10)
    for i in range(5):
        toxi.fila_eventos.put(("resultado", 20 + i, "válido ✅", "l", "", "5", "x", None))
    assert _esperar(lambda: len(toxi.resultados_globais) == 6)
    assert _gesto(toxi, 10) is antes                       # o cartão de cima não foi recriado (o clique não se perde)


def test_clique_concorrente_com_o_poller_sempre_fica_com_a_selecao_certa(toxi):
    """Robô mandando resultados e refazendo a lista ao mesmo tempo que o staff clica nos cartões."""
    toxi.iniciar_triagem(None)
    _alimentar(toxi, (10, "válido ✅"), (11, "inválido ❌"))
    parar = threading.Event()

    def robo():
        n = 100
        while not parar.is_set() and n < 160:
            toxi.fila_eventos.put(("resultado", n, "válido ✅", "l", "", "5", "x", None))
            toxi.fila_eventos.put(("processando", n + 1))
            n += 2
            time.sleep(0.005)

    t = threading.Thread(target=robo)
    t.start()
    try:
        for i in range(60):
            rid = 10 if i % 2 == 0 else 11
            try:
                _tocar(toxi, rid)
            except AssertionError:
                pass   # o cartão ainda não está na lista naquele instante (a lista é refeita pelo robô)
            time.sleep(0.002)
    finally:
        parar.set()
        t.join()
    ultimo = _ids_da_lista  # noqa: F841
    _tocar(toxi, 11)
    assert _esperar(lambda: toxi.selecao["id"] == 11)
    assert _esperar(lambda: _painel_mostrado(toxi) == 11)


def test_card_nao_tem_duplo_toque_que_atrasa_e_perde_o_clique():
    """GestureDetector com on_double_tap faz o Flutter esperar ~300 ms pelo segundo toque (lag) e descartar o primeiro
    quando a lista é atualizada nesse tempo (clique perdido)."""
    import inspect
    from modulos.toxi import visoes
    assert "on_double_tap=" not in inspect.getsource(visoes).replace("# sem on_double_tap", "")
