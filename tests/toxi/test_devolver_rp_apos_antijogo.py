"""Fim de uma análise por antijogo: oferece devolver os pontos da partida, já na tela de RP com nick, ID e papel."""
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from modulos.toxi import aplicar_punicoes as ap
from modulos.toxi import rp_visoes
from modulos.toxi.bot import rp
from tests.toxi.test_rp_ui import WorkerFalso, ler, textos


def _payload(**k):
    base = {"report_id": 10, "partida": "9100001", "motivo": "MAU USO CHAT", "prova": "https://youtu.be/x",
            "motivo_id": "5", "descricao": "d",
            "jogadores": [{"id": "111", "acao": 2, "motivo_id": "5"}]}
    base.update(k)
    return base


def test_oferece_quando_o_cartao_e_de_antijogo():
    p = _payload(motivo_id="4", jogadores=[{"id": "111", "acao": 2, "motivo_id": "4"}])
    assert ap.partida_para_devolver_rp(p) == "9100001"


@pytest.mark.parametrize("motivo_id", ["22", "28"])
def test_oferece_para_antijogo_4fun_e_antijogo_com_chat(motivo_id):
    p = _payload(jogadores=[{"id": "111", "acao": 1, "motivo_id": motivo_id}])
    assert ap.partida_para_devolver_rp(p) == "9100001"


@pytest.mark.parametrize("tipo", ["ANTIJOGO", "Anti-Jogo", "anti jogo"])
def test_oferece_quando_o_tipo_do_report_e_antijogo(tipo):
    assert ap.partida_para_devolver_rp(_payload(motivo=tipo)) == "9100001"


def test_nao_oferece_para_outros_motivos_nem_sem_partida_nem_sem_punicao():
    assert ap.partida_para_devolver_rp(_payload()) is None
    assert ap.partida_para_devolver_rp(_payload(motivo_id="4", partida="")) is None
    assert ap.partida_para_devolver_rp(_payload(motivo="ANTIJOGO", jogadores=[{"id": "111", "acao": None}])) is None


@pytest.fixture
def ui(monkeypatch):
    monkeypatch.setattr(rp_visoes, "RPWorker", WorkerFalso)
    WorkerFalso.ultimo = None
    page = MagicMock()
    pedidos = []
    cfg = SimpleNamespace(config_data={}, navegador=lambda: "edge", headless=lambda: True, limite=lambda: "100",
                          triagem_ocupada=lambda: False, admin=lambda: "T", aviso=lambda m, c=None: None,
                          pedir_nick=lambda jid, entregar: pedidos.append((jid, entregar)))
    r = rp_visoes.construir_rp(page, None, cfg)
    r.pedidos = pedidos
    return r


def test_abrir_partida_preenche_busca_e_mostra_nick_id_e_papel(ui):
    ui.abrir_partida(9100001, {"9000001": {"nick": "Zeca", "papel": "Reportado"},
                               "9000002": {"nick": "Ana", "papel": "Reportante"}})
    assert ui._internos.txt_partida.value == "9100001"
    assert WorkerFalso.ultimo.comandos == [{"tipo": "buscar_partida", "id": 9100001}]
    ui.tratar(("rp_partida", rp.parse_partida(ler("partida.html"))))
    tela = textos(ui.pagina_partida)
    assert "Zeca" in tela and "Ana" in tela and "ID 9000001" in tela
    assert "Reportado" in tela and "Reportante" in tela
    # quem a análise não conhece tem o nick pedido em segundo plano
    pedidos = {jid for jid, _ in ui.pedidos}
    assert "9000001" not in pedidos and "9000002" not in pedidos and pedidos


def test_nick_pedido_chega_e_aparece_no_lugar_do_carregando(ui):
    ui.abrir_partida(9100001, {})
    ui.tratar(("rp_partida", rp.parse_partida(ler("partida.html"))))
    jid, entregar = ui.pedidos[0]
    antes = ui._internos  # noqa: F841
    assert "Carregando…" in textos(ui.pagina_partida)
    entregar({"nick": "Fulano"})
    assert "Fulano" in textos(ui.pagina_partida)
    ui.pedidos[1][1]({"erro": "x"})
    assert "Nick indisponível" in textos(ui.pagina_partida)
