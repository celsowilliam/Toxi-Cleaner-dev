"""Aviso ao denunciante (alerta "Denúncia bem-sucedida") e devolução de pontos sem o infrator."""
import pytest

from modulos.toxi import aplicar_punicoes as ap
from modulos.toxi import punicoes_aplicadas as pa
from tests.toxi.test_aplicar_punicoes import _payload


@pytest.fixture(autouse=True)
def _registro(tmp_path, monkeypatch):
    monkeypatch.setattr(pa, "_caminho", lambda: str(tmp_path / "p.json"))


def test_sem_marcar_nada_muda():
    assert ap.reportante_a_avisar(_payload()) is None
    assert ap.jogadores_alerta(_payload()) == ["444"]


def test_marcado_o_denunciante_recebe_denuncia_ok_depois_dos_alertas():
    pay = _payload(alertar_reportante=True, nome="Celso")
    assert ap.reportante_a_avisar(pay) == "1412514"
    assert ap.jogadores_alerta(pay) == ["444", "1412514"]
    assert ap.alertas_por_jogador(pay)["1412514"]["chave"] == "denuncia_ok"
    etapas = ap.montar_configs(pay, admin_id="9")
    ids = [i for e in etapas for i in e["smurfs_ids"]]
    assert "1412514" in ids and "1412514" not in etapas[0]["smurfs_ids"]      # nunca entra na punição
    assert ap.resultado_do_report(pay)[1].count("1412514") == 0               # nem no comentário


def test_ninguem_punido_nao_avisa():
    pay = _payload(alertar_reportante=True, jogadores=[{"id": "333", "acao": "nada"}])
    assert ap.reportante_a_avisar(pay) is None


def test_denunciante_que_tambem_e_reportado_nao_recebe_o_aviso():
    pay = _payload(alertar_reportante=True, reportante_id="111")
    assert ap.reportante_a_avisar(pay) is None


def test_id_invalido_do_denunciante_recusa_a_aplicacao_inteira():
    pay = _payload(alertar_reportante=True, reportante_id="abc/../1")
    assert ap.reportante_a_avisar(pay) is None            # a tela não quebra
    with pytest.raises(ap.ErroAplicacao):
        ap.montar_configs(pay, admin_id="9")


def test_reaplicar_nao_avisa_o_denunciante_de_novo_mas_repetir_avisa():
    pay = _payload(alertar_reportante=True)
    pa.registrar(10, "1412514", "Alerta")
    assert ap.reportante_a_avisar(ap.marcar_ja_aplicados(pay)) is None
    assert ap.reportante_a_avisar(ap.marcar_ja_aplicados(pay, repetir=True)) == "1412514"


def test_devolver_pontos_tambem_oferece_com_alerta_antijogo_mas_nao_sem_antijogo():
    so_alerta = _payload(motivo="ANTIJOGO", motivo_id="", jogadores=[{"id": "444", "acao": "alerta", "alerta": "toxicidade_antijogo"}])
    assert ap.partida_para_devolver_rp(so_alerta) == "28066362"
    outro = _payload(motivo="Xingamento", motivo_id="1", jogadores=[{"id": "444", "acao": "alerta", "alerta": "votekick"}])
    assert ap.partida_para_devolver_rp(outro) is None


def test_painel_marca_punido_e_so_mostra_o_aviso_com_punicao():
    from tests.toxi.test_analise_simples import DADOS_T6, _painel
    p, env = _painel(DADOS_T6)
    assert not p.rodape.content.controls[1].visible        # sem punição: sem a opção
    p.definir_acao("111", 2)
    cb = p.rodape.content.controls[1]
    assert cb.visible and cb.value is False                # desligado por padrão
    p.definir_acao("111", "nada")
    assert not cb.visible
