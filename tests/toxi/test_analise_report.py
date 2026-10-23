"""Análise de report: -REP, resultado do dropdown (limitado a Cartão 3) e comentário detalhado/compacto."""
import pytest

from modulos.toxi.analise_report import (
    MODO_COMPACTO, gerar_comentario, rep_automatico, resultado_sugerido, validar_envio,
)


@pytest.mark.parametrize("nivel,rep", [(1, 15), (2, 15), (3, 30), (4, 45), (5, 45)])
def test_rep_automatico(nivel, rep):
    assert rep_automatico(nivel) == rep


@pytest.mark.parametrize("nivel", [0, 6, "x", None])
def test_rep_nivel_invalido(nivel):
    with pytest.raises(ValueError):
        rep_automatico(nivel)


@pytest.mark.parametrize("acoes,esperado", [
    ([1], "Cartão 1"), ([1, 2, "alerta"], "Cartão 2"), ([3], "Cartão 3"),
    ([4], "Cartão 3"), ([5, 1], "Cartão 3"), (["C5"], "Cartão 3"),   # acima de 3 fica em Cartão 3
    (["ban"], "Banido"), (["ban", 1], "Banido"), (["ban", 5, "alerta"], "Banido"),
    (["alerta", "nada"], "Alerta"), (["nada", "nada"], None), ([], None),
])
def test_resultado_sugerido(acoes, esperado):
    assert resultado_sugerido(acoes) == esperado


def test_ban_nao_e_c5():
    assert resultado_sugerido(["ban"]) == "Banido" and resultado_sugerido([5]) == "Cartão 3"


def test_detalhado_exemplo_do_celso():
    jog = [("34893", 1), ("398232", 5), ("340934", 1), ("9384293", 1)]
    assert gerar_comentario("Celso", jog) == "Celso - C5 no 398232, C1 no 34893, C1 340934, C1 9384293"


def test_detalhado_e_o_padrao():
    jog = [("1", 2), ("2", 1)]
    assert gerar_comentario("Celso", jog, "detalhado") == gerar_comentario("Celso", jog) == "Celso - C2 no 1, C1 no 2"


def test_compacto_exemplo_do_celso():
    jog = [("34893", 1), ("398232", 5), ("340934", 1), ("9384293", 1)]
    assert gerar_comentario("Celso", jog, MODO_COMPACTO) == "Celso - C5 no 398232, C1 em todos"


def test_compacto_restantes_diferentes_nao_usa_em_todos():
    jog = [("1", 5), ("2", 1), ("3", 1), ("4", "alerta")]
    assert gerar_comentario("Celso", jog, MODO_COMPACTO) == "Celso - C5 no 1, C1 nos 2, 3, alerta no 4"


def test_compacto_todos_iguais_e_jogador_unico():
    assert gerar_comentario("Celso", [("1", 1), ("2", 1), ("3", 1)], MODO_COMPACTO) == "Celso - C1 no 1, C1 em todos"
    assert gerar_comentario("Celso", [("7", 2)], MODO_COMPACTO) == "Celso - C2 no 7"


def test_ban_alerta_e_nada():
    assert gerar_comentario("Celso", [("348932", "nada"), ("24893", "ban")]) == "Celso - Ban no 24893, nada no 348932"
    assert gerar_comentario("Celso", [("235312", "alerta"), ("24467", 1)]) == "Celso - C1 no 24467, alerta no 235312"


def test_ordem_maior_punicao_primeiro():
    jog = [("1", "nada"), ("2", "alerta"), ("3", 2), ("4", "ban"), ("5", 4)]
    assert gerar_comentario("Celso", jog) == "Celso - Ban no 4, C4 no 5, C2 no 3, alerta no 2, nada no 1"


def test_comentario_exige_nome_id_e_jogador():
    with pytest.raises(ValueError):
        gerar_comentario("  ", [("1", 1)])
    with pytest.raises(ValueError):
        gerar_comentario("Celso", [])
    with pytest.raises(ValueError):
        gerar_comentario("Celso", [("", 1)])
    with pytest.raises(ValueError):
        gerar_comentario("Celso", [("1", 9)])
    with pytest.raises(ValueError):
        gerar_comentario("Celso", [("1", 1)], "outro")


