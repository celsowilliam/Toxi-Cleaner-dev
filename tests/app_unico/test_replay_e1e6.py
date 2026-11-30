"""Rotas novas de E1/E6 que só leem, abrem um link ou geram prova NESTE PC. O Replay é de mentira."""
import pytest

from app_unico.contrato import ErroDeRota
from app_unico.secoes.replay import api, escritas, links, motor, voz

PARTIDA, SID, OUTRO = "9000001", "76561198000000001", "76561198000000002"
REF = voz._ref(PARTIDA, SID)
LINK = "https://drive.google.com/file/d/abcdefghij/view"


@pytest.fixture
def mundo(monkeypatch):
    m = type("M", (), {})()
    m.mandados, m.abertos, m.trava, m.prova = [], [], 1, LINK
    jogadores = [{"sid": SID, "nome": "Um", "gc": "111", "falas": [{"ini": 1.0, "fim": 2.0, "texto": "frase"}]},
                 {"sid": OUTRO, "nome": "Dois", "gc": "222", "falas": []}]
    chat = {"mensagens": [{"nome": "Um", "texto": "oi", "hora": "10:00"}, {"nome": "Dois", "texto": "ei", "hora": "10:01"}],
            "times": [{"nome": "A", "jogadores": [{"nome": "Um", "gc": "111"}, {"nome": "Dois", "gc": "222"}]}]}

    def ler(nome, *p):
        return {"voz_partida": {"jogadores": jogadores}, "chat_partida": chat,
                "report": {"semanas": [{"nome": "Semana 98", "jogadores": [{"id": "111", "partidas": [
                    {"id": PARTIDA, "veredito": {"prova": m.prova}, "rascunho": None}]}]}]}}[nome]

    def mandar(nome, corpo):
        m.mandados.append((nome, corpo))
        return {"jogadores": [{"titulo": f"Um - {PARTIDA}", "texto": "Voice: frase", "erro": ""}]} if nome == "prova_partida" \
            else {"salvos": 1}

    monkeypatch.setattr(motor, "ler", ler)
    monkeypatch.setattr(motor, "mandar", mandar)
    monkeypatch.setattr(motor, "estado", lambda: {"trava": m.trava, "time": {"perfil": {"nome": "Pessoa", "nick": "Nick"},
                                                                            "conectado": True}})
    monkeypatch.setattr(links.webbrowser, "open", lambda u: m.abertos.append(u) or True)
    return m


def recusa(codigo, funcao):
    with pytest.raises(ErroDeRota) as e:
        funcao()
    assert e.value.codigo == codigo


def prova(**mais):
    return api.ROTAS_LOCAIS["prova_partida"]({"partida": PARTIDA, "ref": REF, "frases": [{"i": 0, "ini": 1.0}],
                                              "mensagens": [{"i": 0, "hora": "10:00"}], **mais})


def test_quadro_so_le(mundo):
    assert api.ROTAS_LER["quadro"]({}) == {"ok": True, "nome": "Pessoa", "nick": "Nick", "conectado": True}
    assert mundo.mandados == []


def test_prova_de_voz_e_chat_vai_sem_drive(mundo):
    assert prova()["titulo"] == f"Um - {PARTIDA}"
    nome, corpo = mundo.mandados[0]
    assert nome == "prova_partida" and "drive" not in corpo and "reserva" not in corpo
    assert corpo["jogadores"] == [{"sid": SID, "nome": "Um", "gc": "111", "voz": ["frase"],
                                   "chat": [{"texto": "oi", "hora": "10:00"}]}]


@pytest.mark.parametrize("mais, codigo", [
    ({"mensagens": [{"i": 1, "hora": "10:01"}]}, "mensagem_de_outro_jogador"),
    ({"mensagens": [{"i": 0, "hora": "11:11"}]}, "tela_desatualizada"),
    ({"frases": [], "mensagens": []}, "selecao_invalida"),
    ({"drive": "C:/"}, "campo_nao_aceito"),
])
def test_prova_recusada_nao_chega_ao_replay(mundo, mais, codigo):
    recusa(codigo, lambda: prova(**mais))
    assert mundo.mandados == []


@pytest.mark.parametrize("rota, corpo", [
    ("prova_partida", {"partida": PARTIDA, "ref": REF, "frases": [{"i": 0, "ini": 1.0}], "mensagens": []}),
    ("prova_momentos", {"partida": PARTIDA, "momentos": [{"t": 60, "refs": [REF]}]}),
])
def test_replay_antigo_avisa_para_atualizar(mundo, rota, corpo):
    mundo.trava = None
    recusa("replay_desatualizado", lambda: api.ROTAS_LOCAIS[rota](corpo))
    assert mundo.mandados == []


def test_momentos_viram_recortes(mundo):
    assert api.ROTAS_LOCAIS["prova_momentos"]({"partida": PARTIDA, "momentos": [{"t": 75, "refs": [REF]}]})["salvos"] == 1
    assert mundo.mandados[0][1]["itens"] == [{"ini": 60, "fim": 85, "sids": [SID], "nome": "01-15"}]


@pytest.mark.parametrize("momentos", [[], [{"t": -1, "refs": [REF]}], [{"t": "1", "refs": [REF]}], [{"t": 1, "refs": []}],
                                      [{"t": 1, "refs": [REF]}] * 51])
def test_momentos_invalidos(mundo, momentos):
    recusa("momentos_invalidos", lambda: api.ROTAS_LOCAIS["prova_momentos"]({"partida": PARTIDA, "momentos": momentos}))
    assert mundo.mandados == []


PEDIDO = {"semana": "Semana 98", "jogador": "111", "partida": PARTIDA}


def test_abre_a_prova_do_veredito(mundo):
    api.ROTAS_LOCAIS["abrir_drive"](dict(PEDIDO))
    assert mundo.abertos == [LINK]


@pytest.mark.parametrize("prova_salva", ["", "https://exemplo.com/x", "https://drive.google.com.exemplo.com/file/d/abcdefghij",
                                         "javascript:alert(1)", "https://drive.google.com/file/d/abcdefghij/view?x=//mal"])
def test_so_abre_endereco_do_drive(mundo, prova_salva):
    mundo.prova = prova_salva
    recusa("sem_link", lambda: api.ROTAS_LOCAIS["abrir_drive"](dict(PEDIDO)))
    assert mundo.abertos == []


def test_abre_o_link_do_ultimo_envio(mundo):
    escritas.andar("c_caso", "feito", "ok", LINK)
    api.ROTAS_LOCAIS["abrir_drive"]({"caso": "c_caso"})
    recusa("sem_link", lambda: api.ROTAS_LOCAIS["abrir_drive"]({"caso": "c_outro"}))
    escritas.andar("", "nada")
    assert mundo.abertos == [LINK]
