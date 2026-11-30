"""Histórico > Equipe: filtro por módulo (punições do Garga, pedido F4 de 30/11). Leitor FALSO: nenhuma rede."""
import pytest

from app_unico.contrato import ErroDeRota
from app_unico.secoes.historico import api


@pytest.fixture(autouse=True)
def _fontes_limpas(monkeypatch):
    monkeypatch.setattr(api, "_fontes", {k: None for k in api._fontes})


class _Leitor:
    def __init__(self):
        self.pedidos = []

    def listar(self, limite=300, modulo=None, desde=None):
        self.pedidos.append({"limite": limite, "modulo": modulo})
        if modulo == "garga":
            return [{"id": 7, "modulo": "garga", "tipo": "ban", "alvo": "x", "payload": {"acao": "ban"},
                     "admin_nome": "C", "criado_em": "2026-11-10T10:00:00+00:00"}]
        return []


def _leitor(monkeypatch):
    leitor = _Leitor()
    api.definir_fontes(criar_leitor=lambda: leitor)
    return leitor


def test_padrao_nao_filtra_por_modulo(monkeypatch):
    leitor = _leitor(monkeypatch)
    api.equipe({})
    assert leitor.pedidos == [{"limite": 300, "modulo": None}]


def test_punicoes_do_garga_pedem_o_modulo_garga_na_nuvem(monkeypatch):
    leitor = _leitor(monkeypatch)
    r = api.equipe({"modulo": "garga"})
    assert leitor.pedidos == [{"limite": 300, "modulo": "garga"}]
    assert [x["id"] for x in r["registros"]] == ["7"]


def test_modulo_toxi_pede_toxi(monkeypatch):
    leitor = _leitor(monkeypatch)
    api.equipe({"modulo": "toxi"})
    assert leitor.pedidos == [{"limite": 300, "modulo": "toxi"}]


@pytest.mark.parametrize("valor", ["replay", "GARGA; drop", ""])
def test_modulo_fora_da_lista_e_400_e_nao_chama_a_nuvem(monkeypatch, valor):
    leitor = _leitor(monkeypatch)
    if valor == "":
        api.equipe({"modulo": valor})          # vazio vira o padrão "todos"
        assert leitor.pedidos == [{"limite": 300, "modulo": None}]
        return
    with pytest.raises(ErroDeRota) as e:
        api.equipe({"modulo": valor})
    assert (e.value.status, e.value.codigo) == (400, "modulo_invalido")
    assert leitor.pedidos == []
