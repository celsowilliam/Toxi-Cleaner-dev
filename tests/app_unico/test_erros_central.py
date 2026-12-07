"""Tratamento central de erros: causa em português, sem dado sensível, e a recusa prevista continua como era."""
from toxigarga_core import erros


def test_causas_externas_conhecidas():
    assert erros.explicar(TimeoutError("x"))["o_que"] == "O site demorou demais"
    assert erros.explicar(RuntimeError("net::ERR_INTERNET_DISCONNECTED"))["o_que"] == "Sem conexão"
    assert "o login do Google venceu" == erros.explicar(RuntimeError("invalid_grant"))["por_que"]


def test_detalhe_tecnico_so_tipo_e_linha():
    try:
        raise RuntimeError("fulano https://x.com/a")
    except RuntimeError as e:
        t = erros.detalhe_tecnico(e)
    assert t.startswith("RuntimeError em test_erros_central.py:") and "fulano" not in t