def test_validar_envio():
    jog = [("1", 1)]
    assert validar_envio("Celso", "Celso - C1 no 1", "99", jog) == []
    assert validar_envio("", "Celso - C1 no 1", "99", jog) == ["Nome do admin é obrigatório"]
    assert validar_envio("Celso", "", "99", jog) == ["Comentário é obrigatório"]
    assert validar_envio("Celso", "C1 no 1", "99", jog) == ["O comentário deve começar com o nome do admin"]
    assert validar_envio("Celso", "Celso - x", "", jog) == ["ID do report é obrigatório"]
    assert "Informe ao menos um jogador" in validar_envio("Celso", "Celso - x", "9", [])
    assert "ID de jogador obrigatório" in validar_envio("Celso", "Celso - x", "9", [(" ", 1)])


PAGINA = """ANALISANDO REPORT ID 185589
Email do Reportante
fulano@email.com
Perfil do Reportante: 1412514
Modo de Jogo
LOBBY
Tipo de Report
ANTIJOGO
Link da Partida 28066362
Provas
gamersclub.com.br/highlight/54289559
Descrição do Report
ele ficou
xingando todo mundo
Jogadores reportados
Jogador: 24467 - nickA
Jogador: 235312 - nickB
Jogador: 24467 - nickA
Resultado da analise
Salvar
"""


def test_extrair_dados_report_real():
    from modulos.toxi.analise_report import extrair_dados_report
    d = extrair_dados_report(PAGINA)
    assert d["email_reportante"] == "fulano@email.com"
    assert (d["perfil_reportante"], d["id_partida"]) == ("1412514", "28066362")
    assert (d["modo_jogo"], d["tipo_report"]) == ("LOBBY", "ANTIJOGO")
    assert d["provas"] == "gamersclub.com.br/highlight/54289559"
    assert d["descricao"] == "ele ficou\nxingando todo mundo"
    assert d["jogadores"] == [{"id": "24467", "nick": "nickA"}, {"id": "235312", "nick": "nickB"}]


def test_extrair_dados_campos_ausentes_ficam_vazios():
    from modulos.toxi.analise_report import extrair_dados_report
    d = extrair_dados_report("Provas\nlink\nDescrição do Report\ntexto")
    assert d["provas"] == "link" and d["descricao"] == "texto"
    assert d["perfil_reportante"] == d["id_partida"] == d["tipo_report"] == "" and d["jogadores"] == []
    assert extrair_dados_report(None)["jogadores"] == []


def test_montar_observacao():
    from modulos.toxi.analise_report import montar_observacao
    assert montar_observacao("p1", "ele  xingou\ntodos", ["1412514"]) == "p1 - ele xingou todos 1412514"
    assert montar_observacao("p1", "x", "9", "outra", "p2") == "p2 - x 9"
    assert montar_observacao("p1", "x", ["9", "8"], "ambas", "p2") == "p1 p2 - x 9 8"
    with pytest.raises(ValueError):
        montar_observacao("p1", "x", "9", "outra", "")
    with pytest.raises(ValueError):
        montar_observacao("p1", "x", "9", "zzz")


def test_texto_aviso_dia_nao_inventa_autor():
    from modulos.toxi.analise_report import texto_aviso_dia
    assert texto_aviso_dia(("Celso", "02/10/2026 10:30"), "01/10/2026") == "Dia 01/10/2026 já foi limpo por Celso em 02/10/2026 10:30."
    assert "autor não identificado" in texto_aviso_dia(("", "02/10/2026 10:30"), "01/10/2026")
    assert "AINDA NÃO" in texto_aviso_dia(None, "03/10/2026")


def test_extrair_links_e_url_abrivel():
    from modulos.toxi.analise_report import extrair_links, url_abrivel
    t = "gamersclub.com.br/highlight/54289559 e https://youtu.be/abc, www.x.com/a. fulano@email.com ok"
    assert extrair_links(t) == ["gamersclub.com.br/highlight/54289559", "https://youtu.be/abc", "www.x.com/a"]
    assert extrair_links("") == [] and extrair_links(None) == []
    assert extrair_links("a/b a/b") == []   # sem domínio: não é link
    assert url_abrivel("gamersclub.com.br/x") == "https://gamersclub.com.br/x"
    assert url_abrivel("http://a.com/x") == "http://a.com/x"
