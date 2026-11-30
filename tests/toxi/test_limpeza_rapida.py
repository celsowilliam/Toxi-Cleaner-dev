"""Limpeza mais rápida sem mudar as decisões: sem a volta à lista entre reports, espera pela tabela (em vez de pausa
fixa) e os cliques de invalidação continuam passando pela checagem de segurança. Navegador simulado (harness)."""
import time

import pytest

from modulos.toxi.bot import actions, scraper
from tests.toxi import harness_limpeza as h


def test_so_volta_a_lista_depois_de_salvar():
    reports = h.gerar_reports(8)
    r = h.rodar(reports, modo="limpar")
    # 1 vez a lista no início + 1 abertura por report (antes eram 2 por report: abrir e voltar à lista)
    # e mais 1 volta à lista por report salvo: a GC volta uma página depois de Salvar (caso do report 186184)
    assert r["navegacoes"] == len(reports) + 1 + r["invalidacoes"]


def test_decisoes_de_cada_tipo_de_report_continuam_as_mesmas():
    reports = h.gerar_reports(8)           # ordem: válido, sem prova, hack silencioso, Drive, repete
    r = h.rodar(reports, modo="limpar")
    assert [s for _, s in r["decisoes"]] == [
        "válido ✅", "inválido ❌", "Inválido - Hack ❌", "Revisão Manual ⚠️",
    ] * 2
    assert r["consultas_ia"] == 2 and r["checagens_drive"] == 2


def test_analisar_nao_invalida_nem_consulta_a_ia():
    r = h.rodar(h.gerar_reports(8), modo="analisar")
    assert r["invalidacoes"] == 0 and r["consultas_ia"] == 0 and r["checagens_drive"] == 0
    assert len(r["decisoes"]) == 8


class _Tabela:
    def __init__(self, linhas):
        self.linhas = linhas

    def find_elements(self, by, xpath):
        return self.linhas if "tr" in xpath else []


class _DriverComTabela:
    def __init__(self, linhas):
        self.tabela = _Tabela(linhas)

    def find_elements(self, by, xpath):
        return [self.tabela] if xpath == "//table" else []


def test_espera_novas_linhas_sai_logo_quando_a_tabela_cresce():
    driver = _DriverComTabela(["a", "b", "c"])
    inicio = time.monotonic()
    def cresce(_s):
        driver.tabela.linhas.append("nova")
    original = time.sleep
    try:
        scraper.time.sleep = cresce
        scraper._esperar_novas_linhas(driver, 3, timeout=5.0)
    finally:
        scraper.time.sleep = original
    assert time.monotonic() - inicio < 2.0
    assert len(driver.tabela.linhas) == 4


def test_espera_novas_linhas_espera_o_tempo_maximo_se_nada_chegar():
    driver = _DriverComTabela(["a", "b", "c"])
    inicio = time.monotonic()
    scraper._esperar_novas_linhas(driver, 3, timeout=0.4)
    assert 0.35 <= time.monotonic() - inicio < 2.0


def test_espera_novas_linhas_tolera_erro_do_navegador():
    class Quebrado:
        def find_elements(self, *a):
            raise RuntimeError("navegador ocupado")

    inicio = time.monotonic()
    scraper._esperar_novas_linhas(Quebrado(), 3, timeout=0.3)   # não levanta: a conferência final cuida das linhas
    assert time.monotonic() - inicio >= 0.25


class _Elemento:
    def __init__(self, nome, texto=""):
        self.nome, self.texto = nome, texto
        self.tag_name = "button"
        self.text = texto

    def clear(self):
        pass

    def send_keys(self, *a):
        pass

    def find_elements(self, *a):
        return []


class _Driver:
    def __init__(self):
        self.scripts = []
        self.notificar = _Elemento("notificar")
        self.salvar = _Elemento("salvar")
        self.comentario = _Elemento("comentario")

    def execute_script(self, script, *args):
        self.scripts.append((script, args[0] if args else None))

    def find_element(self, by, valor):
        return self.comentario


class _Espera:
    """Substitui WebDriverWait: devolve o próximo elemento da sequência do teste."""
    sequencia = []

    def __init__(self, driver, timeout):
        pass

    def until(self, cond):
        return _Espera.sequencia.pop(0)


class _Select:
    def __init__(self, el):
        pass

    def select_by_visible_text(self, t):
        pass

    @property
    def options(self):
        return []


def test_clique_de_invalidacao_so_acontece_depois_da_checagem_de_seguranca(monkeypatch):
    """A trava de 'Remover Última Punição' (checar_elemento) barra o clique: o botão de notificar nunca é clicado,
    e o Salvar, que passa na checagem, é clicado."""
    driver = _Driver()
    tentativas_notificar = 3
    _Espera.sequencia = [_Elemento("select")] + [driver.notificar] * tentativas_notificar + [driver.salvar]

    def checar(el):
        if el.nome == "notificar":
            raise RuntimeError("trava: botão de remover punição")

    monkeypatch.setattr(actions, "WebDriverWait", _Espera)
    monkeypatch.setattr(actions, "Select", _Select)
    monkeypatch.setattr(actions, "checar_elemento", checar)
    monkeypatch.setattr(time, "sleep", lambda s: None)
    config = {"resultado_invalido_texto_opcao": "Inválido", "comentario_staff_template": "Staff {inicial}"}
    # este teste é da ordem dos cliques e da checagem de segurança: página e trava de pendente têm os próprios testes
    monkeypatch.setattr(actions, "_recarregar_report", lambda driver, config, report_id: None)
    monkeypatch.setattr(actions, "_conferir_alvo", lambda driver, report_id: None)
    monkeypatch.setattr(actions, "_conferir_pendente", lambda driver, report_id: None)
    monkeypatch.setattr(actions, "_conferir_em_aba_nova", lambda driver, config, report_id: None)
    monkeypatch.setattr(actions, "_esperar_gravacao", lambda *a, **k: True)

    actions.marcar_como_invalido(driver, config, "C", True, report_id="186196")

    clicados = [args for script, args in driver.scripts if "click" in script]
    assert all(el.nome != "notificar" for el in clicados)
    assert [el.nome for el in clicados] == ["salvar"]
