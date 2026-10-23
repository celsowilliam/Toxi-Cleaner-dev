"""Executa a migration 0003 (código único da equipe) num PostgreSQL de verdade (pgserver) e testa as regras de segurança.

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
MIGRATION = RAIZ / "docs" / "core" / "migrations" / "0003_equipe_codigo_unico.sql"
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
create or replace function extensions.digest(bytea, text) returns bytea language sql immutable
  as $$ select sha256($1) $$;
create or replace function extensions.gen_random_bytes(integer) returns bytea language sql volatile
  as $$ select decode(substr(md5(random()::text || clock_timestamp()::text) || md5(random()::text)
                              || md5(clock_timestamp()::text || random()::text), 1, $1 * 2), 'hex') $$;
"""

sys.path.insert(0, str(RAIZ / "tools"))
import gerar_codigo_equipe as ferramenta  # noqa: E402

ANA = ("1234567", "Ana")
BIA = ("7654", "Bia")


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


def hoje(banco):
    return sql(banco, "select (now() at time zone 'America/Sao_Paulo')::date")[0][0].isoformat()


def definir_codigo(banco):
    """O que o dono faz: gera código + SQL com a ferramenta e cola no SQL Editor (roda como dono do banco)."""
    codigo = ferramenta.gerar_codigo()
    salt = ferramenta.gerar_salt()
    comando = ferramenta.montar_sql(salt, ferramenta.calcular_hash(salt, codigo))
    assert codigo not in comando                                  # o SQL só leva salt e hash
    versao = sql(banco, comando.strip().splitlines()[-1].rstrip(";"))[0][0]
    return codigo, versao


@pytest.fixture(scope="module")
def equipe(banco):
    codigo, versao = definir_codigo(banco)
    assert versao == 1
    return {"codigo": codigo}


def test_tabelas_fechadas_para_a_api(banco, equipe):
    cur = banco.cursor()
    for tabela in ("equipe_codigo", "execucoes_limpeza", "placar_dia", "auditoria_equipe", "limite_uso", "historico"):
        cur.execute("set role anon")
        with pytest.raises(psycopg2.errors.InsufficientPrivilege):
            cur.execute(f"select * from public.{tabela}")
        cur.execute("reset role")
    for chamada in ("select public.equipe_definir_codigo(decode('00112233445566778899aabbccddeeff', 'hex'), decode('00', 'hex'))",
                    "select public._autenticar('x')"):
        cur.execute("set role anon")
        with pytest.raises(psycopg2.errors.InsufficientPrivilege):
            cur.execute(chamada)
        cur.execute("reset role")


def test_codigo_nao_fica_em_claro_e_formato(banco, equipe):
    assert len(equipe["codigo"]) == 23 and equipe["codigo"].count("-") == 3
    assert not set(equipe["codigo"].replace("-", "")) & set("01OI")                      # sem caracteres confusos
    guardado = json.dumps(sql(banco, "select to_jsonb(e) from public.equipe_codigo e"), default=str)
    assert equipe["codigo"] not in guardado
    assert sql(banco, "select count(*) from public.equipe_codigo")[0][0] == 1
    assert equipe["codigo"] not in json.dumps(sql(banco, "select to_jsonb(a) from public.auditoria_equipe a"), default=str)


def test_codigo_certo_errado_e_identidade(banco, equipe):
    assert rpc(banco, "equipe_validar", equipe["codigo"], *ANA)["ok"] is True
    assert rpc(banco, "equipe_validar", "tg_" + "0" * 40, *ANA) == {"ok": False, "erro": "acesso_negado"}
    assert rpc(banco, "equipe_validar", None, *ANA)["erro"] == "acesso_negado"
    for gcid in ("abc", "123", "123456789", "", None, "12 34", "1234;"):          # GCID: 4 a 8 dígitos
        assert rpc(banco, "equipe_validar", equipe["codigo"], gcid, "Ana")["erro"] == "gcid_invalido", gcid
    for nome in ("", "   ", None, "x" * 81, "Ana\nBia"):
        assert rpc(banco, "equipe_validar", equipe["codigo"], "1234", nome)["erro"] == "nome_invalido", repr(nome)


