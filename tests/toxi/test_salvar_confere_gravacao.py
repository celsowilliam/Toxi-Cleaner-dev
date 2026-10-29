"""Invalidar report: o robô só dá o report por feito se a GC guardou o comentário (bloco "Resultado do Report")."""
import pytest

from modulos.toxi.bot import actions

CONFIG = {"resultado_invalido_texto_opcao": "Inválido", "comentario_staff_template": "Staff {inicial}"}
COMENTARIO = "Staff C - Link inválido"


class _El:
    def __init__(self, nome="el", texto=""):
        self.nome, self.text = nome, texto

    def clear(self): pass
    def send_keys(self, *_): pass


class _Driver:
    """`grava_no_clique`: em qual clique de Salvar a GC passa a mostrar o comentário (0 = nunca)."""

    def __init__(self, grava_no_clique, com_bloco=True):
        self.grava_no_clique, self.com_bloco = grava_no_clique, com_bloco
        self.cliques_salvar = 0
        self.recargas = 0

    def execute_script(self, script, *args):
        if "click" in script and args and getattr(args[0], "nome", "") == "salvar":
            self.cliques_salvar += 1

    def find_element(self, by, valor):
        if valor == "body":
            if not self.com_bloco:
                return _El(texto="Toxicidade Analisando report 1")
            gravou = self.grava_no_clique and self.cliques_salvar >= self.grava_no_clique
            comentario = COMENTARIO if gravou else "C"
            return _El(texto=f"Resultado do Report:\nComentário:\n{comentario}\nResultado da analise:\n")
        return _El("campo")

    def refresh(self):
        self.recargas += 1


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


def test_gravou_de_primeira_nao_repete():
    d = _Driver(grava_no_clique=1)
    actions.marcar_como_invalido(d, CONFIG, "C", True, eh_hack=True, motivo="Link inválido")
    assert d.cliques_salvar == 1


def test_nao_gravou_na_primeira_e_regravou_na_segunda():
    d = _Driver(grava_no_clique=2)
    actions.marcar_como_invalido(d, CONFIG, "C", True, eh_hack=True, motivo="Link inválido")
    assert d.cliques_salvar == 2 and d.recargas >= 1


def test_nunca_gravou_acusa_erro_em_vez_de_dar_por_feito():
    d = _Driver(grava_no_clique=0)
    with pytest.raises(RuntimeError, match="não gravou"):
        actions.marcar_como_invalido(d, CONFIG, "C", True, eh_hack=True, motivo="Link inválido")
    assert d.cliques_salvar == 2


def test_pagina_sem_o_bloco_de_resultado_nao_acusa_erro_falso():
    d = _Driver(grava_no_clique=0, com_bloco=False)
    actions.marcar_como_invalido(d, CONFIG, "C", True, eh_hack=True, motivo="Link inválido")
    assert d.cliques_salvar == 1
