import datetime as dt
import json

import pytest

from toxigarga_core.history import (
    AcessoNegado, ClienteEquipe, ErroEquipe, ErroPermanente, ErroTemporario, LimiteExcedido,
)

CODIGO = "tg_" + "ab" * 20
CHAVE = "chave-anon-sintetica"


class Falso:
    def __init__(self, status=200, resposta=None):
        self.status = status
        self.resposta = {"ok": True} if resposta is None else resposta
        self.chamadas = []

    def __call__(self, metodo, url, cab, corpo, timeout):
        self.chamadas.append((metodo, url, dict(cab), json.loads(corpo)))
        return self.status, json.dumps(self.resposta)


def cliente(falso):
    return ClienteEquipe("https://x.supabase.co", CHAVE, CODIGO, transporte=falso)


def test_codigo_vai_no_corpo_nunca_na_url_e_nao_aparece_no_repr():
    f = Falso(200, {"ok": True, "nome": "A", "admin_id": "1", "papel": "admin"})
    c = cliente(f)
    assert c.quem_sou_eu() == {"nome": "A", "admin_id": "1", "papel": "admin"}
    _metodo, url, cab, corpo = f.chamadas[0]
    assert url == "https://x.supabase.co/rest/v1/rpc/quem_sou_eu" and CODIGO not in url
    assert corpo == {"p_codigo": CODIGO} and cab["apikey"] == CHAVE
    assert CODIGO not in repr(c) and CHAVE not in repr(c)


def test_resumo_serializa_datas():
    f = Falso(200, {"ok": True, "linhas": [{"dia": "2026-10-18"}]})
    c = cliente(f)
    assert c.resumo_limpezas(dt.date(2026, 10, 1), "2026-10-18", "123") == [{"dia": "2026-10-18"}]
    assert f.chamadas[0][3] == {"p_codigo": CODIGO, "p_desde": "2026-10-01", "p_ate": "2026-10-18",
                                "p_admin_id": "123"}


def test_placar_devolve_total_da_pessoa():
    c = cliente(Falso(200, {"ok": True, "smurfs": 5, "principais": 7}))
    assert c.placar_registrar("d-1", "2026-10-18", 3, 4) == {"smurfs": 5, "principais": 7}


@pytest.mark.parametrize("erro,cls", [("acesso_negado", AcessoNegado), ("limite_excedido", LimiteExcedido),
                                      ("ultimo_admin", ErroEquipe), ("dia_invalido", ErroEquipe)])
def test_erros_do_servidor(erro, cls):
    with pytest.raises(cls) as e:
        cliente(Falso(200, {"ok": False, "erro": erro})).dia_limpo("2026-10-18")
    assert CODIGO not in str(e.value)


def test_http_temporario_e_permanente():
    with pytest.raises(ErroTemporario):
        cliente(Falso(503)).quem_sou_eu()
    with pytest.raises(ErroTemporario):
        cliente(Falso(429)).quem_sou_eu()
    with pytest.raises(ErroPermanente):
        cliente(Falso(404)).quem_sou_eu()


def test_admin_devolve_codigo_novo():
    c = cliente(Falso(200, {"ok": True, "codigo": "tg_novo"}))
    assert c.admin_criar_pessoa("Ana", "99", "membro") == "tg_novo"
    assert c.admin_regerar_codigo("99") == "tg_novo"


def test_exige_https_e_campos():
    with pytest.raises(ValueError):
        ClienteEquipe("http://x.com", CHAVE, CODIGO)
    with pytest.raises(ValueError):
        ClienteEquipe("https://x.com", CHAVE, "")
