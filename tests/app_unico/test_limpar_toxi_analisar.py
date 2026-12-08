"""Analisar: lê e classifica o dia sem clicar, sem histórico, sem registro e sem último dia."""
import pytest

from app_unico.contrato import ErroDeRota
from app_unico.secoes.limpar_toxi import api
from modulos.toxi import limpar_app
from tests.app_unico.test_limpar_toxi_motor import CONFIG, mundo  # noqa: F401
from toxigarga_core.acoes.registro import RegistroAcoes


@pytest.fixture
def secao(mundo, monkeypatch):
    api.definir_fabrica(lambda staff: limpar_app.MotorLimparApp(CONFIG, staff, "edge", RegistroAcoes()))
    monkeypatch.setitem(api._estado, "job", None)
    gravou = []
    monkeypatch.setattr(limpar_app.MotorLimparApp, "gravar_ultimo_dia", lambda self, d: gravou.append(d))
    yield mundo, gravou
    api.definir_fabrica(None)


def _analisar():
    api.analisar({"data": "04/12/2026"})
    api._estado["job"]._thread.join(10)
    return api.estado({})


def test_analisa_sem_mudar_nada(secao):
    mundo, gravou = secao
    mundo.numeros = ["104", "103", "102", "101"]
    mundo.status = {"101": "revisao", "102": "valido", "103": "falha"}
    r = _analisar()
    assert r["estado"] == "terminou" and r["analise"] is True and r["ultimo_dia_gravado"] is None
    assert [(c["numero"], c["grupo"]) for c in r["cards"]] == [("101", "revisao"), ("102", "valido"), ("103", "revisao"), ("104", "invalido")]
    assert r["cards"][3]["motivo"] == "Sem provas" and r["cards"][2]["motivo"]
    assert mundo.cliques == [] and mundo.vistos == [] and gravou == []     # vistos = histórico/equipe do antigo


def test_so_abre_report_que_a_analise_listou(secao, monkeypatch):
    abertos = []
    monkeypatch.setitem(api._estado, "abrir_url", lambda url: abertos.append(url) or True)
    _analisar()
    assert api.abrir_report({"numero": "101"}) == {"aberto": True} and abertos[0].endswith("101")
    with pytest.raises(ErroDeRota):
        api.abrir_report({"numero": "999"})


def test_motor_sem_modo_analise_nao_roda(secao, monkeypatch):
    rodou = []
    api.definir_fabrica(lambda staff: type("Velho", (), {"executar": lambda *a: rodou.append(1)})())
    with pytest.raises(ErroDeRota):
        api.analisar({"data": "04/12/2026"})
    assert rodou == []


def test_o_analisado_pode_ser_respondido_no_app_pela_ficha_lida(secao, monkeypatch):
    from app_unico.secoes.caso_aberto import api as casos
    from app_unico.secoes.report_vivo import api as vivo
    mundo, _ = secao
    monkeypatch.setitem(casos._fontes, "itens", lambda: [])
    mundo.numeros = ["101"]
    mundo.status = {"101": "valido"}
    _analisar()
    motor = api._estado["job"]._motor
    ficha = {"jogadores": [{"id": "777", "nick": "Falso"}], "perfil_reportante": "888", "report_id_pagina": "101"}
    motor.fichas = {"101": ficha}
    caso = api.estado({})["cards"][0]["caso"]
    assert vivo.achar(caso)["registro"] == {"jogadores": [{"id": "777", "nick": "Falso"}], "reportante": "888"}
    for ruim in ({**ficha, "report_id_pagina": "999"}, {**ficha, "report_id_pagina": ""}, {**ficha, "jogadores": []}, {**ficha, "jogadores": [{"id": "x"}]}):
        motor.fichas = {"101": ruim}
        assert "caso" not in api.estado({})["cards"][0]
        with pytest.raises(ErroDeRota):
            vivo.achar(caso)


def test_com_acao_real_em_execucao_o_analisar_nao_comeca(secao, monkeypatch):
    from app_unico import acoes_fluxo
    monkeypatch.setattr(acoes_fluxo, "em_execucao", lambda: True)
    with pytest.raises(ErroDeRota) as e:
        api.analisar({"data": "04/12/2026"})
    assert e.value.codigo == "ja_rodando" and api._estado["job"] is None


