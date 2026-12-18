"""Quatro jogadores com link e descrição passam de 2000 no total; o limite é por texto, não pela soma."""
from app_unico import acoes_fluxo


def test_por_letra_tem_limite_proprio():
    assert acoes_fluxo.LIMITE_POR_LETRA >= 6 * 3 * acoes_fluxo.LIMITE_DADO
