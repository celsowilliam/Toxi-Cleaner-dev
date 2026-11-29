"""Cartões somam tudo: válido + hack + smurf + hack/smurf + outros inválidos + revisão + erro + sem processar = encontrados."""
import pytest

from modulos.toxi.resumo import categoria_do_status, eh_revisao_manual, linha_resumo, texto_invalidos_detalhe, texto_parada, totais


def _fecha(t):
    return (t["valido"] + t["hack"] + t["smurf"] + t["hacksmurf"] + t["invalido"] + t["revisao"] + t["erro"]
            + t["sem_processar"])


def test_caso_real_do_dia_13():
    # 87 encontrados (48 processados + 39 sem processar): 15 válidos, 32 inválidos (sem hack/smurf), 1 revisão
    t = totais({"valido": 15, "invalido": 32, "revisao": 1}, 87)
    assert (t["valido"], t["invalido"], t["invalido_total"], t["revisao"], t["sem_processar"]) == (15, 32, 32, 1, 39)
    assert _fecha(t) == t["encontrados"] == 87
    assert linha_resumo(t) == ("Encontrados no dia 87 · Válidos 15 · Hack 0 · Smurf 0 · Hack/Smurf 0 · "
                               "Outros inválidos 32 · Revisão 1 · Erros 0 · Sem processar 39")


def test_hack_e_smurf_aparecem_separados_e_a_soma_fecha():
    t = totais({"valido": 2, "invalido": 1, "hack": 5, "smurf": 3, "hacksmurf": 1, "revisao": 1, "erro": 2}, 20)
    assert (t["hack"], t["smurf"], t["hacksmurf"], t["invalido"]) == (5, 3, 1, 1)
    assert t["invalido_total"] == 10 and t["sem_processar"] == 5 and _fecha(t) == 20
    assert "Hack 5 · Smurf 3 · Hack/Smurf 1" in linha_resumo(t)
    assert texto_invalidos_detalhe(t) == "Hack 5 · Smurf 3 · Hack/Smurf 1 · Outros 1"


def test_encontrados_nunca_menor_que_o_processado():
    assert totais({"valido": 5}, 0)["encontrados"] == 5 and totais({"valido": 5}, 3)["sem_processar"] == 0


@pytest.mark.parametrize("status,esperado", [
    ("Inválido - Hack ❌", "hack"), ("Inválido - Smurf ❌", "smurf"), ("Inválido - Hack/Smurf ❌", "hacksmurf"),
    ("Inválido - Hack ❌ (Simulado)", "hack"), ("Inválido - Duplicado ❌", "invalido"), ("inválido ❌", "invalido"),
    ("válido ✅", "valido"), ("Revisão Manual ⚠️", "revisao"), ("Cancelado 🛑", "revisao"), ("Erro de leitura ❌", "erro"),
])
def test_categoria_do_status(status, esperado):
    assert categoria_do_status(status) == esperado


@pytest.mark.parametrize("status,esperado", [
    ("Revisão Manual ⚠️", True), ("Revisão Manual ⚠️ (Simulado)", True),
    ("Cancelado 🛑", False),                      # cancelado não passou
    ("válido ✅", False), ("inválido ❌", False), ("Erro de leitura ❌", False), ("Inválido - Hack ❌", False), ("", False), (None, False),
])
def test_so_revisao_manual_de_verdade_passa(status, esperado):
    assert eh_revisao_manual(status) is esperado


def test_revisao_manual_conta_como_valido_sem_quebrar_a_soma():
    # 10 válidos, 4 em revisão (3 manuais + 1 cancelado), 6 inválidos, 20 encontrados
    t = totais({"valido": 10, "revisao": 4, "revisao_manual": 3, "invalido": 6}, 20)
    assert t["passou"] == 13 and t["revisao_manual"] == 3
    assert t["revisao"] == 4 and t["valido"] == 10             # os grupos continuam separados
    assert _fecha(t) == t["encontrados"] == 20                  # e a soma continua fechando (sem contar em dobro)
    assert t["invalido_total"] == 6


def test_cancelado_sozinho_nao_vira_valido():
    t = totais({"valido": 2, "revisao": 1, "revisao_manual": 0}, 3)
    assert t["passou"] == 2


def test_sem_revisao_manual_o_passou_e_o_valido():
    assert totais({"valido": 7, "invalido": 1}, 8)["passou"] == 7


def test_revisao_manual_nunca_passa_do_total_de_revisao():
    assert totais({"valido": 1, "revisao": 1, "revisao_manual": 5}, 2)["passou"] == 2


def test_texto_de_parada():
    assert texto_parada(48, 87, "parada pelo usuário") == "Processou 48 de 87 (parou: parada pelo usuário)"
    assert texto_parada(48, 87, "quantidade máxima").endswith("quantidade máxima)")
    assert texto_parada(10, 10, "") == "" and texto_parada(0, 0, "erro") == ""
    assert "motivo não informado" in texto_parada(1, 2, "")
