"""Limpar Toxi: o Nome do staff é obrigatório para iniciar o robô (página falsa, sem navegador,
sem ler/gravar preferências reais e sem rede)."""
from types import SimpleNamespace

import pytest

from modulos.toxi import visoes


class PaginaFalsa:
    def __init__(self):
        self.window = SimpleNamespace()
        self.overlay = []
        self.snack_bar = None
        self.abertos = []

    def update(self, *a, **k):
        pass

    def add(self, *a):
        pass

    def open(self, controle):
        self.abertos.append(controle)

    def close(self, controle):
        pass

    def run_task(self, *a, **k):
        pass


class WorkerFalso:
    criados = []

    def __init__(self, config, staff_nome, staff_inicial, data_str, navegador, modo_automatico, qtd, fila, **kw):
        self.args = (staff_nome, staff_inicial, data_str, navegador, modo_automatico, qtd)
        self.kw = kw
        self.iniciado = False
        WorkerFalso.criados.append(self)

    def start(self):
        self.iniciado = True

    def is_alive(self):
        return self.iniciado

    def __getattr__(self, nome):  # pausar/retomar/parar etc.
        return lambda *a, **k: None


@pytest.fixture
def toxi(monkeypatch):
    WorkerFalso.criados = []
    salvos = []
    monkeypatch.setattr(visoes, "carregar_preferencias_usuario", lambda: {"nome": "", "inicial": ""})
    monkeypatch.setattr(visoes, "salvar_preferencias_usuario", lambda dados: salvos.append(dict(dados)))
    monkeypatch.setattr(visoes, "carregar_config", lambda fila: {})
    monkeypatch.setattr(visoes, "BotWorker", WorkerFalso)
    h = visoes.construir(PaginaFalsa())
    h.salvos = salvos
    return h


@pytest.mark.parametrize("valor", ["", "   ", "\t \n"])
def test_nome_vazio_ou_so_espacos_nao_inicia_e_marca_o_campo(toxi, valor):
    toxi.val_nome.value = valor
    toxi.iniciar_triagem(None)
    assert WorkerFalso.criados == []
    assert toxi.val_nome.error_text == "Informe seu nome para iniciar"
    assert toxi.val_nome.border_color == visoes.COLOR_DANGER


def test_nome_valido_inicia_e_sem_erro(toxi):
    toxi.val_nome.value = "  Celso Ferreira "
    toxi.val_nome.on_change(None)  # digitação: calcula a inicial como no app
    toxi.iniciar_triagem(None)
    assert len(WorkerFalso.criados) == 1 and WorkerFalso.criados[0].iniciado
    assert WorkerFalso.criados[0].args[0] == "Celso Ferreira"
    assert not toxi.val_nome.error_text


def test_erro_some_quando_o_nome_e_preenchido_e_nome_continua_salvo(toxi):
    toxi.val_nome.value = ""
    toxi.iniciar_triagem(None)
    assert toxi.val_nome.error_text
    toxi.val_nome.value = "Ana Souza"
    toxi.val_nome.on_change(None)  # digitação: auto_salvar
    assert not toxi.val_nome.error_text and toxi.val_nome.border_color == "transparent"
    assert toxi.salvos and toxi.salvos[-1]["nome"] == "Ana Souza"


def test_invalidacao_em_massa_exige_o_nome_antes_de_abrir_o_dialogo(toxi):
    toxi.val_nome.value = "  "
    toxi.abrir_modal_massa(None)
    assert toxi.val_nome.error_text and WorkerFalso.criados == []
    toxi.val_nome.value = "Ana Souza"
    toxi.val_nome.on_change(None)
    toxi.abrir_modal_massa(None)  # nome válido: abre o diálogo (page.open da página falsa), sem exceção
    assert WorkerFalso.criados == []  # só abrir o diálogo não inicia nada
