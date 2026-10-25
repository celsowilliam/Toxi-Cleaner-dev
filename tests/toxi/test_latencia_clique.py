"""Latência dos cliques na lista da Análise durante uma leitura (harness; ver harness_latencia_clique.py)."""
import json
import os

import pytest

from modulos.toxi import visoes
from tests.toxi import harness_latencia_clique as h
from tests.toxi.test_nome_obrigatorio import WorkerFalso


def _toxi(monkeypatch, pagina):
    WorkerFalso.criados = []
    monkeypatch.setattr(visoes, "carregar_preferencias_usuario", lambda: {"nome": "Celso Ferreira", "inicial": "Celso"})
    monkeypatch.setattr(visoes, "salvar_preferencias_usuario", lambda dados: None)
    monkeypatch.setattr(visoes, "carregar_config", lambda fila: {})
    monkeypatch.setattr(visoes, "BotWorker", WorkerFalso)
    monkeypatch.setattr(visoes, "ultima_limpeza_completa", lambda pasta, data: None)
    return visoes.construir(pagina)


def test_cliques_durante_e_depois_da_leitura_nao_se_perdem_e_respondem_rapido(monkeypatch):
    escala = float(os.environ.get("LATENCIA_ESCALA", "0.02"))
    ipc = float(os.environ.get("LATENCIA_IPC_MS", "3"))
    pagina_ms = float(os.environ.get("LATENCIA_PAGINA_MS", "40"))
    log = os.environ.get("LATENCIA_LOG", h.LOG_PADRAO)
    pagina = h.PaginaMedida(pagina_ms)
    toxi = _toxi(monkeypatch, pagina)
    toxi.iniciar_triagem(None)
    r = h.medir(toxi, pagina, monkeypatch, escala, ipc, log=log)
    print("\nRESULTADO " + json.dumps(r, ensure_ascii=False))
    assert r["cliques"] >= 40
    assert r["perdidos"] == [], r
    assert r["p95_ms"] < 100, r
