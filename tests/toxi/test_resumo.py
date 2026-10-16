"""Cartões somam tudo: válido + inválido + revisão + erro + sem processar = encontrados no dia."""
from modulos.toxi.resumo import linha_resumo, texto_parada, totais


def test_caso_real_do_dia_13():
    # 87 encontrados (48 processados + 39 sem processar): 15 válidos, 32 inválidos, 1 revisão
    t = totais({"valido": 15, "invalido": 32, "smurf": 0, "revisao": 1, "erro": 0}, 87)
    assert (t["valido"], t["invalido"], t["revisao"], t["erro"], t["sem_processar"]) == (15, 32, 1, 0, 39)
    assert t["valido"] + t["invalido"] + t["revisao"] + t["erro"] + t["sem_processar"] == t["encontrados"] == 87
    assert linha_resumo(t) == ("Encontrados no dia 87 · Válidos 15 · Inválidos 32 · Revisão 1 · Erros 0 · Sem processar 39")


def test_smurf_conta_como_invalido_e_erro_entra_na_soma():
    t = totais({"valido": 2, "invalido": 1, "smurf": 3, "revisao": 1, "erro": 2}, 12)
    assert t["invalido"] == 4 and t["sem_processar"] == 3
    assert t["valido"] + t["invalido"] + t["revisao"] + t["erro"] + t["sem_processar"] == 12


def test_encontrados_nunca_menor_que_o_processado():
    assert totais({"valido": 5}, 0)["encontrados"] == 5 and totais({"valido": 5}, 3)["sem_processar"] == 0


def test_texto_de_parada():
    assert texto_parada(48, 87, "parada pelo usuário") == "Processou 48 de 87 (parou: parada pelo usuário)"
    assert texto_parada(48, 87, "quantidade máxima").endswith("quantidade máxima)")
    assert texto_parada(10, 10, "") == "" and texto_parada(0, 0, "erro") == ""
    assert "motivo não informado" in texto_parada(1, 2, "")
