"""Leitor da página do membro: nick, punições (com punição ativa) e observações/alertas.

Fixtures sintéticas (IDs/nicks inventados) com a MESMA estrutura das páginas reais salvas pelo Celso: tabela
footable com linha de detalhe aninhada, aba Observações com data ISO, modelos mustache dentro de <script>,
cabeçalho com <h2> em div.page-heading. Quando as amostras reais existem na pasta docs/amostras (fora do git),
os mesmos fatos são conferidos nelas também. Página falsa: sem navegador, sem sessão, sem rede.
"""
import os
from datetime import date

import pytest

from modulos.toxi import antecedentes as ant
from modulos.toxi import leitor_membro as lm

HOJE = date(2026, 10, 17)

CABECALHO = """<div class="row wrapper border-bottom white-bg page-heading"><div class="col-lg-12">
<h2>NickDeTeste</h2><ol class="breadcrumb"><li><a>Membros</a></li></ol></div></div>"""

# modelo mustache de verdade fica em <script>: nunca pode virar linha de tabela
MODELOS = """<script id="punishmentsView" type="text/x-mustache"><table class="footable"><thead><tr><th>ID</th>
<th>PUNIDO ATÉ</th><th>VISÍVEL ATÉ</th></tr></thead><tbody>{{# punishment }}<tr><td>{{ id }}</td></tr>{{/ punishment }}
</tbody></table></script>"""

PUNICOES = """<div id="listaHistoricoPunicoes"><table class="footable table toggle-arrow-tiny no-paging footable-loaded">
<thead><tr><th class="footable-sortable">ID<span></span></th><th>POR<span></span></th><th>MOTIVO</th><th>PARTIDA</th>
<th>-REP(%)</th><th>NIVEL DA PUNIÇÃO</th><th>PUNIDO ATÉ</th><th>VISÍVEL ATÉ</th><th>APLICADO EM</th><th></th></tr></thead>
<tbody>
<tr class="success"><td><span class="footable-toggle"></span>49040</td><td><a href="/player/111">111</a></td><td>Antijogo</td>
<td><a href="/lobby/match/28059495">28059495</a></td><td>15</td><td>1</td><td> 19/10/2026 </td><td> 26/10/2026 </td>
<td> 16/10/2026, 15:41:41 </td><td><button>Adicionar reporters</button><button>Detalhes</button></td></tr>
<tr id="punishment_detail_49040"><td colspan="10"><table class="table no-margins"><thead><tr><th>OBSERVAÇÃO INTERNA</th>
<th>USUÁRIOS QUE REPORTARAM</th><th>FUNCIONALIDADES</th></tr></thead><tbody><tr><td>link - fala</td><td>222</td><td>- Lobbies</td></tr>
</tbody></table></td></tr>
<tr><td colspan="10">«‹1›»</td></tr>
</tbody></table></div>"""

PUNICOES_VAZIAS = PUNICOES.split("<tbody>")[0] + "<tbody><tr><td colspan=\"10\">Nenhum registro.</td></tr></tbody></table></div>"

OBS_ALERTA = """<div id="listaHistoricoOBS"><table class="footable table"><thead><tr><th>Data</th><th>Por</th><th>OBS</th><th></th></tr></thead>
<tbody><tr><td>2026-10-15 23:35:51</td><td><a href="/player/9">StaffTeste</a></td><td>https://i.imgur.com/x.png - Alerta Toxi</td>
<td><button class="btn btn-xs btn-danger disableOBS">Remover</button></td></tr>
<tr><td colspan="6">«‹1›»</td></tr></tbody></table></div>"""

OBS_VAZIA = """<div id="listaHistoricoOBS"><table class="footable table"><thead><tr><th>Data</th><th>Por</th><th>OBS</th><th></th></tr></thead>
<tbody><tr><td colspan="6">Nenhum registro.</td></tr></tbody></table></div>"""


def _pagina_html(punicoes=PUNICOES, obs=OBS_ALERTA):
    return CABECALHO + MODELOS + punicoes + obs


def test_nick_vem_do_cabecalho_da_pagina_do_membro():
    assert ant.parse_nick(_pagina_html()) == "NickDeTeste"
    assert ant.parse_nick("<html><h2>Perfil</h2></html>") is None   # h2 fora do cabeçalho não é nick
    assert ant.parse_nick("") is None and ant.parse_nick(None) is None


def test_ler_membro_punicao_com_detalhe_aninhado_e_modelo_mustache_ignorado():
    r = ant.ler_membro(_pagina_html())
    assert r["nick"] == "NickDeTeste"
    assert len(r["punicoes"]) == 1                           # o modelo do <script> e a linha de paginação não entram
    p = r["punicoes"][0]
    assert (p["id"], p["por"], p["motivo"], p["partida"], p["rep"], p["nivel"]) == ("49040", "111", "Antijogo", "28059495", "15", 1)
    assert p["punido_ate"] == date(2026, 10, 19) and p["visivel_ate"] == date(2026, 10, 26)
    assert p["aplicado_em_data"] == date(2026, 10, 16)
    a = ant.punicoes_ativas(r["punicoes"], HOJE)
    assert len(a) == 1 and a[0]["faltam"] == 9
    assert ant.texto_ativa(a[0]) == "Punição ativa: C1 · punido até 19/10/2026 · visível até 26/10/2026 · faltam 9 dias"


