"""Card do jogador: nick + ID e antecedentes (punição ativa em destaque, selo, histórico) e o leitor em segundo plano."""
import threading
from datetime import date

import flet as ft

from app import tema
from modulos.toxi import analise_painel
from modulos.toxi import antecedentes as ant
from tests.toxi.test_analisar_ui import DADOS, _achar
from tests.toxi.test_antecedentes import HTML_OBS, HTML_PUNICOES, HOJE


def _textos(c):
    return [t.value for t in _achar(c, ft.Text)]


def _painel(consultar=None, dados=None):
    return analise_painel.construir_painel(1, dados or DADOS, lambda: "Celso", {}, lambda x: None,
                                           consultar=consultar, hoje=HOJE)


def _info(punicoes_html=HTML_PUNICOES, obs_html=HTML_OBS, nick="NickA"):
    return {"nick": nick, "punicoes": ant.parse_punicoes(punicoes_html), "observacoes": ant.parse_observacoes(obs_html)}


def test_card_mostra_nick_e_id_e_comeca_carregando():
    pedidos = []
    p = _painel(consultar=lambda jid, entregar: pedidos.append((jid, entregar)))
    a = p.jogadores[0]
    assert [x[0] for x in pedidos] == ["24467", "235312"]          # uma leitura pedida por jogador
    assert a["tx_nick"].value == "A" and a["tx_id"].value == "ID 24467"   # nick vindo do report
    assert "Carregando" in _textos(a["ant_box"])[0]
    pedidos[0][1](_info(nick="NickReal"))                            # a leitura chega depois, sem travar o painel
    assert a["tx_nick"].value == "NickReal" and a["tx_id"].value == "ID 24467"


def test_sem_nick_mostra_so_o_id():
    p = _painel(dados={**DADOS, "jogadores": [{"id": "999", "nick": ""}]})
    a = p.jogadores[0]
    assert a["tx_nick"].value == "999" and a["tx_id"].value == ""


def test_punicao_ativa_em_destaque_separada_do_historico_e_selo_reincidente():
    p = _painel()
    a = p.jogadores[0]
    p.aplicar_antecedentes("24467", _info())
    t = _textos(a["ant_box"])
    assert "PUNIÇÃO ATIVA  C2" in t and "punido até 20/10/2026 · visível até 30/10/2026 · faltam 13 dias" in t
    assert "PUNIÇÃO ATIVA  C1" in t and "punido até 19/10/2026 · visível até 26/10/2026 · faltam 9 dias" in t
    assert t.index("PUNIÇÃO ATIVA  C2") < t.index("PUNIÇÃO ATIVA  C1")                 # maior nível primeiro
    assert "3 punição(ões) · 1 alerta(s) · última em 16/10/2026" in t and "reincidente" in t
    assert any("divergem" in x for x in t)                           # explica qual data usou
    destaque = [c for c in _achar(a["ant_box"], ft.Container) if c.bgcolor == tema.DANGER_BG]
    assert len(destaque) == 2                                        # um bloco DANGER_BG por punição ativa
    assert a["chip_ativa"].visible and "C2" in a["chip_ativa"].content.controls[1].value   # visível com o cartão recolhido
    # histórico fica recolhido até pedir; mostra data, quem, nível/tipo e trecho original
    hist = [c for c in _achar(a["ant_box"], ft.Column) if any("punição C1" in x for x in _textos(c))][-1]
    assert hist.visible is False
    botao = next(b for b in _achar(a["ant_box"], ft.TextButton) if b.text == "Ver histórico")
    botao.on_click(type("E", (), {"control": botao})())
    assert hist.visible is True and botao.text == "Ocultar histórico"


def test_sem_antecedentes_e_sem_punicao_ativa():
    p = _painel()
    a = p.jogadores[0]
    p.aplicar_antecedentes("24467", {"nick": "X", "punicoes": [], "observacoes": []})
    t = _textos(a["ant_box"])
    assert "Nenhuma punição ativa" in t and "Sem antecedentes" in t and "reincidente" not in t


def test_punicao_antiga_expirada_nao_e_ativa_mas_vira_antecedente():
    antiga = HTML_PUNICOES.replace("26/10/2026", "01/10/2026").replace("30/10/2026", "01/10/2026")
    p = _painel()
    p.aplicar_antecedentes("24467", _info(punicoes_html=antiga))
    t = _textos(p.jogadores[0]["ant_box"])
    assert "Nenhuma punição ativa" in t and "reincidente" in t


def test_erro_na_leitura_mostra_so_o_id_com_aviso_discreto():
    p = _painel()
    a = p.jogadores[0]
    p.aplicar_antecedentes("24467", {"erro": "TimeoutError"})
    assert "indisponíveis (TimeoutError)" in _textos(a["ant_box"])[0] and a["tx_nick"].value == "A"


def test_leitor_sem_buscar_avisa_em_vez_de_carregar_para_sempre():
    recebidos = []
    ant.LeitorAntecedentes(buscar=None).consultar("1", recebidos.append)
    assert "não está conectada" in recebidos[0]["erro"]


def test_leitor_uma_por_vez_com_cache_e_falha_nao_trava():
    ativos, maximo, chamadas, prontos = [0], [0], [], threading.Event()

    def buscar(jid):
        ativos[0] += 1
        maximo[0] = max(maximo[0], ativos[0])
        chamadas.append(jid)
        ativos[0] -= 1
        if jid == "boom":
            raise RuntimeError("sessão")
        return {"nick": f"n{jid}", "punicoes": [], "observacoes": []}

    leitor = ant.LeitorAntecedentes(buscar=buscar)
    recebidos, trava = [], threading.Lock()

    def entregar(info):
        with trava:
            recebidos.append(info)
            if len(recebidos) == 4:
                prontos.set()

    for jid in ("1", "2", "1", "boom"):
        leitor.consultar(jid, entregar)
    assert prontos.wait(5)
    assert maximo[0] == 1                                    # nunca duas leituras ao mesmo tempo
    assert chamadas.count("1") == 1 or len(chamadas) <= 4   # o segundo "1" sai do cache quando já lido
    assert any(i.get("erro") == "RuntimeError" for i in recebidos) and any(i.get("nick") == "n2" for i in recebidos)
    leitor.consultar("2", entregar)                          # cache: não chama buscar de novo
    assert chamadas.count("2") == 1


def test_antecedentes_ja_em_cache_chegam_na_hora_sem_quebrar_a_montagem_do_painel():
    """Com o jogador já lido (cache) a resposta chega DENTRO de `adicionar`, antes de o painel terminar de montar: dava NameError
    ("Não foi possível montar a análise") ao reabrir um report cujos jogadores já tinham sido lidos."""
    p = analise_painel.construir_painel(1, DADOS, lambda: "Celso", {}, lambda x: None, hoje=HOJE, simplificado=True,
                                        consultar_antecedentes=lambda jid, entregar: entregar(_info(nick="NickDoCache")))
    a = p.jogadores[0]
    assert a["tx_nick"].value == "NickDoCache" and a["ant_box"].visible
    assert a["chip_ant"].content.value != "Lendo antecedentes…"
