"""Executa a migration 0002 num PostgreSQL de verdade (pgserver) e testa as regras de segurança.

Pulado quando ``pgserver``/``psycopg2`` não estão instalados (não são dependências do app). Para rodar:
``pip install pixeltable-pgserver psycopg2-binary`` e depois ``pytest tests/sql``.
Usa dados sintéticos e um banco temporário; nunca toca o Supabase real.
"""
import json
import os
import sys
import uuid
from pathlib import Path

import pytest

_extra = os.environ.get("TG_PGLIB")
if _extra and _extra not in sys.path:
    sys.path.insert(0, _extra)
pgserver = pytest.importorskip("pixeltable_pgserver")
psycopg2 = pytest.importorskip("psycopg2")

RAIZ = Path(__file__).resolve().parents[2]
MIGRATION = RAIZ / "docs" / "core" / "migrations" / "0002_historico_compartilhado.sql"
HISTORICO = RAIZ / "docs" / "core" / "migrations" / "0001_historico.sql"

PREPARO = """
do $$ begin
  if not exists (select 1 from pg_roles where rolname = 'anon') then create role anon nologin; end if;
  if not exists (select 1 from pg_roles where rolname = 'authenticated') then create role authenticated nologin; end if;
end $$;
create schema if not exists extensions;
grant usage on schema public, extensions to anon, authenticated;
"""

STUBS_PGCRYPTO = """
create or replace function extensions.digest(text, text) returns bytea language sql immutable
  as $$ select sha256(convert_to($1, 'UTF8')) $$;
create or replace function extensions.gen_random_bytes(integer) returns bytea language sql volatile
  as $$ select decode(substr(md5(random()::text || clock_timestamp()::text) || md5(random()::text)
                              || md5(clock_timestamp()::text || random()::text), 1, $1 * 2), 'hex') $$;
"""


@pytest.fixture(scope="module")
def banco(tmp_path_factory):
    srv = pgserver.get_server(tmp_path_factory.mktemp("pg"), cleanup_mode="stop")
    con = psycopg2.connect(srv.get_uri())
    con.autocommit = True
    cur = con.cursor()
    cur.execute(PREPARO)
    try:
        cur.execute("create extension if not exists pgcrypto with schema extensions")
        migration = MIGRATION.read_text(encoding="utf-8")
    except psycopg2.errors.FeatureNotSupported:
        # Postgres de teste sem pgcrypto: dublês equivalentes ao que o Supabase oferece (digest e gen_random_bytes)
        cur.execute(STUBS_PGCRYPTO)
        migration = MIGRATION.read_text(encoding="utf-8").replace(
            "create extension if not exists pgcrypto with schema extensions;", "")
    cur.execute(HISTORICO.read_text(encoding="utf-8"))
    cur.execute(migration)
    cur.execute("select set_config('request.headers', '{\"x-forwarded-for\": \"10.0.0.1\"}', false)")
    yield con
    con.close()
    srv.cleanup()


def rpc(con, nome, *args, papel="anon"):
    """Chama a função como o PostgREST faria (role anon) e devolve o jsonb."""
    cur = con.cursor()
    cur.execute(f"set role {papel}")
    try:
        marcas = ", ".join(["%s"] * len(args))
        cur.execute(f"select public.{nome}({marcas})", args)
        r = cur.fetchone()[0]
        return r if not isinstance(r, str) else json.loads(r)
    finally:
        cur.execute("reset role")


def sql(con, comando, *args):
    cur = con.cursor()
    cur.execute(comando, args)
    return cur.fetchall() if cur.description else None


@pytest.fixture(scope="module")
def equipe(banco):
    dono = sql(banco, "select public.bootstrap_dono('Celso', '1000')")[0][0]
    ana = rpc(banco, "admin_criar_pessoa", dono, "Ana", "2000", "admin")["codigo"]
    bia = rpc(banco, "admin_criar_pessoa", dono, "Bia", "3000", "membro")["codigo"]
    return {"dono": dono, "ana": ana, "bia": bia}


def test_tabelas_fechadas_para_a_api(banco, equipe):
    cur = banco.cursor()
    for tabela in ("equipe_membros", "execucoes_limpeza", "placar_dia", "auditoria_admin", "limite_uso", "historico"):
        cur.execute("set role anon")
        with pytest.raises(psycopg2.errors.InsufficientPrivilege):
            cur.execute(f"select * from public.{tabela}")
        cur.execute("reset role")
    cur.execute("set role anon")
    with pytest.raises(psycopg2.errors.InsufficientPrivilege):
        cur.execute("select public.bootstrap_dono('X', '9')")
    cur.execute("reset role")
    cur.execute("set role anon")
    with pytest.raises(psycopg2.errors.InsufficientPrivilege):
        cur.execute("select public._autenticar('x')")
    cur.execute("reset role")


