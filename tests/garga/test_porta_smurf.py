"""Porta nos modos Smurf, Inversão e Compartilhamento: nenhum clique que grava sai fora dela; as contas ligadas param
juntas; a punição manual do app não pede report. Simulador em memória: nada abre navegador nem toca a GC."""
from types import SimpleNamespace

import pytest

from modulos.garga import core
from tests.garga.test_porta_8c import GRAVAM, Loc, Porta, Site, _controles, _isolar, _motor, _rodar  # noqa: F401

PERFIL = f"{core.GC_BASE}/player/"
UNBAN, BAN, CARTAO, OBS = "#unBan", "form#formBanir button[type='submit']", "button.addPunishment", "button.addOBS"


@pytest.fixture(autouse=True)
def _desbanir_grava(monkeypatch):
    monkeypatch.setattr("tests.garga.test_porta_8c.GRAVAM", GRAVAM + ("#unBan",))


def motor(modo, porta, alvos=("222",), main="111", **k):
    return _motor(modo, porta, alvos=alvos, main_id=main, report_url="", contexto={}, **k)


def rodar(monkeypatch, modo, site=None, recusa=(), **k):
    site = site or Site()
    porta = Porta(site, recusa)
    m = motor(modo, porta, **k)
    _rodar(monkeypatch, m, site)
    return site, porta, m


@pytest.mark.parametrize("modo,cliques,contas", [
    (core.MODO_SMURF, [(BAN, "222"), (CARTAO, "111")], ["222", "111"]),
    (core.MODO_SMURF_SEM_PUNICAO, [(BAN, "222"), (OBS, "111")], ["222", "111"]),
    (core.MODO_INVERSAO, [(UNBAN, "111"), (CARTAO, "111"), (BAN, "222")], ["111", "222"]),
])
def test_cada_clique_passa_pela_porta_uma_passagem_por_conta(monkeypatch, modo, cliques, contas):
    site, porta, _ = rodar(monkeypatch, modo)
    assert porta.chamadas == contas
    assert [(c, url.rstrip("/").split("/")[-1]) for c, url, _ in site.gravou] == cliques
    assert all(dentro for _, _, dentro in site.gravou)


def test_compartilhamento_um_cartao_por_conta_pela_porta(monkeypatch):
    site, porta, _ = rodar(monkeypatch, core.MODO_COMPARTILHAMENTO, alvos=("111", "222"), main="")
    assert porta.chamadas == ["111", "222"] and _controles(site) == [CARTAO, CARTAO]
    assert all(dentro for _, _, dentro in site.gravou)


def test_sem_punir_a_principal_nao_leva_cartao_nem_ban(monkeypatch):
    site, _, _ = rodar(monkeypatch, core.MODO_SMURF_SEM_PUNICAO)
    na_principal = [c for c, url, _ in site.gravou if url.rstrip("/").endswith("111")]
    assert na_principal == [OBS]


@pytest.mark.parametrize("modo", [core.MODO_SMURF, core.MODO_SMURF_SEM_PUNICAO, core.MODO_INVERSAO,
                                  core.MODO_COMPARTILHAMENTO])
def test_porta_que_recusa_para_o_motor_sem_clicar(monkeypatch, modo):
    site = Site()
    primeira = "111" if modo in (core.MODO_INVERSAO, core.MODO_COMPARTILHAMENTO) else "222"
    alvos = ("111", "222") if modo == core.MODO_COMPARTILHAMENTO else ("222",)
    with pytest.raises(core.PortaParou):
        rodar(monkeypatch, modo, site=site, recusa=(primeira,), alvos=alvos,
              main="" if modo == core.MODO_COMPARTILHAMENTO else "111")
    assert site.gravou == []


def test_pagina_de_outra_conta_antes_do_cartao_da_inversao_nao_aplica(monkeypatch):
    site = Site()
    site.depois_de_gravar = lambda controle: None
    abrir = core.GargaEnforcer._abrir_punicoes_do_membro

    def trocada(self, pagina, alvo):
        abrir(self, pagina, alvo)
        pagina.url = f"{core.GC_BASE}/admins/membros/view/999"

    monkeypatch.setattr(core.GargaEnforcer, "_abrir_punicoes_do_membro", trocada)
    with pytest.raises(core.PortaParou):
        rodar(monkeypatch, core.MODO_INVERSAO, site=site)
    assert _controles(site) == [UNBAN]                      # desbaniu e parou: ação incerta, nada mais


