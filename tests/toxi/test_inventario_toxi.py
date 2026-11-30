"""Testes do INVENTARIO_ANTES_DE_COMECAR.md que faltavam na área da Toxi (modulos/toxi). Sem rede, sem navegador."""
import pytest
from types import SimpleNamespace

from modulos.toxi.analise_painel import papel_no_devolver
from modulos.toxi.bot import rp
from tests.toxi.test_rp_ui import ler, textos, ui  # noqa: F401  (fixture)


@pytest.mark.parametrize("acao, papel", [
    (None, "Sem decisão"),      # ainda não decidido: pode virar punido, não recebe devolução preenchida
    ("nada", "Reportado"),      # decidido sem punição: recebe a devolução
    ("alerta", "Punido"),
    ("1", "Punido"),            # cartão C1 (a ação é guardada como texto)
    ("ban", "Punido"),
])
def test_inventario_item_22_mapa_decisao_para_papel_no_devolver_rp(acao, papel):
    """Inventário item 22 - 'Nunca devolver ao punido' (origem: auditoria do Atlas; caso Garga: jogador sem decisão
    virava Reportado e recebia a devolução preenchida, e depois o ponto ia para o punido).
    Sem a correção, 'Sem decisão' não existia e quem ainda não tinha decisão saía como Reportado.
    """
    assert papel_no_devolver(acao) == papel


def test_inventario_item_22_sem_decisao_nao_recebe_devolucao_preenchida(ui):  # noqa: F811
    """Inventário item 22 - quem está 'Sem decisão' na Análise não é preenchido automaticamente (origem: caso Garga).
    Sem a correção, o campo saía com a sugestão e o ponto podia ir para quem depois fosse punido."""
    ui.abrir_partida(9100001, conhecidos={"9000001": {"nick": "A", "papel": "Sem decisão"}})
    ui.tratar(("rp_partida", rp.parse_partida(ler("partida.html"))))
    dados = ui._internos.campos_p[9000001]
    assert dados.get("sem_sugestao")
    assert rp.devolucao_sugerida(dados["pontos"]) is not None, "sem sugestão possível o teste não prova nada"
    assert (dados["campo"].value or "").strip() == ""
    assert dados["campo"].disabled is not True        # o campo não é bloqueado: a pessoa pode digitar à mão


def test_inventario_item_22_resumo_conta_quem_esta_sem_decisao(ui):  # noqa: F811
    """Inventário item 22 (ajuste do Cyber): o resumo automático tem que dizer quantos estão 'Sem decisão',
    não só os punidos. Sem a correção, a frase não aparecia e a pessoa não via quem ficou sem devolução sugerida."""
    ui.abrir_partida(9100001, conhecidos={"9000001": {"nick": "A", "papel": "Sem decisão"},
                                          "9000005": {"nick": "B", "papel": "Punido"}})
    ui.tratar(("rp_partida", rp.parse_partida(ler("partida.html"))))
    texto = " ".join(textos(ui.pagina_partida))
    assert "Sem decisão (sem devolução sugerida): 1" in texto
    assert "sem devolução para 1 punido(s)" in texto


def test_inventario_item_22_devolver_rp_nunca_sugere_devolucao_ao_punido(ui):  # noqa: F811
    """Inventário item 22 - 'Nunca devolver ao punido' (origem: auditoria do Atlas e devolução em dobro).

    Um jogador que a Análise marcou como Punido tem pontos negativos na partida, então a sugestão automática
    preencheria a devolução para ele. Sem a proteção, a tela já sairia com o campo preenchido e pronto para
    enviar, e o punido receberia pontos de volta. Aqui a partida tem um punido com sugestão possível.
    """
    ui.abrir_partida(9100001, conhecidos={"9000001": {"nick": "A", "papel": "Punido"},
                                          "9000005": {"nick": "B", "papel": "Reportado"}})
    ui.tratar(("rp_partida", rp.parse_partida(ler("partida.html"))))
    dados = ui._internos.campos_p[9000001]
    assert dados.get("punido")
    assert rp.devolucao_sugerida(dados["pontos"]) is not None, "sem sugestão possível o teste não prova nada"
    assert (dados["campo"].value or "").strip() == ""


def _fixture(nome):
    import os
    with open(os.path.join(os.path.dirname(__file__), "fixtures_rp", nome), encoding="utf-8") as f:
        return f.read()


def test_html_real_partida_tem_os_campos_que_o_robo_usa():
    """Fixture anonimizada (IDs trocados) da página real de partida: o robô acha o formulário, os 10 jogadores
    com pontos, e o select de motivo com os mesmos valores que MOTIVOS_PARTIDA. Sem rede, sem navegador."""
    p = rp.parse_partida(_fixture("partida_anon_rp.html"))
    assert p.tem_formulario
    assert [j.id for j in p.jogadores] == list(range(9000001, 9000011))
    assert [j.pontos for j in p.jogadores][:2] == [18, 5]
    assert {v for v, _ in rp.MOTIVOS_PARTIDA} <= {v for v, *_ in p.motivos} | {""}


def test_html_real_jogador_tem_motivo_torneio_e_partida_do_cheater():
    """Fixture anonimizada da página real de jogador: rating_points, select com 'tournament' e 'cheater' e os
    campos tournament_id/match_id existem na página, como o robô espera (MOTIVOS_JOGADOR)."""
    j = rp.parse_jogador(_fixture("jogador_anon_rp.html"))
    valores = {v for v, *_ in j.motivos}
    assert {"tournament", "cheater"} <= valores
    assert {v for v, _ in rp.MOTIVOS_JOGADOR} <= valores | {""}
    assert "tournament_id" in _fixture("jogador_anon_rp.html") and "match_id" in _fixture("jogador_anon_rp.html")


class _CorpoSemClique:
    """Navegador falso: a página mostra o texto `corpo`; guarda todo script executado (um clique seria registrado)."""

    def __init__(self, corpo):
        self.corpo = corpo
        self.scripts = []

    def get(self, url):
        pass

    def find_element(self, by, valor):
        return SimpleNamespace(text=self.corpo)

    def execute_script(self, script, *args):
        self.scripts.append(script)
        return None


@pytest.mark.parametrize("corpo", ["Resultado do report sem cabeçalho", "ANALISANDO REPORT ID 186184\nOutro texto"])
def test_inventario_item_7_marcar_nao_grava_se_a_pagina_nao_prova_o_report(corpo):
    """Inventário item 7 - 186184 (origem: GC volta ao histórico depois de Salvar). Com o número do report pedido,
    `marcar_como_invalido` confere o cabeçalho ANTES de qualquer clique: sem cabeçalho ou com outro número, levanta
    ReportTrocado e não clica em nada. Sem a proteção, o robô preencheria e salvaria no report da página aberta."""
    from modulos.toxi.bot import actions, scraper
    d = _CorpoSemClique(corpo)
    config = {"url_analisar_template": "https://gc/analisar/{id}", "resultado_invalido_texto_opcao": "Inválido",
              "comentario_staff_template": "Staff {inicial}"}
    with pytest.raises(scraper.ReportTrocado):
        actions.marcar_como_invalido(d, config, "C", True, eh_hack=True, motivo="Link inválido", report_id="186196")
    assert d.scripts == []