def test_bootstrap_so_uma_vez_e_codigo_nao_fica_em_claro(banco, equipe):
    with pytest.raises(psycopg2.errors.RaiseException):
        sql(banco, "select public.bootstrap_dono('Outro', '9999')")
    todos = json.dumps(sql(banco, "select to_jsonb(m) from public.equipe_membros m"), default=str)
    assert equipe["dono"] not in todos and equipe["ana"] not in todos


def test_identidade_e_codigo_errado(banco, equipe):
    assert rpc(banco, "quem_sou_eu", equipe["dono"])["papel"] == "dono"
    assert rpc(banco, "quem_sou_eu", equipe["ana"])["papel"] == "admin"
    assert rpc(banco, "quem_sou_eu", equipe["bia"])["papel"] == "membro"
    assert rpc(banco, "quem_sou_eu", "tg_" + "0" * 40) == {"ok": False, "erro": "acesso_negado"}


def test_membro_comum_nao_usa_funcoes_admin(banco, equipe):
    assert rpc(banco, "admin_listar_pessoas", equipe["bia"])["erro"] == "acesso_negado"
    assert rpc(banco, "admin_criar_pessoa", equipe["bia"], "Z", "4000", "membro")["erro"] == "acesso_negado"
    assert rpc(banco, "admin_revogar", equipe["bia"], "2000")["erro"] == "acesso_negado"


def test_dono_e_intocavel_por_rpc(banco, equipe):
    for quem in ("ana", "dono"):                       # admin comum E o próprio dono, pela API
        c = equipe[quem]
        assert rpc(banco, "admin_revogar", c, "1000")["erro"] == "dono_protegido"
        assert rpc(banco, "admin_regerar_codigo", c, "1000")["erro"] == "dono_protegido"
        assert rpc(banco, "admin_definir_papel", c, "1000", "membro")["erro"] == "dono_protegido"
        assert rpc(banco, "admin_definir_papel", c, "1000", "admin")["erro"] == "dono_protegido"
    assert rpc(banco, "quem_sou_eu", equipe["dono"])["papel"] == "dono"          # código do dono segue valendo
    assert rpc(banco, "admin_criar_pessoa", equipe["ana"], "Falso", "5000", "dono")["erro"] == "papel_invalido"
    assert rpc(banco, "admin_definir_papel", equipe["ana"], "3000", "dono")["erro"] == "papel_invalido"
    acoes = [l["acao"] for l in rpc(banco, "admin_auditoria", equipe["dono"], 200)["linhas"]]
    assert any(a.startswith("tentativa_contra_dono") for a in acoes)


def test_dono_e_intocavel_ate_por_sql_comum(banco, equipe):
    for comando in ("update public.equipe_membros set papel = 'admin' where papel = 'dono'",
                    "update public.equipe_membros set ativo = false where papel = 'dono'",
                    "update public.equipe_membros set codigo_hash = '\\x00' where papel = 'dono'",
                    "update public.equipe_membros set admin_id = 'x' where papel = 'dono'",
                    "delete from public.equipe_membros where papel = 'dono'",
                    "update public.equipe_membros set papel = 'dono' where admin_id = '2000'"):
        with pytest.raises((psycopg2.errors.RaiseException, psycopg2.errors.UniqueViolation)):
            sql(banco, comando)
    with pytest.raises(psycopg2.errors.UniqueViolation):
        sql(banco, "insert into public.equipe_membros (nome, admin_id, codigo_hash, papel) "
                   "values ('Outro', '7', '\\x01', 'dono')")
    assert sql(banco, "select count(*) from public.equipe_membros where papel = 'dono' and ativo")[0][0] == 1


def test_dono_so_muda_por_sql_manual_deliberado(banco, equipe):
    novo = sql(banco, "select public.dono_regerar_codigo()")[0][0]
    assert rpc(banco, "quem_sou_eu", equipe["dono"])["ok"] is False
    assert rpc(banco, "quem_sou_eu", novo)["papel"] == "dono"
    equipe["dono"] = novo
    with pytest.raises(psycopg2.errors.InsufficientPrivilege):
        banco.cursor().execute("set role anon; select public.dono_regerar_codigo()")
    banco.cursor().execute("reset role")


