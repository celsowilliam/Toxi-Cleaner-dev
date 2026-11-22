"""Concluir o report como Inválido ou Insuficiente (ninguém punido): grava o resultado e o comentário na GC."""
from types import SimpleNamespace

import pytest

from modulos.toxi import aplicar_punicoes as apl
from tests.toxi.test_analise_simples import _painel


def _marcar(p, valor):
    p.seg_resultado._clicou(valor)


def test_todos_em_nada_exige_invalido_ou_insuficiente():
    p, env = _painel()
    for jid in ("111", "222"):
        p.definir_acao(jid, "nada")
        p.concluir_jogador(jid)
    assert p.btn_final.disabled and "Inválido ou Insuficiente" in p.txt_faltam.value
    p.simular()
    assert env == []


def test_invalido_libera_sem_decidir_jogadores_e_monta_o_comentario():
    p, env = _painel()
    _marcar(p, "Inválido")
    p.tf_obs_resultado.value = "  duplicado   do #123 "
    assert not p.btn_final.disabled
    p.simular()
    pay = env[0]
    assert pay["resultado"] == "Inválido" and pay["resultado_sem_punicao"] == "Inválido"
    assert pay["comentario"] == "Celso - Inválido: duplicado do #123"
    assert all(j["acao"] == "nada" for j in pay["jogadores"])
    assert apl.resultado_do_report(pay) == ("Inválido", "Celso - Inválido: duplicado do #123")
    etapas = apl.montar_configs(pay, admin_id="1")
    assert len(etapas) == 1 and etapas[0]["toxicidade"]["resultado"] == "Inválido"


def test_clicar_de_novo_desmarca_e_punir_alguem_esconde_a_opcao():
    p, _ = _painel()
    _marcar(p, "Insuficiente")
    _marcar(p, "Insuficiente")
    assert p.payload()["resultado_sem_punicao"] == ""
    _marcar(p, "Insuficiente")
    p.definir_acao("111", "alerta")
    assert not p.bloco_resultado.visible and p.payload()["resultado_sem_punicao"] == ""


@pytest.mark.parametrize("pay, erro", [
    ({"resultado_sem_punicao": "Banido", "nome": "Celso", "jogadores": []}, "desconhecido"),
    ({"resultado_sem_punicao": "Inválido", "nome": "Celso", "jogadores": [{"id": "1", "acao": 2}]}, "punição"),
    ({"resultado_sem_punicao": "Inválido", "nome": "", "jogadores": []}, "nome"),
])
def test_aplicacao_recusa_combinacao_contraditoria(pay, erro):
    with pytest.raises(apl.ErroAplicacao, match=erro):
        apl.resultado_do_report(pay)
