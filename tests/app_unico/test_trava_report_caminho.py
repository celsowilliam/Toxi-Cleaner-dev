"""Trava "report já resolvido" no app novo, com o motor DE VERDADE, a porta e a Guarda. Página falsa; nada na GC."""
from types import SimpleNamespace

import pytest

from app_unico import caminho_novo as cn
from app_unico.contrato import ErroDeRota
from tests.app_unico.test_caminho_novo import REPORT, estado, executa, mundo  # noqa: F401  (fixture)
from tests.garga.test_trava_report import BAN, CARTAO, SALVAR, site, texto_do_report  # noqa: F401  (fixture)


@pytest.fixture
def pagina(mundo, site, monkeypatch):  # noqa: F811
    monkeypatch.setattr(cn, "_motor_cls", None)                     # o GargaEnforcer de verdade
    monkeypatch.setattr(site, "inner_text",
                        lambda *a, **k: f"ANALISANDO REPORT ID {REPORT} Resultado do Report {site.resultado} "
                                        f"{site.comentario} Resultado da análise")
    site.na_aba = lambda: texto_do_report(REPORT, site.resolve_apos is not None
                                          and len(site.gravou) >= site.resolve_apos)
    return site


def test_pendente_grava_tudo_com_conferencia_antes_de_cada_clique(pagina):
    assert executa({"A": "2", "B": "ban"})["executada"] is True
    assert pagina.trilha == [x for g in (CARTAO, BAN, SALVAR) for x in ("confere", f"grava:{g}")]
    assert estado() == "feito"


def test_resolvido_antes_do_primeiro_clique_e_nada_aplicado(pagina):
    pagina.resolve_apos = 0
    with pytest.raises(ErroDeRota) as e:
        executa({"A": "2", "B": "ban"})
    assert e.value.codigo == "nada_aplicado"                        # a porta nem foi chamada: a Guarda não marcou tocou
    assert pagina.gravou == [] and estado() == "falhou"


def test_ilegivel_antes_do_primeiro_clique_e_nada_aplicado(pagina):
    pagina.na_aba = lambda: "carregando"
    with pytest.raises(ErroDeRota) as e:
        executa("invalido")
    assert e.value.codigo == "nada_aplicado" and pagina.gravou == []


@pytest.mark.parametrize("apos", [1, 2])
def test_resolvido_depois_de_algum_clique_fica_incerto_e_nao_grava_mais(pagina, apos):
    pagina.resolve_apos = apos
    with pytest.raises(ErroDeRota) as e:
        executa({"A": "2", "B": "ban"})
    assert (e.value.status, e.value.codigo) == (502, "resultado_incerto")
    assert pagina.gravou == [CARTAO, BAN][:apos] and estado() == "incerto"


@pytest.mark.parametrize("apos", [None, 1])
def test_depois_da_porta_nao_sobra_a_pagina_do_motor_na_thread(pagina, apos):
    pagina.resolve_apos = apos
    try:
        executa({"A": "2", "B": "ban"})
    except ErroDeRota:
        pass
    assert getattr(cn._atual, "ler", None) is None


def test_porta_que_falha_dentro_da_guarda_tambem_limpa():
    class Guarda:
        dados = {}

        def gravar(self, letra, clicar, assentar):
            raise RuntimeError("recusado")

    porta = cn._Porta(Guarda(), SimpleNamespace(report=REPORT, contas={"A": "111"}))
    with pytest.raises(RuntimeError):
        porta.conta("111", lambda: "111", None, None)
    assert getattr(cn._atual, "ler", None) is None


def test_report_aprovado_resolvido_no_site_nao_grava(pagina, monkeypatch):
    from app_unico.secoes.caso_aberto import api
    itens = [{**i, "grupo": "aprovados"} for i in api._fontes["itens"]()]
    monkeypatch.setitem(api._fontes, "itens", lambda: itens)
    pagina.resolve_apos = 0
    with pytest.raises(ErroDeRota) as e:
        executa({"A": "2", "B": "ban"})
    assert e.value.codigo == "nada_aplicado" and pagina.gravou == []