def test_admin_comum_pode_criar_revogar_e_promover(banco, equipe):
    c = equipe["ana"]
    novo = rpc(banco, "admin_criar_pessoa", c, "Caio", "6000", "membro")
    assert novo["ok"] and rpc(banco, "admin_criar_pessoa", c, "Caio2", "6000", "membro")["erro"] == "ja_existe"
    assert rpc(banco, "admin_definir_papel", c, "6000", "admin")["ok"]
    assert rpc(banco, "quem_sou_eu", novo["codigo"])["papel"] == "admin"
    assert rpc(banco, "admin_revogar", c, "6000")["ok"]
    assert rpc(banco, "quem_sou_eu", novo["codigo"])["erro"] == "acesso_negado"
    outro = rpc(banco, "admin_regerar_codigo", c, "6000")["codigo"]       # regerar reativa
    assert rpc(banco, "quem_sou_eu", outro)["ok"]
    assert rpc(banco, "admin_revogar", c, "9999")["erro"] == "nao_encontrado"


def test_admin_revoga_a_si_mesmo_mas_dono_continua_admin(banco, equipe):
    ze = rpc(banco, "admin_criar_pessoa", equipe["dono"], "Ze", "8000", "admin")["codigo"]
    assert rpc(banco, "admin_revogar", ze, "8000")["ok"]          # há outro admin (o dono): permitido
    assert rpc(banco, "admin_listar_pessoas", ze)["erro"] == "acesso_negado"


def test_limpeza_incompleta_concluida_por_outro(banco, equipe):
    hoje = sql(banco, "select (now() at time zone 'America/Sao_Paulo')::date")[0][0].isoformat()
    ex = str(uuid.uuid4())
    base = {"id": ex, "dia": hoje, "iniciada_em": hoje + "T10:00:00Z", "numeros": {"total": 10}}
    assert rpc(banco, "registrar_execucoes", equipe["bia"], json.dumps([{**base, "status": "incompleto"}]))["ok"]
    assert rpc(banco, "registrar_execucoes", equipe["ana"],
               json.dumps([{**base, "status": "completo", "finalizada_em": hoje + "T11:00:00Z",
                            "numeros": {"total": 30, "erros": 1}}]))["ok"]
    linha = [l for l in rpc(banco, "resumo_limpezas", equipe["bia"], hoje, hoje)["linhas"] if l["id"] == ex][0]
    assert linha["status"] == "completo"
    assert (linha["iniciada_por"], linha["concluida_por"]) == ("3000", "2000")
    # completo é imutável: nem regride nem troca números/quem concluiu
    assert rpc(banco, "registrar_execucoes", equipe["bia"], json.dumps([{**base, "status": "incompleto"}]))["ok"]
    assert rpc(banco, "registrar_execucoes", equipe["dono"],
               json.dumps([{**base, "status": "completo", "numeros": {"total": 999}}]))["ok"]
    linha = [l for l in rpc(banco, "resumo_limpezas", equipe["bia"], hoje, hoje)["linhas"] if l["id"] == ex][0]
    assert linha["status"] == "completo" and linha["numeros"]["total"] == 30 and linha["concluida_por"] == "2000"
    por = rpc(banco, "dia_limpo", equipe["bia"], hoje)
    assert por["limpo"] and por["concluida_por"] == "2000" and por["iniciada_por"] == "3000"
    assert "nick" not in json.dumps(linha)


def test_validacoes_de_execucao(banco, equipe):
    hoje = sql(banco, "select (now() at time zone 'America/Sao_Paulo')::date")[0][0].isoformat()
    ok = {"id": str(uuid.uuid4()), "dia": hoje, "status": "incompleto", "iniciada_em": hoje + "T10:00:00Z"}
    r = lambda **kw: rpc(banco, "registrar_execucoes", equipe["bia"], json.dumps([{**ok, "id": str(uuid.uuid4()), **kw}]))
    assert r(numeros={"nick_do_jogador": 1})["erro"] == "numeros_invalidos"
    assert r(numeros={"total": "x"})["erro"] == "numeros_invalidos"
    assert r(status="apagado")["erro"] == "status_invalido"
    assert r(dia="2001-01-01")["erro"] == "dia_invalido"
    assert r(id="nao-e-uuid")["erro"] == "formato_invalido"
    assert rpc(banco, "registrar_execucoes", equipe["bia"], json.dumps({"x": 1}))["erro"] == "lote_invalido"


