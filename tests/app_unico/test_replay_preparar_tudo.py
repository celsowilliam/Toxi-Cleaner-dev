"""`preparar_tudo`: um clique em Abrir lê o chat e gera a partida no que faltar, sem repetir e sem ação real."""
import pytest

from app_unico.contrato import ErroDeRota
from app_unico.secoes.replay import api, motor

P = "9000001"


@pytest.fixture
def mundo(monkeypatch):
    m = type("M", (), {})()
    m.mandados = []
    m.estado = {"atual": None, "fila": [], "biblioteca": [], "limpas": [], "feitas": []}
    m.chat = {"estado": "nada"}
    monkeypatch.setattr(motor, "estado", lambda: m.estado)
    monkeypatch.setattr(motor, "ler", lambda nome, *a: m.chat)
    monkeypatch.setattr(motor, "mandar", lambda nome, corpo: m.mandados.append((nome, corpo)) or {})

    def proibido(*a):
        raise AssertionError("ação real")
    monkeypatch.setattr(motor, "agir", proibido)
    return m


def abrir(**mais):
    return api.ROTAS_LOCAIS["preparar_tudo"]({"partida": P, **mais})


def test_partida_nova_le_o_chat_e_gera_sozinha(mundo):
    assert abrir() == {"ok": True, "chat": "lendo", "voz": "na_fila"}
    assert mundo.mandados == [("chat_ler", {"id": P}),
                              ("gerar", {"ids": P, "alvo": "", "modelo": "large-v3-turbo", "abrir": False})]


@pytest.mark.parametrize("estado, chat, voz, esperado_chat", [
    ({"atual": {"id": P}}, {"estado": "lendo"}, "gerando", "lendo"),
    ({"fila": [{"id": P}]}, {"mensagens": []}, "na_fila", "lido"),
    ({"biblioteca": [{"id": P, "falas": 3}]}, {"mensagens": []}, "pronta", "lido"),
    ({"limpas": [P]}, {"mensagens": []}, "limpa", "lido"),
    ({"feitas": [{"id": P, "erro": "x"}]}, {"erro": "y"}, "erro", "erro"),
    ({"feitas": [{"id": P, "erro": None, "pronto": False}]}, {"mensagens": []}, "parada", "lido"),
    ({"feitas": [{"id": P, "erro": None, "pronto": True}]}, {"mensagens": []}, "pronta", "lido"),
])
def test_nao_repete_o_que_ja_esta_feito_falhou_ou_foi_parado(mundo, estado, chat, voz, esperado_chat):
    mundo.estado.update(estado)
    mundo.chat = chat
    assert abrir() == {"ok": True, "chat": esperado_chat, "voz": voz}
    assert mundo.mandados == []


def test_de_novo_repete_o_que_falhou(mundo):
    mundo.estado["feitas"] = [{"id": P, "erro": "x"}]
    mundo.chat = {"erro": "y"}
    assert abrir(de_novo=True) == {"ok": True, "chat": "lendo", "voz": "na_fila"}
    assert [n for n, _ in mundo.mandados] == ["chat_ler", "gerar"]


def test_so_o_que_a_aba_pediu(mundo):
    assert abrir(o_que=["chat"]) == {"ok": True, "chat": "lendo"}
    assert [n for n, _ in mundo.mandados] == ["chat_ler"]


@pytest.mark.parametrize("corpo", [{"partida": "abc"}, {"partida": P, "o_que": []}, {"partida": P, "o_que": ["drive"]},
                                   {"partida": P, "de_novo": "sim"}, {"partida": P, "semana": "Semana 1"}])
def test_pedido_errado_nao_faz_nada(mundo, corpo):
    with pytest.raises(ErroDeRota):
        api.ROTAS_LOCAIS["preparar_tudo"](corpo)
    assert mundo.mandados == []
