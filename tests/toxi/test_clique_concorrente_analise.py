"""Cliques concorrentes na lista da Análise: o Flet roda cada evento em uma thread (page.run_thread), e o poller
também mexe no painel. A seleção (selecao["id"]) e o painel mostrado têm que concordar no fim, sempre.
Página falsa, worker falso, sem navegador e sem rede."""
import threading
import time

import flet as ft

from modulos.toxi import analise_painel
from tests.toxi.test_analisar_ui import DADOS, _achar, _esperar, toxi  # noqa: F401  (fixture)


def _painel_mostrado(toxi):
    """Id do report cujo cabeçalho (#id) está no topo do painel."""
    for t in _achar(toxi.topo_slot, ft.Text):
        v = str(t.value or "")
        if v.startswith("#") and v[1:].isdigit():
            return int(v[1:])
    return None


def _alimentar(toxi, *rids):
    for rid in rids:
        toxi.fila_eventos.put(("dados_report", rid, dict(DADOS)))
        toxi.fila_eventos.put(("resultado", rid, "válido ✅", "l", "", "5", "x", None))
    assert _esperar(lambda: len(toxi.resultados_globais) == len(rids))


def _painel_lento(monkeypatch, atraso=0.02):
    """Monta o painel devagar: aumenta a janela em que duas threads se atropelam (cada report é montado de novo)."""
    original = analise_painel.construir_painel

    def lento(*a, **k):
        time.sleep(atraso)
        return original(*a, **k)
    monkeypatch.setattr(analise_painel, "construir_painel", lento)


def test_cliques_seguidos_em_threads_deixam_painel_e_selecao_de_acordo(toxi, monkeypatch):
    toxi.iniciar_triagem(None)
    _alimentar(toxi, 10, 11, 12)
    _painel_lento(monkeypatch)
    for rodada in range(6):
        ids = [10, 11, 12]
        threads = []
        for i in range(12):
            rid = ids[(i + rodada) % 3]
            toxi.paineis.pop(rid, None)                 # força a montagem (o atraso fica no caminho do clique)
            threads.append(threading.Thread(target=toxi.selecionar_report, args=(rid,)))
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        # depois de todos os cliques, a seleção e o painel na tela têm que ser o mesmo report
        assert _esperar(lambda: _painel_mostrado(toxi) == toxi.selecao["id"]), (
            f"rodada {rodada}: seleção {toxi.selecao['id']} mas painel mostra {_painel_mostrado(toxi)}")


def test_poller_refazendo_o_painel_durante_o_clique_nao_mostra_o_report_antigo(toxi, monkeypatch):
    toxi.iniciar_triagem(None)
    _alimentar(toxi, 10, 11)
    _painel_lento(monkeypatch)
    parar = threading.Event()

    def poller():
        while not parar.is_set():
            toxi.renderizar_detalhe(forcar=False)       # o que o poller faz a cada lote de resultados
            time.sleep(0.001)

    t = threading.Thread(target=poller)
    t.start()
    try:
        for i in range(30):
            rid = 10 if i % 2 == 0 else 11
            toxi.paineis.pop(rid, None)
            toxi.selecionar_report(rid)
    finally:
        parar.set()
        t.join()
    assert _esperar(lambda: _painel_mostrado(toxi) == toxi.selecao["id"]), (
        f"seleção {toxi.selecao['id']} mas painel mostra {_painel_mostrado(toxi)}")
