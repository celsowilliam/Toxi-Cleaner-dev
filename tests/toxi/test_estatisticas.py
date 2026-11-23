"""Estatísticas do Histórico GC: cada report conta UMA vez (CSV fixture com o mesmo report várias vezes)."""
import csv
import os
from datetime import date, datetime

import pytest

from modulos.toxi.bot import estatisticas as est

AQUI = os.path.join(os.path.dirname(__file__), "fixtures_hist")
HOJE = date(2026, 10, 16)


def ler():
    with open(os.path.join(AQUI, "processed_reports_repetido.csv"), newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


@pytest.fixture
def base():
    return est.unificar(ler())


def por_id(base):
    return {u.id: u for u in base.unicos}


# ----------------------------------------------------------------- deduplicação
def test_cada_report_conta_uma_vez_e_testes_sao_ignorados(base):
    assert sorted(por_id(base)) == [f"50000{i}" for i in range(1, 10)]    # 9 reports reais
    assert base.linhas_de_teste == 50 and base.ids_de_teste == 2          # 301 e 302 fora
    assert base.linhas_invalidas == 2                                     # timestamp ruim e ID vazio


def test_mesmo_report_tres_vezes_no_mesmo_dia_vale_um(base):
    u = por_id(base)["500001"]
    assert u.rodadas == 3 and u.grupo == "aprovados" and u.primeira.date() == date(2026, 10, 14)


def test_status_e_o_mais_recente_e_a_data_e_a_da_primeira_vez(base):
    u = por_id(base)["500002"]
    assert u.grupo == "aprovados" and u.mudou is True            # revisão -> válido: vale o último
    assert u.primeira == datetime(2026, 10, 14, 9, 0) and u.ultima == datetime(2026, 10, 15, 11, 0)
    h = por_id(base)["500004"]
    assert h.grupo == "hack" and h.primeira.date() == date(2026, 10, 15) and h.ultima.date() == date(2026, 10, 16)


def test_rodar_tres_vezes_nao_soma_tres():
    linhas = ler()
    uma = est.serie_periodo(est.unificar(linhas).unicos, "mes", HOJE)
    tres = est.serie_periodo(est.unificar(linhas * 3).unicos, "mes", HOJE)
    assert uma == tres
    assert est.resumo_serie(tres)["total"] == 9


def test_rodadas_em_horarios_e_dias_diferentes_nao_somam():
    rows = [{"timestamp": f"2026-10-{d:02d} {h:02d}:00:00", "report_numero": "777777", "resultado": "Válido"}
            for d in (10, 11, 12) for h in (8, 14, 20)]
    b = est.unificar(rows)
    assert len(b.unicos) == 1 and b.unicos[0].rodadas == 9
    serie = est.serie_periodo(b.unicos, "mes", HOJE)
    assert est.resumo_serie(serie)["total"] == 1
    por_dia = {r: g["aprovados"] for r, g in serie}
    assert por_dia["10/10"] == 1 and por_dia["11/10"] == 0 and por_dia["12/10"] == 0   # só o 1º dia


def test_ordem_das_linhas_no_arquivo_nao_muda_o_resultado():
    linhas = ler()
    assert est.serie_periodo(est.unificar(linhas).unicos, "mes", HOJE) == \
        est.serie_periodo(est.unificar(list(reversed(linhas))).unicos, "mes", HOJE)


def test_id_com_sustenido_ou_espaco_e_o_mesmo_report():
    rows = [{"timestamp": "2026-10-15 10:00:00", "report_numero": "#500050", "resultado": "Válido"},
            {"timestamp": "2026-10-15 11:00:00", "report_numero": " 500050 ", "resultado": "Válido"}]
    assert len(est.unificar(rows).unicos) == 1


# ----------------------------------------------------------------- categorias
@pytest.mark.parametrize("texto,grupo", [
    ("Válido", "aprovados"), ("válido ✅", "aprovados"), ("VALIDO", "aprovados"),
    ("Smurf", "smurf"), ("Hack", "hack"), ("Hack/Smurf", "hack"), ("Inválido - Hack/Smurf ❌", "hack"),
    ("Sem provas", "sem_prova"), ("Link inválido", "link"), ("Link sem acesso", "link"),
    ("Duplicado", "duplicado"), ("Inválido - Duplicado ❌", "duplicado"),
    ("Revisão manual", "revisao"), ("Revisão Manual ⚠️", "revisao"),
    ("inválido ❌", "outros"), ("Inválido", "outros"), ("Cancelado 🛑", "outros"), ("", "outros"), ("???", "outros"),
])
def test_normalizacao_das_categorias(texto, grupo):
    assert est.normalizar_grupo(texto) == grupo


def test_outros_nao_e_deposito(base):
    contagem = est.resumo_serie(est.serie_periodo(base.unicos, "mes", HOJE))["por_grupo"]
    assert contagem == {"aprovados": 2, "smurf": 1, "sem_prova": 1, "hack": 1, "link": 1, "duplicado": 1,
                        "revisao": 0, "outros": 2}
    assert contagem["outros"] == 2 and sum(contagem.values()) == 9      # só inválido sem detalhe + cancelado


# ----------------------------------------------------------------- séries por período
def test_serie_mes_poe_cada_report_no_dia_da_primeira_vez(base):
    serie = dict(est.serie_periodo(base.unicos, "mes", HOJE))
    assert serie["14/10"]["aprovados"] == 2 and serie["14/10"]["outros"] == 1 and sum(serie["14/10"].values()) == 3
    assert sum(serie["15/10"].values()) == 6 and serie["15/10"]["hack"] == 1
    assert sum(serie["16/10"].values()) == 0       # o 500004 foi refeito no dia 16, mas nasceu no 15


def test_series_de_todos_os_periodos_somam_nove(base):
    for periodo in ("semana", "mes", "trimestre", "ano"):
        assert est.resumo_serie(est.serie_periodo(base.unicos, periodo, HOJE))["total"] == 9, periodo
    dia = est.serie_periodo(base.unicos, "dia", date(2026, 10, 15))
    assert est.resumo_serie(dia)["total"] == 6           # 15/10: 500004..500009 (o 500002 nasceu no dia 14)
    assert len(dia) == 24


def test_tamanhos_das_series(base):
    assert [len(est.serie_periodo(base.unicos, p, HOJE)) for p in ("dia", "semana", "mes", "trimestre", "ano")] == [24, 7, 30, 13, 12]


# ----------------------------------------------------------------- cabeçalho
def test_kpis_derivam_dos_dados_unicos(base):
    r = est.resumo_serie(est.serie_periodo(base.unicos, "mes", HOJE))
    assert r["total"] == 9 and r["aprovados"] == 2 and r["pct_aprovados"] == 22
    assert r["pico_valor"] == 6 and r["pico_rotulo"] == "15/10" and r["media"] == pytest.approx(9 / 30)


def test_chips_filtram_o_pico_mas_nao_o_total(base):
    r = est.resumo_serie(est.serie_periodo(base.unicos, "mes", HOJE), visiveis={"aprovados"})
    assert r["total"] == 9 and r["pico_valor"] == 2 and r["pico_rotulo"] == "14/10" and r["maximo"] == 2


def test_revisao_manual_conta_como_valido_no_kpi_e_continua_separada_nas_barras():
    serie = [("14/10", {"aprovados": 2, "revisao": 3, "outros": 5})]
    r = est.resumo_serie(serie)
    assert r["por_grupo"]["aprovados"] == 2 and r["por_grupo"]["revisao"] == 3      # barras: grupos separados
    assert r["aprovados"] == 2 and r["em_revisao"] == 3 and r["passaram"] == 5      # KPI: passaram = aprovados + revisão
    assert r["total"] == 10 and r["pct_aprovados"] == 50


def test_pct_sem_revisao_nao_muda():
    r = est.resumo_serie([("14/10", {"aprovados": 2, "outros": 7})])
    assert r["passaram"] == r["aprovados"] == 2 and r["em_revisao"] == 0 and r["pct_aprovados"] == 22


def test_cancelado_do_historico_nao_entra_nos_validos():
    # no Histórico "Cancelado" vai para "outros" (não para "revisao"), então nunca soma aos válidos
    assert est.normalizar_grupo("Cancelado 🛑") == "outros"
    r = est.resumo_serie([("14/10", {"aprovados": 1, "outros": 1})])
    assert r["passaram"] == 1


def test_serie_vazia_nao_quebra():
    r = est.resumo_serie(est.serie_periodo([], "mes", HOJE))
    assert r["total"] == 0 and r["pct_aprovados"] == 0 and r["maximo"] == 1


def test_auditoria_explica_os_numeros():
    a = est.auditoria(ler())
    assert a["linhas"] == 67 and a["linhas_invalidas"] == 2
    assert a["ids_unicos"] == 11 and a["ids_unicos_reais"] == 9           # 301/302 + 9 reais
    assert a["linhas_de_teste"] == 50 and a["ids_de_teste"] == 2
    assert a["ids_em_varios_dias"] == 2                    # 500002 e 500004
    assert a["ids_com_status_mudado"] == 1                 # só o 500002 mudou de grupo (o 500004 segue "hack")


def test_tres_rodadas_com_resultado_diferente_vale_o_mais_recente_e_conta_uma_vez():
    rows = [{"timestamp": f"2026-10-15 {h:02d}:00:00", "report_numero": "800001", "resultado": r}
            for h, r in ((10, "Revisão Manual ⚠️"), (11, "válido ✅"), (12, "Inválido - Smurf ❌"))]
    u, = est.unificar(rows * 2).unicos
    assert u.rodadas == 6 and u.grupo == "smurf" and u.mudou is True
    assert est.resumo_serie(est.serie_periodo([u], "mes", HOJE))["por_grupo"]["smurf"] == 1


# ----------------------------------------------------------------- data do reporte (T4)
def _linha(rid, ts, data_report, resultado="válido ✅"):
    return {"timestamp": ts, "report_numero": rid, "data_report": data_report, "staff": "x",
            "resultado": resultado, "motivo": "", "links_encontrados": ""}


def test_serie_agrupa_pelo_dia_do_reporte_e_nao_pelo_dia_do_tratamento():
    # reportes dos dias 05 e 06 tratados no dia 10: contam em 05 e 06, nada em 10
    regs = [_linha("700001", "2026-10-10 10:00:00", "05/10/2026"),
            _linha("700002", "2026-10-10 10:01:00", "06/10/2026"),
            _linha("700003", "2026-10-10 10:02:00", "06/10/2026")]
    b = est.unificar(regs)
    assert b.sem_data_report == 0
    serie = dict(est.serie_periodo(b.unicos, "semana", hoje=date(2026, 10, 10)))
    assert serie["05/10"]["aprovados"] == 1 and serie["06/10"]["aprovados"] == 2 and serie["10/10"]["aprovados"] == 0
    assert est.resumo_serie(list(serie.items()))["total"] == 3


def test_sem_data_do_reporte_usa_a_data_de_tratamento():
    b = est.unificar([_linha("700004", "2026-10-10 10:00:00", ""), _linha("700005", "2026-10-10 11:00:00", "lixo")])
    assert b.sem_data_report == 2
    serie = dict(est.serie_periodo(b.unicos, "semana", hoje=date(2026, 10, 10)))
    assert serie["10/10"]["aprovados"] == 2