def test_desbanir_fora_da_ordem_nao_clica(monkeypatch):
    site = Site()
    porta = Porta(site)
    m = motor(core.MODO_INVERSAO, porta)
    monkeypatch.setattr(m, "_pagina", lambda: site)
    with pytest.raises(core.PortaParou):
        m._executar_alvo("111", [{"tipo": "desbanir"}], core.INFO_INVERSAO_PRINCIPAL, 1, 1)
    assert site.gravou == [] and porta.chamadas == []


@pytest.mark.parametrize("estado", [("falhou", "x"), ("ignorado", "Já banida")])
@pytest.mark.parametrize("modo", [core.MODO_SMURF, core.MODO_SMURF_SEM_PUNICAO])
def test_smurf_que_nao_concluiu_nao_deixa_tocar_a_principal(monkeypatch, modo, estado):
    monkeypatch.setattr(core.GargaEnforcer, "_aplicar_ban", lambda *a: estado)
    site, porta, _ = rodar(monkeypatch, modo)
    assert site.gravou == [] and porta.chamadas == []


def test_sem_porta_o_smurf_continua_como_antes(monkeypatch):
    monkeypatch.setattr(core.GargaEnforcer, "_aplicar_ban", lambda *a: ("ignorado", "Já banida"))
    site = Site()
    m = motor(core.MODO_SMURF, None)
    _rodar(monkeypatch, m, site)
    assert _controles(site) == [CARTAO] and not site.gravou[0][2]


# ------------------------------------------------------------------ punição manual pela porta: sem report
@pytest.mark.parametrize("modo", [core.MODO_TOXICIDADE, core.MODO_ALERTA])
def test_manual_do_app_grava_sem_report(monkeypatch, modo):
    site = Site()
    m = _motor(modo, Porta(site), alvos=("111", "222") if modo == core.MODO_TOXICIDADE else ("111",),
               report_url="", contexto={}, resultado_final=None, sem_report=True)
    _rodar(monkeypatch, m, site)
    assert site.gravou and all(dentro for _, _, dentro in site.gravou)


@pytest.mark.parametrize("sinal", [
    {"report_url": "https://cx.gamersclub.com.br/admin/toxicidade/analisar/186184"},
    {"contexto": {"report_id": "186184"}}, {"contexto": {"origem": "analise"}},
])
def test_sem_report_nao_desliga_a_trava_quando_ha_sinal_de_report(sinal):
    m = _motor(core.MODO_TOXICIDADE, object(), **{"report_url": "", "contexto": {}, "resultado_final": None,
                                                  "sem_report": True, **sinal})
    assert m._ligada_a_report()


def test_porta_sem_a_marca_continua_exigindo_o_report(monkeypatch):
    site = Site()
    m = _motor(core.MODO_TOXICIDADE, Porta(site), report_url="", contexto={}, resultado_final=None)
    with pytest.raises(core.ReportNaoPendente):
        _rodar(monkeypatch, m, site)
    assert site.gravou == []


def test_motivo_que_a_pagina_nao_tem_nao_clica_no_ban():
    class SemOpcao:
        url, cliques = "", []

        def evaluate(self, js, arg=None):
            return False if js == core.JS_VALOR_ESCOLHIDO else True

        def inner_text(self, *a, **k):
            return ""

        def locator(self, seletor):
            pagina = self

            class L:
                first = property(lambda s: s)

                def count(s):
                    return 0

                def wait_for(s, **k):
                    pass

                def click(s, **k):
                    pagina.cliques.append(seletor)

            return L()

    pagina = SemOpcao()
    motor = SimpleNamespace(_ir_para=lambda *a: None, porta=None)
    import unittest.mock as mock
    with mock.patch.object(core, "_clicar", lambda b: None), mock.patch.object(core, "_esperar_campo", lambda *a: None):
        with pytest.raises(RuntimeError, match="motivo do banimento"):
            core.GargaEnforcer._aplicar_ban(motor, pagina, "1", {"motivo": "x", "nota": ""})
    assert pagina.cliques == []