def test_observacao_com_data_iso_vira_alerta_e_guarda_o_texto_original():
    o = ant.ler_membro(_pagina_html())["observacoes"]
    assert len(o) == 1 and o[0]["tipo"] == "alerta" and o[0]["por"] == "StaffTeste"
    assert o[0]["data_dt"] == date(2026, 10, 15) and o[0]["obs"].endswith("Alerta Toxi")
    r = ant.resumo(ant.ler_membro(_pagina_html())["punicoes"], o, HOJE)
    assert ant.texto_selo(r) == "1 punição(ões) · 1 alerta(s) · última em 16/10/2026"


def test_nenhum_registro_nao_vira_linha_e_tabela_vazia_conta_como_carregada():
    r = ant.ler_membro(_pagina_html(PUNICOES_VAZIAS, OBS_VAZIA))
    assert r["punicoes"] == [] and r["observacoes"] == []
    assert ant.tabela_carregada(_pagina_html(PUNICOES_VAZIAS, OBS_VAZIA), ant.COLUNAS_PUNICOES)


def test_so_o_modelo_mustache_nao_conta_como_tabela_carregada():
    so_modelo = CABECALHO + MODELOS
    assert not ant.tabela_carregada(so_modelo, ant.COLUNAS_PUNICOES) and ant.parse_punicoes(so_modelo) == []


# ---- leitura com página falsa (nunca "sem antecedentes" por falha de leitura) ----
class PaginaFalsa:
    def __init__(self, url="https://gamersclub.com.br/admins/membros/view/555", html_final=None, abas=("a", "b")):
        self.url = url
        self.html_final = html_final if html_final is not None else _pagina_html()
        self.cliques = []
        self.visitadas = []
        self._abertas = set()

    def goto(self, url, **kw):
        self.visitadas.append(url)

    def wait_for_timeout(self, ms):
        pass

    def evaluate(self, js, arg=None):
        self.cliques.append(arg)
        self._abertas.add(arg)

    def content(self):
        # antes de abrir a aba Punições só há cabeçalho e modelos; cada aba aberta revela a sua tabela
        html = CABECALHO + MODELOS
        if lm.ABA_PUNICOES in self._abertas:
            html += self.html_final.split('<div id="listaHistoricoOBS">')[0].replace(CABECALHO + MODELOS, "")
        if lm.ABA_OBSERVACOES in self._abertas:
            html += '<div id="listaHistoricoOBS">' + self.html_final.split('<div id="listaHistoricoOBS">')[1]
        return html


def test_ler_pagina_membro_abre_so_as_duas_abas_de_leitura():
    pg = PaginaFalsa()
    r = lm.ler_pagina_membro(pg, "555", espera=1)
    assert pg.visitadas == ["https://gamersclub.com.br/admins/membros/view/555"]
    assert pg.cliques == [lm.ABA_PUNICOES, lm.ABA_OBSERVACOES]      # nenhum outro clique (nada que escreva)
    assert r["nick"] == "NickDeTeste" and len(r["punicoes"]) == 1 and r["observacoes"][0]["tipo"] == "alerta"


@pytest.mark.parametrize("url", ["https://gamersclub.com.br/login", "https://gamersclub.com.br/auth/steam",
                                 "https://gamersclub.com.br/admins/membros/view/999"])
def test_sessao_expirada_ou_pagina_inesperada_levanta_erro(url):
    with pytest.raises(lm.LeituraIndisponivel):
        lm.ler_pagina_membro(PaginaFalsa(url=url), "555", espera=0.1)


def test_tabela_que_nao_carrega_levanta_erro_em_vez_de_dizer_sem_antecedentes():
    class NuncaCarrega(PaginaFalsa):
        def content(self):
            return CABECALHO + MODELOS

    with pytest.raises(lm.LeituraIndisponivel):
        lm.ler_pagina_membro(NuncaCarrega(), "555", espera=0.2)


def test_navegador_do_garga_ocupado_nao_le(monkeypatch):
    import threading
    from modulos.garga import core
    lock = threading.Lock()
    lock.acquire()
    monkeypatch.setattr(core, "_lock_navegador", lock)
    with pytest.raises(lm.LeituraIndisponivel, match="em uso"):
        lm.buscar_real("555")   # o `buscar` verdadeiro (o conftest desliga o `buscar` nos demais testes)


# ---- amostras reais (fora do git): confere os mesmos fatos, sem copiar dado pessoal para o repositório ----
AMOSTRAS = os.path.join(os.path.dirname(__file__), "..", "..", "..", "docs", "amostras")


def _amostra(nome):
    caminho = os.path.join(AMOSTRAS, nome)
    if not os.path.exists(caminho):
        pytest.skip("amostra real não está nesta máquina")
    return open(caminho, encoding="utf-8", errors="replace").read()


def test_amostra_real_com_punicao_ativa():
    r = ant.ler_membro(_amostra("Gamers Club - Dashboard.html"))
    assert r["nick"] and len(r["punicoes"]) == 1 and r["observacoes"] == []
    p = r["punicoes"][0]
    assert p["nivel"] == 1 and p["punido_ate"] == date(2026, 10, 19) and p["visivel_ate"] == date(2026, 10, 26)
    assert ant.punicoes_ativas(r["punicoes"], HOJE)[0]["faltam"] == 9


def test_amostra_real_com_alerta_nas_observacoes():
    html = _amostra("Gamers Club2 - Dashboard.html")
    r = ant.ler_membro(html)
    assert r["nick"] and [o["tipo"] for o in r["observacoes"]] == ["alerta"] and r["observacoes"][0]["data_dt"] == date(2026, 10, 17)
    assert not ant.tabela_carregada(html, ant.COLUNAS_PUNICOES)    # nessa amostra a aba Punições não estava renderizada
    assert ant.parse_nick(_amostra("AbaNick - Dashboard.html"))
