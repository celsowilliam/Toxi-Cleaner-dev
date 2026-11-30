"""Rota do Limpar em lote (B4/F2). Cada teste falharia sem a proteção que descreve. Sem ação real: `rodar` é 501."""
import pytest

from app_unico.contrato import ErroDeRota
from app_unico.secoes.caso_aberto import api as caso_aberto
from app_unico.secoes.limpar_lote import api as lote


@pytest.fixture
def itens():
    fonte = [
        {"id": "101", "grupo": "revisao", "registro": {"jogadores": [{"id": "1"}, {"id": "2"}]}},
        {"id": "102", "grupo": "revisao", "registro": {"jogadores": []}},          # não consegui ler: fora da fila
        {"id": "103", "grupo": "revisao", "registro": {"jogadores": [{"id": "3"}]}},
        {"id": "104", "grupo": "aprovados", "registro": {"jogadores": [{"id": "9"}]}},  # não está em revisão
    ]
    caso_aberto.definir_fontes(itens=lambda: fonte)
    yield fonte
    caso_aberto.definir_fontes(itens=None)


def test_planejar_sem_quantidade_lista_todos_lidos(itens):
    r = lote.planejar({"quantidade_maxima": None})
    assert r["quantidade_maxima"] is None and r["total"] == 2 and r["nao_consegui_ler"] == 1
    assert [x["numero"] for x in r["fila"]] == ["101", "103"]


def test_planejar_respeita_quantidade(itens):
    r = lote.planejar({"quantidade_maxima": 1})
    assert r["quantidade_maxima"] == 1 and [x["numero"] for x in r["fila"]] == ["101"]


def test_planejar_recusa_quantidade_invalida(itens):
    # sem isto, 0 ou texto viraria "todos" em silêncio
    for valor in (0, 1001, "5", True):
        with pytest.raises(ErroDeRota) as e:
            lote.planejar({"quantidade_maxima": valor})
        assert (e.value.status, e.value.codigo) == (400, "quantidade_invalida")


def test_planejar_recusa_campo_extra_ou_ausente(itens):
    for corpo in ({}, {"quantidade_maxima": 1, "steam": "x"}):
        with pytest.raises(ErroDeRota) as e:
            lote.planejar(corpo)
        assert e.value.codigo == "campos_invalidos"


def test_planejar_nao_expoe_jogador(itens):
    r = lote.planejar({"quantidade_maxima": None})
    assert "jogadores" not in repr(r) and "'id': '1'" not in repr(r)


def test_rodar_e_sempre_501_e_nao_age(monkeypatch, itens):
    # protege: a rota nunca chega a preparar/confirmar nem a registrar ação
    import app_unico.acoes_fluxo as fluxo
    chamadas = []
    monkeypatch.setattr(fluxo, "Fluxo", lambda *a, **k: chamadas.append(1))
    for valor in (None, 5):
        with pytest.raises(ErroDeRota) as e:
            lote.rodar({"quantidade_maxima": valor})
        assert (e.value.status, e.value.codigo) == (501, "acao_real_desligada")
    assert chamadas == []


def test_rodar_valida_o_corpo_antes_do_501():
    with pytest.raises(ErroDeRota) as e:
        lote.rodar({"quantidade_maxima": 0})
    assert (e.value.status, e.value.codigo) == (400, "quantidade_invalida")


def test_rotas_registradas_no_lugar_certo():
    assert set(lote.ROTAS_LER) == {"planejar"} and set(lote.ROTAS_AGIR) == {"rodar"}