def test_rotacao_invalida_o_codigo_antigo(banco, equipe):
    antigo = equipe["codigo"]
    novo, versao = definir_codigo(banco)
    assert novo != antigo and versao >= 2
    assert rpc(banco, "equipe_validar", antigo, *ANA)["erro"] == "acesso_negado"      # o antigo morreu na hora
    assert rpc(banco, "equipe_validar", novo, *ANA)["ok"] is True
    assert sql(banco, "select count(*) from public.equipe_codigo")[0][0] == 1
    equipe["codigo"] = novo
    acoes = [a for (a,) in sql(banco, "select acao from public.auditoria_equipe order by id")]
    assert acoes[0] == "criar_codigo" and "rotacionar_codigo" in acoes
    assert all(equipe["codigo"] not in json.dumps(d, default=str)
               for d in sql(banco, "select to_jsonb(a) from public.auditoria_equipe a"))


def test_hash_e_salgado_e_igual_ao_da_ferramenta(banco, equipe):
    salt, hash_ = sql(banco, "select salt, codigo_hash from public.equipe_codigo")[0]
    assert bytes(hash_) == ferramenta.calcular_hash(bytes(salt), equipe["codigo"])
    assert bytes(hash_) != ferramenta.calcular_hash(b"", equipe["codigo"])            # sem o salt não bate


def test_so_o_dono_rotaciona_nenhum_papel_da_api_nem_o_codigo_da_equipe(banco, equipe):
    """T8c: nada acessível por anon/authenticated (nem com o código da equipe) cria, troca, revoga ou lista o código."""
    cur = banco.cursor()
    antes = sql(banco, "select salt, codigo_hash, versao from public.equipe_codigo")
    for papel in ("anon", "authenticated"):
        cur.execute(f"set role {papel}")
        with pytest.raises(psycopg2.errors.InsufficientPrivilege):
            cur.execute("select public.equipe_definir_codigo(decode('00112233445566778899aabbccddeeff', 'hex'), "
                        "decode('00112233445566778899aabbccddeeff00112233445566778899aabbccddeeff', 'hex'))")
        cur.execute("reset role")
        cur.execute(f"set role {papel}")
        with pytest.raises(psycopg2.errors.InsufficientPrivilege):
            cur.execute("select salt, codigo_hash from public.equipe_codigo")           # nem ler o hash
        cur.execute("reset role")
        for tabela in ("equipe_codigo", "auditoria_equipe"):
            cur.execute(f"set role {papel}")
            with pytest.raises(psycopg2.errors.InsufficientPrivilege):
                cur.execute(f"update public.{tabela} set versao = 99" if tabela == "equipe_codigo" else f"delete from public.{tabela}")
            cur.execute("reset role")
    assert sql(banco, "select salt, codigo_hash, versao from public.equipe_codigo") == antes
    # Nenhuma função pública que a API consegue executar mexe no código: a lista é exatamente esta.
    expostas = {n for (n,) in sql(banco, "select p.proname from pg_proc p join pg_namespace s on s.oid = p.pronamespace "
                                         "where s.nspname = 'public' and has_function_privilege('anon', p.oid, 'execute')")}
    assert expostas == {"equipe_validar", "registrar_eventos", "registrar_execucoes", "ler_historico", "resumo_limpezas",
                        "dia_limpo", "placar_registrar", "placar_importar", "placar_ler"}
    # Autenticada com o código da equipe, nenhuma dessas devolve hash/salt do código.
    c = equipe["codigo"]
    dia = hoje(banco)
    saidas = [rpc(banco, "equipe_validar", c, *ANA), rpc(banco, "ler_historico", c, 1000), rpc(banco, "placar_ler", c, dia, dia),
              rpc(banco, "resumo_limpezas", c, dia, dia), rpc(banco, "dia_limpo", c, dia)]
    texto = json.dumps(saidas, default=str)
    salt, hash_ = sql(banco, "select encode(salt, 'hex'), encode(codigo_hash, 'hex') from public.equipe_codigo")[0]
    assert salt not in texto and hash_ not in texto and c not in texto
    # GCID/nome autodeclarados não dão permissão a nada além de rotular: continuam sem poder rotacionar
    for gcid, nome in (("1000", "Celso"), ("99999999", "Dono"), ("1234", "admin")):
        assert rpc(banco, "equipe_validar", c, gcid, nome).get("ok") in (True, False)
    assert sql(banco, "select salt, codigo_hash, versao from public.equipe_codigo") == antes


