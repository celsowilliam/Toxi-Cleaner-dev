"""Migration 0004 (reports limpos da equipe) num PostgreSQL de verdade, por cima da 0003. Pulado sem pgserver/psycopg2."""
from datetime import date, timedelta

import pytest

from tests.sql.test_equipe_sql import ANA, BIA, RAIZ, banco, definir_codigo, hoje, psycopg2, rpc, sql  # noqa: F401
import psycopg2.extras  # noqa: E402  (só chega aqui se o Postgres de teste existir)

MIGRATION_0004 = RAIZ / "docs" / "core" / "migrations" / "0004_reports_limpos.sql"


@pytest.fixture(scope="module")
def equipe(banco):  # noqa: F811
    banco.cursor().execute(MIGRATION_0004.read_text(encoding="utf-8"))
    banco.cursor().execute(MIGRATION_0004.read_text(encoding="utf-8"))       # rodar de novo não quebra nada
    codigo, _ = definir_codigo(banco)
    return {"codigo": codigo}


def _report(rid, dia, grupo="aprovados", limpo_em="2026-11-04T10:00:00-03:00", **extra):
    return {"report_id": str(rid), "dia": dia, "grupo": grupo, "resultado": "Válido", "motivo": "Racismo",
            "duplicado_de": "", "limpo_em": limpo_em, **extra}


def test_tabela_fechada_e_so_as_funcoes_acessam(banco, equipe):
    cur = banco.cursor()
    cur.execute("set role anon")
    with pytest.raises(psycopg2.errors.InsufficientPrivilege):
        cur.execute("select * from public.reports_limpos")
    cur.execute("reset role")
    d = hoje(banco)
    assert rpc(banco, "registrar_reports", "tg_" + "0" * 40, *ANA, psycopg2.extras.Json([_report(1, d)]))["erro"] == "acesso_negado"
    assert rpc(banco, "ler_reports", "tg_" + "0" * 40, d, d)["erro"] == "acesso_negado"


def test_grava_le_e_quem_limpou_e_o_admin_do_app(banco, equipe):
    d = hoje(banco)
    falso = _report(187010, d, limpo_por="9999", limpo_por_nome="Outro")         # campos de admin no corpo são ignorados
    r = rpc(banco, "registrar_reports", equipe["codigo"], *ANA, psycopg2.extras.Json([falso, _report(187011, d, "hack")]))
    assert r == {"ok": True, "recebidas": 2}
    linhas = rpc(banco, "ler_reports", equipe["codigo"], d, d)["linhas"]
    por_id = {l["report_id"]: l for l in linhas}
    assert por_id["187010"]["limpo_por"] == ANA[0] and por_id["187010"]["limpo_por_nome"] == ANA[1]
    assert por_id["187011"]["grupo"] == "hack" and set(por_id["187010"]) == {
        "report_id", "dia", "grupo", "resultado", "motivo", "duplicado_de", "limpo_em", "limpo_por", "limpo_por_nome"}


def test_reenvio_e_idempotente_e_so_limpeza_mais_nova_substitui(banco, equipe):
    d = hoje(banco)
    rpc(banco, "registrar_reports", equipe["codigo"], *ANA,
        psycopg2.extras.Json([_report(187020, d, "revisao", "2026-11-04T10:00:00-03:00")]))
    rpc(banco, "registrar_reports", equipe["codigo"], *ANA,
        psycopg2.extras.Json([_report(187020, d, "revisao", "2026-11-04T10:00:00-03:00")]))
    rpc(banco, "registrar_reports", equipe["codigo"], *BIA,
        psycopg2.extras.Json([_report(187020, d, "aprovados", "2026-11-04T09:00:00-03:00")]))    # mais antiga: não troca
    linha = next(l for l in rpc(banco, "ler_reports", equipe["codigo"], d, d)["linhas"] if l["report_id"] == "187020")
    assert linha["grupo"] == "revisao" and linha["limpo_por"] == ANA[0]
    rpc(banco, "registrar_reports", equipe["codigo"], *BIA,
        psycopg2.extras.Json([_report(187020, d, "aprovados", "2026-11-04T11:00:00-03:00")]))    # mais nova: troca
    linha = next(l for l in rpc(banco, "ler_reports", equipe["codigo"], d, d)["linhas"] if l["report_id"] == "187020")
    assert linha["grupo"] == "aprovados" and linha["limpo_por"] == BIA[0]
    assert sql(banco, "select count(*) from public.reports_limpos where report_id = '187020'")[0][0] == 1


def test_validacoes(banco, equipe):
    c = equipe["codigo"]
    d = hoje(banco)
    antigo = (date.fromisoformat(d) - timedelta(days=121)).isoformat()
    assert rpc(banco, "registrar_reports", c, *ANA, psycopg2.extras.Json([_report(1, antigo)]))["erro"] == "dia_invalido"
    for ruim in (_report("12a", d), _report(1, d, "qualquer"), _report(1, d, motivo="x" * 201),
                 _report(1, d, duplicado_de="abc"), _report(1, d, limpo_em="ontem")):
        assert rpc(banco, "registrar_reports", c, *ANA, psycopg2.extras.Json([ruim]))["erro"] == "formato_invalido", ruim
    assert rpc(banco, "registrar_reports", c, *ANA, psycopg2.extras.Json([_report(1, d)] * 201))["erro"] == "lote_invalido"
    futuro = _report(187500, d, limpo_em="2099-01-01T00:00:00-03:00")
    assert rpc(banco, "registrar_reports", c, *ANA, psycopg2.extras.Json([futuro]))["erro"] == "limpo_em_invalido"
    lote = [_report(187501, d), _report(187502, antigo)]                    # o 2º é ruim: o 1º também não grava
    assert rpc(banco, "registrar_reports", c, *ANA, psycopg2.extras.Json(lote))["erro"] == "dia_invalido"
    assert sql(banco, "select count(*) from public.reports_limpos where report_id in ('187500', '187501')")[0][0] == 0
    assert rpc(banco, "registrar_reports", c, "abc", "Ana", psycopg2.extras.Json([]))["erro"] == "gcid_invalido"
    assert rpc(banco, "ler_reports", c, d, (date.fromisoformat(d) + timedelta(days=93)).isoformat())["erro"] == "periodo_invalido"
    assert rpc(banco, "ler_reports", c, d, (date.fromisoformat(d) - timedelta(days=1)).isoformat())["erro"] == "periodo_invalido"
