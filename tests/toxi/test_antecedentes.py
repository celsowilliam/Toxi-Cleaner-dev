"""Antecedentes e punição ATIVA: parser pelas colunas da tabela real (print do membro 2538939), sem rede."""
from datetime import date

from modulos.toxi import antecedentes as ant

# Estrutura montada a partir do print: colunas, linha principal e linha expansível de detalhe (outra largura).
HTML_PUNICOES = """
<form><table><tr><th>MOTIVO</th><th>NÍVEL</th></tr></table></form>
<table class="footable">
 <thead><tr><th>ID</th><th>POR</th><th>MOTIVO</th><th>PARTIDA</th><th>-REP(%)</th><th>NIVEL DA PUNIÇÃO</th>
  <th>PUNIDO ATÉ</th><th>VISÍVEL ATÉ</th><th>APLICADO EM</th><th></th></tr></thead>
 <tbody>
  <tr class="success"><td>901</td><td>Celso</td><td>Mau uso do chat</td><td>28066362</td><td>15</td><td>1 (3 dias)</td>
   <td>19/10/2026</td><td>26/10/2026</td><td>16/10/2026 10:00</td><td><button>Adicionar reporters</button><button>Detalhes</button></td></tr>
  <tr class="footable-detail-row"><td colspan="10">OBSERVAÇÃO INTERNA: link - fala</td></tr>
  <tr><td>800</td><td>Ana</td><td>Antijogo</td><td></td><td>30</td><td>3 (30 dias)</td>
   <td>01/09/2026</td><td>10/09/2026</td><td>02/08/2026</td><td></td></tr>
  <tr><td>850</td><td>Ana</td><td>Antijogo</td><td></td><td>45</td><td>2 (10 dias)</td>
   <td>20/10/2026</td><td>30/10/2026</td><td>10/10/2026</td><td></td></tr>
 </tbody>
</table>
"""

HTML_OBS = """
<div id="listaHistoricoOBS"><table><thead><tr><th>Data</th><th>Por</th><th>OBS</th></tr></thead>
<tbody>
 <tr><td>05/09/2026</td><td>Ana</td><td>Alerta padrão - https://youtu.be/x</td></tr>
 <tr><td>01/08/2026</td><td>Celso</td><td>Conta verificada pelo suporte</td></tr>
</tbody></table></div>
"""
HOJE = date(2026, 10, 17)


def test_parse_punicoes_pelas_colunas_ignorando_tabelas_e_linhas_de_detalhe():
    ps = ant.parse_punicoes(HTML_PUNICOES)
    assert [p["id"] for p in ps] == ["901", "800", "850"]
    p = ps[0]
    assert (p["por"], p["motivo"], p["partida"], p["rep"], p["nivel"]) == ("Celso", "Mau uso do chat", "28066362", "15", 1)
    assert p["punido_ate"] == date(2026, 10, 19) and p["visivel_ate"] == date(2026, 10, 26)
    assert p["aplicado_em_data"] == date(2026, 10, 16)


def test_pagina_sem_a_tabela_ou_vazia_nao_quebra():
    assert ant.parse_punicoes("") == [] and ant.parse_punicoes(None) == []
    assert ant.parse_punicoes("<table><tr><th>X</th></tr></table>") == []
    assert ant.parse_observacoes("<p>nada</p>") == []


def test_data_fora_do_formato_nao_e_presumida():
    assert ant.parse_data("19-10-2026") is None and ant.parse_data("31/02/2026") is None and ant.parse_data("") is None
    assert ant.parse_data("2026-13-40") is None and ant.parse_data("ontem") is None
    assert ant.parse_data("2026-10-17 23:35:51") == date(2026, 10, 17)   # a aba Observações usa aaaa-mm-dd
    assert ant.parse_data("19/10/2026 14:30") == date(2026, 10, 19)


def test_ativa_e_visivel_ate_no_futuro_maior_nivel_primeiro_com_dias_que_faltam():
    ativas = ant.punicoes_ativas(ant.parse_punicoes(HTML_PUNICOES), HOJE)
    assert [a["id"] for a in ativas] == ["850", "901"]          # C2 antes de C1; a de setembro já expirou
    assert [a["faltam"] for a in ativas] == [13, 9]
    assert ant.texto_ativa(ativas[1]) == "Punição ativa: C1 · punido até 19/10/2026 · visível até 26/10/2026 · faltam 9 dias"


def test_visivel_ate_hoje_ainda_e_ativa_e_ontem_nao():
    base = {"nivel": 3, "punido_ate": None}
    assert ant.punicoes_ativas([dict(base, visivel_ate=HOJE)], HOJE)[0]["faltam"] == 0
    assert "termina hoje" in ant.texto_ativa(ant.punicoes_ativas([dict(base, visivel_ate=HOJE)], HOJE)[0])
    assert ant.punicoes_ativas([dict(base, visivel_ate=date(2026, 10, 16))], HOJE) == []
    assert ant.punicoes_ativas([dict(base, visivel_ate=None)], HOJE) == []     # data ilegível: não afirma que é ativa
    um = ant.punicoes_ativas([dict(base, visivel_ate=date(2026, 10, 18))], HOJE)[0]
    assert "falta 1 dia" in ant.texto_ativa(um)


def test_divergencia_entre_punido_ate_e_visivel_ate_e_explicada():
    a = ant.punicoes_ativas(ant.parse_punicoes(HTML_PUNICOES), HOJE)
    assert all(x["diverge"] for x in a) and "visível até" in ant.explicacao_divergencia(a[0])
    igual = ant.punicoes_ativas([{"nivel": 1, "punido_ate": HOJE, "visivel_ate": HOJE}], HOJE)[0]
    assert not igual["diverge"] and ant.explicacao_divergencia(igual) == ""


def test_alerta_so_quando_o_texto_diz_alerta_senao_observacao():
    obs = ant.parse_observacoes(HTML_OBS)
    assert [o["tipo"] for o in obs] == ["alerta", "observacao"]
    assert obs[0]["obs"] == "Alerta padrão - https://youtu.be/x"           # texto original preservado
    assert ant.classificar_obs("ALERTA enviado") == "alerta" and ant.classificar_obs("alertaram o suporte") == "alerta"
    assert ant.classificar_obs("Prova: https://youtu.be/x") == "observacao"   # na dúvida, observação


def test_resumo_selo_e_reincidente():
    r = ant.resumo(ant.parse_punicoes(HTML_PUNICOES), ant.parse_observacoes(HTML_OBS), HOJE)
    assert (r["n_punicoes"], r["n_alertas"], r["n_obs"], r["reincidente"]) == (3, 1, 1, True)
    assert r["ultima"] == date(2026, 10, 16)
    assert ant.texto_selo(r) == "3 punição(ões) · 1 alerta(s) · última em 16/10/2026"
    vazio = ant.resumo([], [], HOJE)
    assert ant.texto_selo(vazio) == "Sem antecedentes" and not vazio["reincidente"] and vazio["ativas"] == []


def test_linhas_do_historico_trazem_quem_nivel_e_trecho():
    linhas = ant.linhas_historico(ant.parse_punicoes(HTML_PUNICOES)[:1], ant.parse_observacoes(HTML_OBS)[:1])
    assert linhas[0] == "16/10/2026 10:00 · por Celso · punição C1 · Mau uso do chat"
    assert linhas[1].startswith("05/09/2026 · por Ana · alerta · Alerta padrão")