def test_eventos_gravam_admin_gcid_e_nome_do_app_nao_o_do_corpo(banco, equipe):
    ev = {"id": str(uuid.uuid4()), "modulo": "garga", "tipo": "Smurf", "alvo": "123", "payload": {"a": 1},
          "criado_em": "2026-10-18T10:00:00Z", "admin_id": "FORJADO", "admin_nome": "Forjado"}
    assert rpc(banco, "registrar_eventos", equipe["codigo"], *BIA, json.dumps([ev]))["recebidos"] == 1
    assert rpc(banco, "registrar_eventos", equipe["codigo"], *BIA, json.dumps([ev]))["recebidos"] == 1     # idempotente
    assert sql(banco, "select admin_id, admin_nome from public.historico where id = %s", ev["id"]) == [("7654", "Bia")]
    assert rpc(banco, "registrar_eventos", "tg_" + "1" * 40, *BIA, "[]")["erro"] == "acesso_negado"
    assert rpc(banco, "registrar_eventos", equipe["codigo"], "xx", "Bia", "[]")["erro"] == "gcid_invalido"
    assert rpc(banco, "registrar_eventos", equipe["codigo"], *BIA, json.dumps({"x": 1}))["erro"] == "lote_invalido"


def test_leitura_do_historico_so_com_o_codigo_e_sem_select_direto(banco, equipe):
    ev = {"id": str(uuid.uuid4()), "modulo": "toxi", "tipo": "Cartão", "alvo": "999", "payload": {"acao": "cartao"},
          "criado_em": "2026-10-19T10:00:00Z"}
    rpc(banco, "registrar_eventos", equipe["codigo"], *ANA, json.dumps([ev]))
    lidas = rpc(banco, "ler_historico", equipe["codigo"], 50)
    assert lidas["ok"] is True
    linha = [l for l in lidas["linhas"] if l["id"] == ev["id"]][0]
    assert (linha["admin_id"], linha["admin_nome"], linha["alvo"], linha["modulo"]) == ("1234567", "Ana", "999", "toxi")
    assert [l["id"] for l in rpc(banco, "ler_historico", equipe["codigo"], 50, "toxi")["linhas"]
            if l["modulo"] != "toxi"] == []
    assert rpc(banco, "ler_historico", equipe["codigo"], 50, "lixo")["erro"] == "modulo_invalido"
    assert rpc(banco, "ler_historico", "tg_" + "3" * 40, 50)["erro"] == "acesso_negado"
    cur = banco.cursor()
    cur.execute("set role anon")
    with pytest.raises(psycopg2.errors.InsufficientPrivilege):
        cur.execute("select * from public.historico")        # a tabela segue fechada
    cur.execute("reset role")


def test_limpeza_incompleta_concluida_por_outro_admin(banco, equipe):
    dia = hoje(banco)
    ex = str(uuid.uuid4())
    base = {"id": ex, "dia": dia, "iniciada_em": dia + "T10:00:00Z", "numeros": {"total": 10}}
    c = equipe["codigo"]
    assert rpc(banco, "registrar_execucoes", c, *BIA, json.dumps([{**base, "status": "incompleto"}]))["ok"]
    assert rpc(banco, "registrar_execucoes", c, *ANA,
               json.dumps([{**base, "status": "completo", "finalizada_em": dia + "T11:00:00Z",
                            "numeros": {"total": 30, "erros": 1}}]))["ok"]
    linha = [l for l in rpc(banco, "resumo_limpezas", c, dia, dia)["linhas"] if l["id"] == ex][0]
    assert linha["status"] == "completo"
    assert (linha["iniciada_por"], linha["iniciada_por_nome"]) == ("7654", "Bia")
    assert (linha["concluida_por"], linha["concluida_por_nome"]) == ("1234567", "Ana")
    # completo é imutável: nem regride nem troca números/quem concluiu
    assert rpc(banco, "registrar_execucoes", c, *BIA, json.dumps([{**base, "status": "incompleto"}]))["ok"]
    assert rpc(banco, "registrar_execucoes", c, *BIA, json.dumps([{**base, "status": "completo", "numeros": {"total": 999}}]))["ok"]
    linha = [l for l in rpc(banco, "resumo_limpezas", c, dia, dia)["linhas"] if l["id"] == ex][0]
    assert linha["status"] == "completo" and linha["numeros"]["total"] == 30 and linha["concluida_por"] == "1234567"
    por = rpc(banco, "dia_limpo", c, dia)
    assert por["limpo"] and por["concluida_por"] == "1234567" and por["por"] == "Ana" and por["iniciada_por_nome"] == "Bia"
    assert "nick" not in json.dumps(linha)
    assert rpc(banco, "resumo_limpezas", c, dia, dia, "7654")["linhas"][0]["id"] == ex      # filtro por GCID


