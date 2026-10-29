"""Duplicado: o Histórico mostra qual é o report principal (e o principal lista os seus duplicados)."""
from modulos.toxi import reports_salvos as rs
from modulos.toxi.bot import arquivo_reports as ar
from modulos.toxi.bot.duplicados import MemoriaDuplicados, avaliar_duplicado


def _item(rid, duplicado_de="", motivo=""):
    return {"id": rid, "grupo": "duplicado" if duplicado_de else "aprovados", "resultado": "x", "motivo": "",
            "data_report": "22/10/2026", "links": [], "detalhes": True,
            "registro": {"id": rid, "duplicado_de": duplicado_de, "duplicado_motivo": motivo}}


def test_principal_e_duplicados_se_enxergam():
    itens = [_item("20"), _item("21", "20"), _item("22", "20"), _item("30")]
    assert rs.principal_de(itens[1]) == "20" and rs.principal_de(itens[0]) == ""
    assert rs.duplicados_do(itens[0], itens) == ["21", "22"]
    assert rs.duplicados_do(itens[3], itens) == []


def test_detalhe_traz_o_criterio_e_a_busca_acha_pelo_principal():
    d = _item("21", "20", "Duplicado do report #20 (mesmo jogador, partida e prova)")
    assert ("Critério do duplicado", "Duplicado do report #20 (mesmo jogador, partida e prova)") in rs.campos_do_detalhe(d)
    assert "20" in rs.texto_de_busca(d).split()


def test_registro_guarda_o_criterio_so_quando_e_duplicado():
    r = ar.montar_registro("21", "Inválido - Duplicado", "Duplicado", "x", [], "22/10/2026", "Celso",
                           {"id_original": 20, "motivo_duplicado": "Duplicado do report #20 (mesmo jogador, partida e prova)"})
    assert r["duplicado_de"] == "20" and "mesmo jogador" in r["duplicado_motivo"]
    r2 = ar.montar_registro("20", "válido", "", "x", [], "22/10/2026", "Celso", {"id_original": None, "motivo_duplicado": ""})
    assert r2["duplicado_de"] == "" and r2["duplicado_motivo"] == ""


def test_motivo_diz_como_o_duplicado_foi_reconhecido():
    m = MemoriaDuplicados()
    kw = dict(id_reportado="1", id_partida="2", texto_provas="http://a.com/x", corpo_pagina="", texto_descricao="")
    assert avaliar_duplicado(m, report_id=10, **kw)[0] is False
    eh, motivo, orig = avaliar_duplicado(m, report_id=11, **kw)
    assert eh and orig == 10 and "mesmo jogador, partida e prova" in motivo
    eh, motivo, orig = avaliar_duplicado(MemoriaDuplicados(), report_id=185750, id_reportado="", id_partida="", texto_provas="",
                                         corpo_pagina="Duplicado do report #185740", texto_descricao="")
    assert eh and orig == 185740 and "citado no texto da página" in motivo


def test_dialogo_do_duplicado_e_do_principal_abrem(cfg=None):
    from tests.toxi.test_nome_obrigatorio import PaginaFalsa
    itens = [_item("20"), _item("21", "20", "Duplicado do report #20 (mesmo jogador, partida e prova)")]
    abertos = []
    t = rs.construir(PaginaFalsa(), {}, {}, abrir_report=abertos.append, carregar_dados=lambda: itens)
    t.atualizar(sem_update=True)
    assert t.abrir_detalhe(itens[1]) is not None   # duplicado: bloco do principal
    assert t.abrir_detalhe(itens[0]) is not None   # principal: lista os duplicados
