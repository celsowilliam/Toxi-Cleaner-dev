"""listar_reports_do_dia com um driver falso (sem navegador, sem rede): scroll em lotes de 20 linhas,
linha obsoleta (stale) e linha ainda vazia no limite do lote — nenhuma pode sumir do dia."""
import pytest
from selenium.common.exceptions import StaleElementReferenceException

from modulos.toxi.bot import scraper

LOTE = 20


class Celula:
    def __init__(self, texto):
        self.text = texto


class Linha:
    def __init__(self, dados, falhas=0, vazio=0):
        self.dados = dados            # (numero, criado)
        self.falhas = falhas          # quantas leituras levantam StaleElementReferenceException
        self.vazio = vazio            # quantas leituras devolvem texto vazio (linha ainda sendo preenchida)

    def find_elements(self, by, xpath):
        if self.falhas > 0:
            self.falhas -= 1
            raise StaleElementReferenceException("linha obsoleta")
        vazia = self.vazio > 0
        if vazia:
            self.vazio -= 1
        n, c = ("", "") if vazia else self.dados
        return [Celula(n), Celula("gcid"), Celula("mail"), Celula("alvo"), Celula("modo"), Celula("tipo"), Celula(c), Celula("")]


class Tabela:
    def __init__(self, drv):
        self.drv = drv

    def find_elements(self, by, xpath):
        if "thead" in xpath:
            return [Celula(t) for t in ("#", "GCID", "E-MAIL", "REPORTADOS", "MODO", "TIPO", "CRIADO", "VISUALIZAR")]
        if "tbody" in xpath:
            return self.drv.visiveis()
        return []


class DriverFalso:
    def __init__(self, linhas):
        self.todas = linhas
        self.n = LOTE

    def visiveis(self):
        return self.todas[: self.n]

    def find_elements(self, by, xpath):
        return [Tabela(self)] if xpath == "//table" else []

    def execute_script(self, *a):
        self.n = min(self.n + LOTE, len(self.todas))


def montar(blocos, falhas=None):
    """blocos: [(data, primeiro_id, quantidade)] em ordem de tabela. falhas: {indice: dict(falhas=, vazio=)}"""
    falhas = falhas or {}
    linhas, i = [], 0
    for data, primeiro, qtd in blocos:
        for k in range(qtd):
            linhas.append(Linha((str(primeiro + k), f"{data} 10:{k % 60:02d}"), **falhas.get(i, {})))
            i += 1
    return DriverFalso(linhas)


@pytest.fixture(autouse=True)
def sem_espera(monkeypatch):
    monkeypatch.setattr(scraper.time, "sleep", lambda s: None)


ALVO = "13/10/2026"
BLOCOS = [("12/10/2026", 185559, 39), ("13/10/2026", 185641, 55), ("14/10/2026", 185726, 30)]


def test_lista_o_dia_inteiro_em_ordem(monkeypatch):
    ids, diag = scraper.listar_reports_do_dia(montar(BLOCOS), ALVO)
    assert ids == [str(i) for i in range(185641, 185641 + 55)]
    assert diag["ignoradas"] == 0 and diag["recuperadas"] == 0 and diag["linhas_do_dia_na_tabela"] == 55


def test_primeira_linha_do_bloco_no_limite_do_lote_nao_se_perde():
    # linha 39 (a primeira do dia 13) é a última do 2º lote: obsoleta na 1ª leitura
    drv = montar(BLOCOS, {39: dict(falhas=1)})
    ids, diag = scraper.listar_reports_do_dia(drv, ALVO)
    assert ids[0] == "185641" and len(ids) == 55


def test_linha_vazia_na_primeira_leitura_e_recuperada_na_conferencia_final():
    # vazia nas 3 tentativas do laço (fica 'ignorada'); preenchida depois, a conferência final recupera
    drv = montar(BLOCOS, {39: dict(vazio=3)})
    ids, diag = scraper.listar_reports_do_dia(drv, ALVO)
    assert ids[0] == "185641" and len(ids) == 55
    assert diag["recuperadas"] == 1 and "recuperada" in diag["divergencia"] and "185641" in diag["divergencia"]


def test_linha_que_nunca_le_e_contada_como_ignorada():
    drv = montar(BLOCOS, {50: dict(falhas=99)})
    ids, diag = scraper.listar_reports_do_dia(drv, ALVO)
    assert len(ids) == 54 and diag["ignoradas"] == 1 and "não puderam ser lidas" in diag["divergencia"]


def test_data_com_quebra_de_linha_no_texto_e_reconhecida():
    drv = montar([("13/10/2026", 100, 3)])
    drv.todas[1].dados = ("101", "13/10/2026\n10:20")
    ids, _ = scraper.listar_reports_do_dia(drv, ALVO)
    assert ids == ["100", "101", "102"]


def test_dia_sem_reports_devolve_lista_vazia():
    ids, diag = scraper.listar_reports_do_dia(montar([("12/10/2026", 1, 25), ("14/10/2026", 99, 25)]), ALVO)
    assert ids == [] and diag["linhas_do_dia_na_tabela"] == 0
