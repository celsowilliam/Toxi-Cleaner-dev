"""Auditoria: ação que grava ou pune sem provar que a página é o alvo certo.

- A Análise só usa os dados de um report se a página lida for mesmo o report pedido (ANALISANDO REPORT ID).
- O Devolver RP só confirma o envio se a página recarregada for o mesmo jogador (e não só o mesmo rating).
Sem rede: driver falso (test_rp_robo) e página falsa (test_analisar_ui).
"""
import flet as ft

from modulos.toxi import analise_report
from modulos.toxi.bot import rp
from tests.toxi.test_analisar_ui import DADOS, _esperar, toxi  # noqa: F401  (fixture)
from tests.toxi.test_rp_robo import JOGADOR, URL_J, driver_padrao, sessao


PAGINA_186184 = """ANALISANDO REPORT ID 186184
Email do Reportante: a@b.c
Perfil do Reportante: 1412514
Modo de Jogo: LOBBY
Tipo de Report: ANTIJOGO
Link da Partida 28066362
Provas: gamersclub.com.br/highlight/1
Descrição do Report: xingou
Jogadores reportados
Jogador: 24467 - A
Resultado da analise
"""


def test_extrator_le_o_numero_do_report_mostrado_na_pagina():
    dados = analise_report.extrair_dados_report(PAGINA_186184)
    assert dados["report_id_pagina"] == "186184"


def test_extrator_sem_o_titulo_nao_inventa_numero():
    dados = analise_report.extrair_dados_report("texto sem o cabeçalho do report")
    assert dados["report_id_pagina"] == ""


def test_analise_nao_usa_dados_de_outra_pagina(toxi):  # noqa: F811
    """Caso real: o report 186196 foi pedido, mas a página aberta mostrava o 186184. Os dados do 186184 não entram
    na Análise do 186196 (os jogadores e a partida seriam de outro report: punição no alvo errado)."""
    toxi.iniciar_triagem(None)
    de_outro = dict(DADOS, report_id_pagina="186184")
    do_proprio = dict(DADOS, report_id_pagina="186197")
    toxi.fila_eventos.put(("dados_report", 186196, de_outro))
    toxi.fila_eventos.put(("dados_report", 186197, do_proprio))
    assert _esperar(lambda: 186197 in toxi.dados_analise)
    assert 186196 not in toxi.dados_analise


def test_analise_aceita_dados_quando_a_pagina_confere(toxi):  # noqa: F811
    toxi.iniciar_triagem(None)
    toxi.fila_eventos.put(("dados_report", 186198, dict(DADOS, report_id_pagina="186198")))
    assert _esperar(lambda: 186198 in toxi.dados_analise)


def test_devolver_rp_nao_confirma_se_a_pagina_recarregada_e_outro_jogador():
    """O rating bateu, mas a página recarregada é de outro jogador: não pode sair como 'confirmado'."""
    class Trocado(type(driver_padrao())):
        def execute_script(self, js, *args):
            if js == rp.JS_ENVIAR_JOGADOR:
                self.cliques_jogador += 1
                self.page_source = JOGADOR.replace("Jogador #2512789", "Jogador #999111").replace('value="1680"', 'value="1670"')
                return True
            return super().execute_script(js, *args)

    d = Trocado({URL_J: JOGADOR, rp.URL_BASE + "/jogador/2512789": JOGADOR}, rating_depois=None)
    r = sessao(d).enviar_jogador(2512789, -10, "others", confirmado=True)
    assert r.estado == "enviado"
    assert "confira" in r.detalhe.lower()


def test_devolver_rp_confirma_o_mesmo_jogador_com_o_rating_novo():
    d = driver_padrao(rating_depois=1670)
    r = sessao(d).enviar_jogador(2512789, -10, "others", confirmado=True)
    assert r.estado == "confirmado"
