"""A GC desenha o report depois do `driver.get`: as conferências antes de gravar esperam o cabeçalho (06/12/2026).
Sem a espera, os dois testes de página lenta falham com ReportTrocado e nenhum report é gravado."""
import types

import pytest

from modulos.toxi.bot import actions, scraper

CONFIG = {"url_analisar_template": "u/{id}"}


class Pagina:
    """Depois do get, o corpo só mostra o cabeçalho na 3ª leitura."""

    def __init__(self, mostra="500"):
        self.mostra, self.leituras = mostra, 0
        self.current_window_handle = "a"
        self.switch_to = types.SimpleNamespace(new_window=lambda t: None, window=lambda h: None)

    def get(self, url):
        self.leituras = 0

    def close(self):
        pass

    def find_element(self, *a):
        self.leituras += 1
        return types.SimpleNamespace(text=f"ANALISANDO REPORT ID: {self.mostra}" if self.leituras > 2 else "carregando")


def test_pagina_lenta_passa_depois_de_recarregar():
    d = Pagina()
    actions._recarregar_report(d, CONFIG, "500")
    actions._conferir_alvo(d, "500")


def test_pagina_lenta_passa_na_aba_nova(monkeypatch):
    monkeypatch.setattr(actions, "_conferir_pendente", lambda driver, report_id: None)
    actions._conferir_em_aba_nova(Pagina(), CONFIG, "500")


def test_outro_report_continua_recusado():
    d = Pagina(mostra="501")
    actions._recarregar_report(d, CONFIG, "500")
    with pytest.raises(scraper.ReportTrocado):
        actions._conferir_alvo(d, "500")
