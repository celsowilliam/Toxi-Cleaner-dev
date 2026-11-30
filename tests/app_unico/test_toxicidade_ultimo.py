"""B1 (pedido de 30/11): último dia limpo compartilhado pela nuvem da equipe. Só leitura, com a nuvem FALSA: nenhuma rede."""
import logging
from datetime import datetime

import pytest

from app_unico.contrato import ErroDeRota, Registro
from app_unico.secoes.toxicidade_dia import api
from toxigarga_core.history import conexao
from toxigarga_core.history.equipe import LimiteExcedido


@pytest.fixture(autouse=True)
def _fontes_limpas(monkeypatch):
    monkeypatch.setattr(api, "_fontes", {**api._fontes, "ultimo": None})


class _Cliente:
    def __init__(self, resposta=None, erro=None):
        self.resposta, self.erro = resposta, erro

    def ultimo_dia_limpo(self):
        if self.erro:
            raise self.erro
        return self.resposta


def _com(resposta=None, erro=None):
    api.definir_fontes(ultimo=lambda: _Cliente(resposta, erro).ultimo_dia_limpo())


def _erro(params=None):
    with pytest.raises(ErroDeRota) as e:
        api.ultimo(params if params is not None else {})
    return e.value.status, e.value.codigo


def test_rota_de_leitura_e_nenhuma_acao():
    reg = Registro()
    reg.adicionar("toxicidade_dia", ler=api.ROTAS_LER, agir=api.ROTAS_AGIR)
    assert api.ROTAS_AGIR == {}
    assert "ultimo" in [r for _s, r, e in reg.listar() if e == "ler"]


def test_limpo_devolve_dia_em_br_quem_e_quando_sem_espacos_sobrando():
    _com({"limpo": True, "dia": "2026-11-29", "por": "  Celso   Williams ", "quando": "2026-11-29T23:10:00-03:00"})
    r = api.ultimo({})
    esperado = datetime.fromisoformat("2026-11-29T23:10:00-03:00").astimezone().strftime("%d/%m/%Y %H:%M")
    assert r == {"limpo": True, "dia": "29/11/2026", "por": "Celso Williams", "quando": esperado}


def test_nuvem_sem_limpeza_completa_e_limpo_falso_e_nao_erro():
    _com({"limpo": False})
    assert api.ultimo({}) == {"limpo": False, "dia": None, "por": "", "quando": None}


def test_sem_conexao_com_a_equipe_e_409():
    api.definir_fontes(ultimo=lambda: None)
    assert _erro() == (409, "equipe_nao_conectada")


def test_falha_de_rede_e_503_nao_consegui_ler_e_nunca_limpo_falso(caplog):
    caplog.set_level(logging.WARNING, logger="app_unico.toxicidade_dia")
    _com(erro=OSError("sem internet 10.1.2.3"))
    assert _erro() == (503, "nao_consegui_ler")
    texto = " ".join(r.getMessage() for r in caplog.records)
    assert "OSError" in texto and "10.1.2.3" not in texto


def test_limite_de_leituras_e_503_com_o_proprio_codigo():
    _com(erro=LimiteExcedido("limite"))
    assert _erro() == (503, "limite_de_leituras")


@pytest.mark.parametrize("resposta", [{"limpo": "sim"}, {"limpo": True, "dia": "29/11/2026"}, "texto", []])
def test_resposta_fora_do_contrato_e_503_nunca_limpo_no_lugar(resposta):
    _com(resposta)
    assert _erro() == (503, "nao_consegui_ler")


def test_campos_a_mais_sao_400():
    _com({"limpo": False})
    assert _erro({"data": "29/11/2026"}) == (400, "campos_invalidos")


def test_sem_fonte_injetada_usa_o_cliente_real_e_sem_conexao_da_409(monkeypatch):
    monkeypatch.setattr(conexao, "cliente_equipe", lambda *a, **k: None)
    assert _erro() == (409, "equipe_nao_conectada")


def test_sem_fonte_injetada_usa_o_cliente_real_com_a_resposta_dele(monkeypatch):
    monkeypatch.setattr(conexao, "cliente_equipe", lambda *a, **k: _Cliente({"limpo": False}))
    assert api.ultimo({}) == {"limpo": False, "dia": None, "por": "", "quando": None}