def test_validacoes_de_execucao(banco, equipe):
    dia = hoje(banco)
    ok = {"id": str(uuid.uuid4()), "dia": dia, "status": "incompleto", "iniciada_em": dia + "T10:00:00Z"}
    r = lambda **kw: rpc(banco, "registrar_execucoes", equipe["codigo"], *BIA, json.dumps([{**ok, "id": str(uuid.uuid4()), **kw}]))
    assert r(numeros={"nick_do_jogador": 1})["erro"] == "numeros_invalidos"
    assert r(numeros={"total": "x"})["erro"] == "numeros_invalidos"
    assert r(status="apagado")["erro"] == "status_invalido"
    assert r(dia="2001-01-01")["erro"] == "dia_invalido"
    assert r(id="nao-e-uuid")["erro"] == "formato_invalido"
    assert rpc(banco, "registrar_execucoes", equipe["codigo"], *BIA, json.dumps({"x": 1}))["erro"] == "lote_invalido"
    assert rpc(banco, "registrar_execucoes", "tg_" + "4" * 40, *BIA, "[]")["erro"] == "acesso_negado"


def test_placar_por_admin_nunca_diminui(banco, equipe):
    dia, c = hoje(banco), equipe["codigo"]
    assert rpc(banco, "placar_registrar", c, *BIA, dia, 3, 4) == {"ok": True, "smurfs": 3, "principais": 4}
    assert rpc(banco, "placar_registrar", c, *BIA, dia, 1, 1)["smurfs"] == 3          # menor: não diminui
    assert rpc(banco, "placar_registrar", c, *BIA, dia, 6, 4)["smurfs"] == 6
    assert rpc(banco, "placar_registrar", c, *BIA, dia, -1, 0)["erro"] == "formato_invalido"
    linhas = rpc(banco, "placar_ler", c, dia, dia)["linhas"]                            # qualquer admin com o código lê
    assert {"dia": dia, "admin_id": "7654", "nome": "Bia", "smurfs": 6, "principais": 4} in linhas
    assert all(l["admin_id"] == "7654" for l in rpc(banco, "placar_ler", c, dia, dia, "7654")["linhas"])


def test_placar_importacao_unica_e_idempotente(banco, equipe):
    c, antigo = equipe["codigo"], "2026-10-08"
    lote = json.dumps([{"dia": antigo, "smurfs": 7, "principais": 9}])
    assert rpc(banco, "placar_importar", c, *ANA, lote)["importadas"] == 1
    assert rpc(banco, "placar_importar", c, *ANA, lote)["importadas"] == 1           # de novo: não duplica
    assert rpc(banco, "placar_ler", c, antigo, antigo, "1234567")["linhas"] == [
        {"dia": antigo, "admin_id": "1234567", "nome": "Ana", "smurfs": 7, "principais": 9}]
    assert rpc(banco, "placar_importar", c, *ANA, json.dumps([{"dia": hoje(banco), "smurfs": 1}]))["erro"] == "dia_invalido"


def test_placar_nao_aceita_codigo_invalido(banco, equipe):
    dia = hoje(banco)
    assert rpc(banco, "placar_registrar", "tg_" + "5" * 40, *BIA, dia, 1, 1)["erro"] == "acesso_negado"
    assert rpc(banco, "placar_ler", "lixo", dia, dia)["erro"] == "acesso_negado"


def test_nenhuma_tabela_nem_funcao_guarda_dispositivo(banco, equipe):
    cols = sql(banco, "select table_name, column_name from information_schema.columns "
                      "where table_schema = 'public' and column_name ilike '%%dispositivo%%'")
    assert cols == []
    assert sql(banco, "select proname from pg_proc p join pg_namespace n on n.oid = p.pronamespace "
                      "where n.nspname = 'public' and pg_get_function_arguments(p.oid) ilike '%%dispositivo%%'") == []


def test_limite_de_falhas_por_ip_e_total(banco, equipe):
    for _ in range(35):
        rpc(banco, "equipe_validar", "tg_" + "2" * 40, *ANA)
    assert rpc(banco, "equipe_validar", equipe["codigo"], *ANA)["erro"] == "acesso_negado"      # IP bloqueado na janela
    sql(banco, "delete from public.limite_uso")
    assert rpc(banco, "equipe_validar", equipe["codigo"], *ANA)["ok"]
    # IP diferente não é afetado pelo bloqueio do outro
    for _ in range(35):
        rpc(banco, "equipe_validar", "tg_" + "6" * 40, *ANA)
    sql(banco, "select set_config('request.headers', '{\"x-forwarded-for\": \"10.0.0.2\"}', false)")
    assert rpc(banco, "equipe_validar", equipe["codigo"], *ANA)["ok"]
    sql(banco, "select set_config('request.headers', '{\"x-forwarded-for\": \"10.0.0.1\"}', false)")
    sql(banco, "delete from public.limite_uso")
