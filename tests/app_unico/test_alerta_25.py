"""Teto do alerta: 100 contas (pedido do Celso); as demais modalidades seguem em 12."""
from app_unico.secoes.punir import rascunho


def test_teto_do_alerta_e_das_punicoes():
    assert rascunho.MAX_ALERTA == len(rascunho.LETRAS) == len(set(rascunho.LETRAS)) == 100
    assert rascunho.MAX_CONTAS == 12
