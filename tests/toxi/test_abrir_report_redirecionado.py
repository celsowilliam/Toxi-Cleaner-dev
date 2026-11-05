"""Limpeza: quando a GC devolve a lista de pendentes em vez do report, o robô falha rápido e diz o motivo."""
from types import SimpleNamespace

import pytest

from modulos.toxi.bot import scraper

CONFIG = {"url_analisar_template": "https://cx.gamersclub.com.br/admin/toxicidade/analisar/{id}"}
LISTA = "https://cx.gamersclub.com.br/admin/toxicidade/pendente"


class _Driver:
    """roteiro: o que cada `get` mostra ('report' abre o report, 'lista' cai na lista de pendentes)."""

    def __init__(self, roteiro):
        self.roteiro = list(roteiro)
        self.gets = 0
        self.current_url = ""
        self.title = "CX Panel"
        self._mostra = "lista"

    def get(self, url):
        self.gets += 1
        self._mostra = self.roteiro.pop(0)
        self.current_url = url if self._mostra == "report" else LISTA

    def find_elements(self, *_):
        return [object()] if self._mostra == "report" else []

    def find_element(self, *_):
        return SimpleNamespace(text="ANALISANDO REPORT ID: 186231" if self._mostra == "report" else "Reports pendentes")

    def refresh(self):
        pass


@pytest.fixture(autouse=True)
def _sem_espera(monkeypatch):
    monkeypatch.setattr(scraper.time, "sleep", lambda s: None)


def test_abre_normalmente():
    d = _Driver(["report"])
    scraper.abrir_report_por_id(d, CONFIG, "186231")
    assert d.gets == 1


def test_lista_de_pendentes_duas_vezes_vira_report_indisponivel():
    d = _Driver(["lista", "lista"])
    with pytest.raises(scraper.ReportIndisponivel) as e:
        scraper.abrir_report_por_id(d, CONFIG, "186231")
    assert d.gets == 2 and "lista de pendentes" in str(e.value)


def test_redireciona_uma_vez_e_na_segunda_abre():
    d = _Driver(["lista", "report"])
    scraper.abrir_report_por_id(d, CONFIG, "186231")
    assert d.gets == 2


def test_motivo_mostrado_na_tela_nao_e_so_o_nome_da_classe():
    from modulos.toxi.toxi_flet import _motivo_leitura
    erro = scraper.ReportIndisponivel("a GC não abriu o report #1 e voltou para a lista de pendentes (já tratado)")
    assert "lista de pendentes" in _motivo_leitura(erro)
    assert _motivo_leitura(ValueError("x")) == "ValueError"