def test_placar_aparelhos_somam_e_nunca_diminuem(banco, equipe):
    hoje = sql(banco, "select (now() at time zone 'America/Sao_Paulo')::date")[0][0].isoformat()
    d1, d2 = str(uuid.uuid4()), str(uuid.uuid4())
    assert rpc(banco, "placar_registrar", equipe["bia"], d1, hoje, 3, 4) == {"ok": True, "smurfs": 3, "principais": 4}
    assert rpc(banco, "placar_registrar", equipe["bia"], d2, hoje, 2, 1)["smurfs"] == 5
    assert rpc(banco, "placar_registrar", equipe["bia"], d1, hoje, 1, 1)["smurfs"] == 5      # menor: não diminui
    assert rpc(banco, "placar_registrar", equipe["bia"], d1, hoje, 6, 4)["smurfs"] == 8
    assert rpc(banco, "placar_registrar", equipe["bia"], d1, hoje, -1, 0)["erro"] == "formato_invalido"
    linhas = rpc(banco, "placar_ler", equipe["ana"], hoje, hoje)["linhas"]       # qualquer pessoa lê
    assert {"dia": hoje, "admin_id": "3000", "nome": "Bia", "smurfs": 8, "principais": 5} in linhas


def test_placar_importacao_unica_e_idempotente(banco, equipe):
    hoje = sql(banco, "select (now() at time zone 'America/Sao_Paulo')::date")[0][0]
    antigo = "2026-10-08"
    lote = json.dumps([{"dia": antigo, "smurfs": 7, "principais": 9}])
    assert rpc(banco, "placar_importar", equipe["ana"], lote)["importadas"] == 1
    assert rpc(banco, "placar_importar", equipe["ana"], lote)["importadas"] == 1           # de novo: não duplica
    linhas = rpc(banco, "placar_ler", equipe["bia"], antigo, antigo, "2000")["linhas"]
    assert linhas == [{"dia": antigo, "admin_id": "2000", "nome": "Ana", "smurfs": 7, "principais": 9}]
    assert rpc(banco, "placar_importar", equipe["ana"], json.dumps([{"dia": hoje.isoformat(), "smurfs": 1}]))["erro"] == "dia_invalido"


def test_placar_nao_aceita_codigo_invalido(banco, equipe):
    hoje = sql(banco, "select (now() at time zone 'America/Sao_Paulo')::date")[0][0].isoformat()
    assert rpc(banco, "placar_registrar", "tg_" + "1" * 40, str(uuid.uuid4()), hoje, 1, 1)["erro"] == "acesso_negado"
    assert rpc(banco, "placar_ler", "lixo", hoje, hoje)["erro"] == "acesso_negado"


def test_eventos_gravam_com_admin_do_codigo(banco, equipe):
    ev = {"id": str(uuid.uuid4()), "modulo": "garga", "tipo": "Smurf", "alvo": "123", "payload": {"a": 1},
          "criado_em": "2026-10-18T10:00:00Z", "admin_id": "FORJADO"}
    assert rpc(banco, "registrar_eventos", equipe["bia"], json.dumps([ev]))["recebidos"] == 1
    assert rpc(banco, "registrar_eventos", equipe["bia"], json.dumps([ev]))["recebidos"] == 1      # idempotente
    linhas = sql(banco, "select admin_id from public.historico where id = %s", ev["id"])
    assert linhas == [("3000",)]


def test_revogar_pessoa_corta_todas_as_funcoes(banco, equipe):
    assert rpc(banco, "admin_revogar", equipe["ana"], "3000")["ok"]
    for fn, args in (("quem_sou_eu", ()), ("placar_ler", ("2026-10-01", "2026-10-02")),
                     ("dia_limpo", ("2026-10-01",)), ("registrar_eventos", ("[]",))):
        assert rpc(banco, fn, equipe["bia"], *args)["erro"] == "acesso_negado"


def test_limite_de_falhas_por_ip(banco, equipe):
    for _ in range(35):
        rpc(banco, "quem_sou_eu", "tg_" + "2" * 40)
    assert rpc(banco, "quem_sou_eu", equipe["dono"])["erro"] == "acesso_negado"      # IP bloqueado na janela
    sql(banco, "delete from public.limite_uso")
    assert rpc(banco, "quem_sou_eu", equipe["dono"])["ok"]
