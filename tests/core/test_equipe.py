import datetime as dt
import json

import pytest

from toxigarga_core.history import (
    AcessoNegado, ClienteEquipe, ErroEquipe, ErroPermanente, ErroTemporario, LeitorHistorico, LimiteExcedido,
    SemPermissaoLeitura,
)

CODIGO = "tg_" + "ab" * 20
CHAVE = "chave-anon-sintetica"
URL = "https://x.supabase.co"


class Falso:
    def __init__(self, status=200, resposta=None):
        self.status = status
        self.resposta = {"ok": True} if resposta is None else resposta
        self.chamadas = []

    def __call__(self, metodo, url, cab, corpo, timeout):
        self.chamadas.append((metodo, url, dict(cab), json.loads(corpo)))
        return self.status, json.dumps(self.resposta)


def cliente(falso, gcid="1234567", nome="Ana"):
    return ClienteEquipe(URL, CHAVE, CODIGO, gcid, nome, transporte=falso)


def test_codigo_vai_no_corpo_nunca_na_url_e_nao_aparece_no_repr():
    f = Falso(200, {"ok": True, "versao": 3})
    c = cliente(f)
    assert c.validar() == {"versao": 3}
    _metodo, url, cab, corpo = f.chamadas[0]
    assert url == f"{URL}/rest/v1/rpc/equipe_validar" and CODIGO not in url
    assert corpo == {"p_codigo": CODIGO, "p_gcid": "1234567", "p_nome": "Ana"} and cab["apikey"] == CHAVE
    assert CODIGO not in repr(c) and CHAVE not in repr(c)


def test_gravacoes_levam_o_admin_gcid_e_nome_e_nunca_dispositivo():
    f = Falso(200, {"ok": True, "recebidos": 2, "recebidas": 1, "importadas": 4, "smurfs": 1, "principais": 2})
    c = cliente(f)
    assert c.registrar_eventos([{"id": "a"}, {"id": "b"}]) == 2
    assert c.registrar_execucoes([{"id": "x"}]) == 1
    assert c.placar_registrar("2026-10-18", 1, 2) == {"smurfs": 1, "principais": 2}
    assert c.placar_importar([{"dia": "2026-10-01", "smurfs": 1}]) == 4
    for _m, url, _cab, corpo in f.chamadas:
        assert (corpo["p_gcid"], corpo["p_nome"]) == ("1234567", "Ana") and corpo["p_codigo"] == CODIGO
        assert "dispositivo" not in json.dumps(corpo).lower() and "dispositivo" not in url
    assert f.chamadas[2][3] == {"p_codigo": CODIGO, "p_gcid": "1234567", "p_nome": "Ana",
                                "p_dia": "2026-10-18", "p_smurfs": 1, "p_principais": 2}


def test_leituras_so_enviam_o_codigo():
    f = Falso(200, {"ok": True, "linhas": [{"dia": "2026-10-18"}]})
    c = cliente(f)
    assert c.resumo_limpezas(dt.date(2026, 10, 1), "2026-10-18", "123456") == [{"dia": "2026-10-18"}]
    assert f.chamadas[0][3] == {"p_codigo": CODIGO, "p_desde": "2026-10-01", "p_ate": "2026-10-18", "p_gcid": "123456"}
    c.placar_ler("2026-10-01", "2026-10-18")
    assert "p_nome" not in f.chamadas[1][3]


def test_ler_historico_via_rpc():
    f = Falso(200, {"ok": True, "linhas": [{"id": "1", "admin_id": "1234567", "admin_nome": "Ana"}]})
    assert cliente(f).ler_historico(50, "garga") == [{"id": "1", "admin_id": "1234567", "admin_nome": "Ana"}]
    _m, url, _cab, corpo = f.chamadas[0]
    assert url.endswith("/rpc/ler_historico") and corpo == {"p_codigo": CODIGO, "p_limite": 50, "p_modulo": "garga", "p_desde": None}


@pytest.mark.parametrize("erro,cls", [("acesso_negado", AcessoNegado), ("limite_excedido", LimiteExcedido),
                                      ("gcid_invalido", ErroEquipe), ("dia_invalido", ErroEquipe)])
def test_erros_do_servidor(erro, cls):
    with pytest.raises(cls) as e:
        cliente(Falso(200, {"ok": False, "erro": erro})).dia_limpo("2026-10-18")
    assert CODIGO not in str(e.value)


def test_http_temporario_e_permanente():
    with pytest.raises(ErroTemporario):
        cliente(Falso(503)).validar()
    with pytest.raises(ErroTemporario):
        cliente(Falso(429)).validar()
    with pytest.raises(ErroPermanente):
        cliente(Falso(404)).validar()


def test_exige_https_e_campos():
    with pytest.raises(ValueError):
        ClienteEquipe("http://x.com", CHAVE, CODIGO)
    with pytest.raises(ValueError):
        ClienteEquipe("https://x.com", CHAVE, "")


# ---------------------------------------------------------------- leitor do histórico da equipe (via RPC)
def test_leitor_usa_a_rpc_e_nunca_a_tabela():
    f = Falso(200, {"ok": True, "linhas": [{"id": "1"}, "lixo", {"id": "2"}]})
    leitor = LeitorHistorico(URL, CHAVE, CODIGO, transporte=f)
    assert leitor.listar(limite=5000) == [{"id": "1"}, {"id": "2"}]
    metodo, url, _cab, corpo = f.chamadas[0]
    assert metodo == "POST" and "/rpc/ler_historico" in url and "/historico" not in url.replace("ler_historico", "")
    assert corpo["p_limite"] == 1000 and corpo["p_codigo"] == CODIGO         # teto de 1000 linhas
    assert CODIGO not in repr(leitor) and CHAVE not in repr(leitor)


def test_leitor_codigo_rotacionado_vira_sem_permissao_sem_vazar_o_codigo():
    f = Falso(200, {"ok": False, "erro": "acesso_negado"})
    with pytest.raises(SemPermissaoLeitura) as e:
        LeitorHistorico(URL, CHAVE, CODIGO, transporte=f).listar()
    assert CODIGO not in str(e.value) and CHAVE not in str(e.value)


def test_leitor_erros_de_rede_e_limite():
    with pytest.raises(ErroTemporario):
        LeitorHistorico(URL, CHAVE, CODIGO, transporte=Falso(503)).listar()
    with pytest.raises(ErroTemporario):
        LeitorHistorico(URL, CHAVE, CODIGO, transporte=Falso(200, {"ok": False, "erro": "limite_excedido"})).listar()
    with pytest.raises(ValueError):
        LeitorHistorico(URL, CHAVE, "")


def test_reports_limpos_gravam_com_o_admin_e_leem_so_com_o_codigo():
    f = Falso(200, {"ok": True, "recebidas": 2, "linhas": [{"report_id": "1"}]})
    c = cliente(f)
    assert c.registrar_reports([{"report_id": "1"}, {"report_id": "2"}]) == 2
    assert c.ler_reports(dt.date(2026, 11, 1), "2026-11-09") == [{"report_id": "1"}]
    (_m, url1, _c1, corpo1), (_m2, url2, _c2, corpo2) = f.chamadas
    assert url1.endswith("/rpc/registrar_reports") and (corpo1["p_gcid"], corpo1["p_nome"]) == ("1234567", "Ana")
    assert url2.endswith("/rpc/ler_reports")
    assert corpo2 == {"p_codigo": CODIGO, "p_desde": "2026-11-01", "p_ate": "2026-11-09"}