def test_detalhe_e_abrir_no_site_para_salvo_e_para_o_analisado(secao, monkeypatch):
    from app_unico.secoes.toxicidade_dia import api as dia
    abertos = []
    monkeypatch.setitem(api._estado, "abrir_url", lambda url: abertos.append(url) or True)
    monkeypatch.setitem(dia._fontes, "itens", lambda: [{"id": "555", "links": ["https://exemplo.test/p"], "registro": None}])
    assert dia.detalhe({"numero": "555"}) == {"numero": "555", "provas": "https://exemplo.test/p", "porque": ""}
    assert api.abrir_report({"numero": "555"}) == {"aberto": True} and abertos[0].endswith("/555")
    for numero in ("999", "5a", ""):
        with pytest.raises(ErroDeRota):
            api.abrir_report({"numero": numero})
        with pytest.raises(ErroDeRota):
            dia.detalhe({"numero": numero})


@pytest.mark.parametrize("cabecalho", ["ANALISANDO REPORT ID: 188001", "ANALISANDO REPORT ID 188001", "Analisando Report ID:\n188001"])
def test_o_cabecalho_do_site_com_dois_pontos_e_lido(cabecalho):
    from modulos.toxi import analise_report
    assert analise_report.extrair_dados_report(cabecalho)["report_id_pagina"] == "188001"


def test_analisar_nao_alcanca_nenhuma_gravacao(secao, monkeypatch):
    """Qualquer caminho que grave (site, registro, histórico, arquivo, equipe) derruba o teste se for chamado."""
    from modulos.toxi import reports_equipe
    from modulos.toxi.bot import actions, arquivo_reports, storage
    mundo, gravou = secao
    chamadas = []

    def proibido(nome):
        return lambda *a, **k: chamadas.append(nome)

    for alvo, nome in ((actions, "marcar_como_invalido"), (storage, "registrar"), (arquivo_reports, "salvar"),
                       (reports_equipe, "avisar"), (RegistroAcoes, "reservar")):
        monkeypatch.setattr(alvo, nome, proibido(nome))
    mundo.numeros = ["104", "103", "102", "101"]
    mundo.status = {"101": "revisao", "102": "valido", "103": "falha"}      # o 104 é inválido: na limpeza, gravaria
    r = _analisar()
    assert r["estado"] == "terminou" and [c["grupo"] for c in r["cards"]].count("invalido") == 1
    assert chamadas == [] and mundo.cliques == [] and gravou == []


@pytest.mark.parametrize("resposta,grupo", [("VALIDO_POR_TOXICIDADE", "revisao"), ("INVALIDO_SMURF_HACK", "invalido")])
def test_ia_lenta_nao_segura_a_leitura_e_o_card_se_atualiza(secao, monkeypatch, resposta, grupo):
    import threading
    import time
    from modulos.toxi import bot
    scraper = bot.scraper
    mundo, _ = secao
    solta, pedidas = threading.Event(), []

    def ia(descricao):
        pedidas.append(1)
        assert solta.wait(5)
        return {"decisao": resposta, "motivo": "x"}

    monkeypatch.setattr(scraper, "consultar_ia_report", ia, raising=False)
    monkeypatch.setattr(scraper, "PADRAO_SILENCIOSO", __import__("re").compile("hack"))
    monkeypatch.setattr(scraper, "classificar_silencioso", lambda *a: "Smurf", raising=False)
    monkeypatch.setattr(scraper, "texto_corpo", lambda d: "hack")
    monkeypatch.setattr(scraper, "ler_report_atual", lambda d, report_id=None: {"texto_provas": "", "resumo_desc": "", "descricao_completa": "hack"})
    mundo.numeros = ["101", "102"]
    api.analisar({"data": "04/12/2026"})
    limite = time.time() + 5
    while time.time() < limite and len(api.estado({})["cards"]) < 2:
        time.sleep(0.02)
    r = api.estado({})
    # os dois já apareceram com a IA presa, e nenhum aparece como decidido antes de ela responder
    assert [c["grupo"] for c in r["cards"]] == ["revisao", "revisao"] and "IA ainda" in r["cards"][0]["motivo"]
    assert r["estado"] == "rodando"
    solta.set()
    api._estado["job"]._thread.join(10)
    r = api.estado({})
    assert r["estado"] == "terminou" and len(pedidas) == 2 and [c["grupo"] for c in r["cards"]] == [grupo, grupo]
    assert mundo.cliques == []
