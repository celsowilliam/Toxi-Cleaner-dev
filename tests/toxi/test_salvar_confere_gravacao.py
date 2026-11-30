"""Invalidar report: o robô só dá o report por feito se a GC guardou o comentário (bloco "Resultado do Report").

Página no formato do site: pendente = cabeçalho + "Resultado da analise" sem o bloco; resolvido = bloco "Resultado do
Report" com a linha "Resultado: <valor>". Com `report_id` (sempre, no caminho real), a gravação só vale se o comentário
aparecer no bloco do report pedido.
"""
import pytest

from modulos.toxi.bot import actions
from tests.toxi.abas_falsas import AbasFalsas

CONFIG = {"url_analisar_template": "https://gc/analisar/{id}", "resultado_invalido_texto_opcao": "Inválido",
          "comentario_staff_template": "Staff {inicial}"}
COMENTARIO = "Staff C - Link inválido"
REPORT = "186196"


class _El:
    def __init__(self, nome="el", texto=""):
        self.nome, self.text = nome, texto

    def clear(self): pass
    def send_keys(self, *_): pass


class _Driver(AbasFalsas):
    """`grava_no_clique`: em qual clique de Salvar a GC passa a mostrar o comentário (0 = nunca)."""

    def __init__(self, grava_no_clique):
        self.grava_no_clique = grava_no_clique
        self.cliques_salvar = 0
        self.gets = 0

    def get(self, url):
        self.gets += 1

    def execute_script(self, script, *args):
        if "click" in script and args and getattr(args[0], "nome", "") == "salvar":
            self.cliques_salvar += 1

    def find_element(self, by, valor):
        if valor == "body":
            gravou = self.grava_no_clique and self.cliques_salvar >= self.grava_no_clique
            if gravou:
                return _El(texto=f"ANALISANDO REPORT ID: {REPORT}\nResultado do Report:\nResultado: Inválido\n"
                                 f"Comentário:\n{COMENTARIO}\nResultado da analise:\n")
            return _El(texto=f"ANALISANDO REPORT ID: {REPORT}\nResultado da analise:\n")
        return _El("campo")


@pytest.fixture(autouse=True)
def _ambiente(monkeypatch):
    class Espera:
        def __init__(self, driver, timeout): pass
        def until(self, cond): return _El("salvar")

    class Select:
        def __init__(self, el): pass
        def select_by_visible_text(self, t): pass
        options = []

    relogio = {"t": 0.0}
    monkeypatch.setattr(actions, "WebDriverWait", Espera)
    monkeypatch.setattr(actions, "Select", Select)
    monkeypatch.setattr(actions, "checar_elemento", lambda el: None)
    monkeypatch.setattr(actions.time, "sleep", lambda s: relogio.__setitem__("t", relogio["t"] + s))
    monkeypatch.setattr(actions.time, "monotonic", lambda: relogio["t"])


def _invalidar(d):
    return actions.marcar_como_invalido(d, CONFIG, "C", True, eh_hack=True, motivo="Link inválido", report_id=REPORT)


def test_gravou_de_primeira_nao_repete():
    d = _Driver(grava_no_clique=1)
    _invalidar(d)
    assert d.cliques_salvar == 1


def test_nao_gravou_na_primeira_e_regravou_na_segunda():
    d = _Driver(grava_no_clique=2)
    _invalidar(d)
    assert d.cliques_salvar == 2 and d.gets >= 1


def test_nunca_gravou_acusa_erro_em_vez_de_dar_por_feito():
    d = _Driver(grava_no_clique=0)
    with pytest.raises(RuntimeError, match="não gravou"):
        _invalidar(d)
    assert d.cliques_salvar == 2
