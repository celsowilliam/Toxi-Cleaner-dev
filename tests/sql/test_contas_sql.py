"""Migrations 0008 (contas e permissões) e 0009 (bloqueio) num PostgreSQL local descartável. Nunca toca o Supabase.

O esquema `auth` do Supabase é imitado (usuários e `auth.uid()`). E-mails inventados.
"""
import json
import uuid

import pytest

from tests.sql.test_equipe_sql import ANA, HISTORICO, MIGRATION, PREPARO, RAIZ, STUBS_PGCRYPTO, pgserver, psycopg2

PASTA = RAIZ / "docs" / "core" / "migrations"
AUTH = """
do $$ begin
  if not exists (select 1 from pg_roles where rolname = 'supabase_auth_admin') then create role supabase_auth_admin nologin; end if;
end $$;
create schema if not exists auth;
create table auth.users (id uuid primary key, email text, email_confirmed_at timestamptz, raw_app_meta_data jsonb);
create or replace function auth.uid() returns uuid language sql stable
  as $$ select nullif(current_setting('teste.uid', true), '')::uuid $$;
"""
DONO, BIA, CAIO = ("dono@gamersclub.com.br", "bia@gamersclub.com.br", "caio@gamersclub.com.br")


@pytest.fixture
def banco(tmp_path):
    srv = pgserver.get_server(tmp_path / "pg", cleanup_mode="stop")
    con = psycopg2.connect(srv.get_uri())
    con.autocommit = True
    cur = con.cursor()
    cur.execute(PREPARO)
    cur.execute(AUTH)
    base = MIGRATION.read_text(encoding="utf-8")
    try:
        cur.execute("create extension if not exists pgcrypto with schema extensions")
    except psycopg2.errors.FeatureNotSupported:
        cur.execute(STUBS_PGCRYPTO)
        base = base.replace("create extension if not exists pgcrypto with schema extensions;", "")
    cur.execute(HISTORICO.read_text(encoding="utf-8"))
    cur.execute(base)
    for nome in ("0004_reports_limpos", "0005_placar_corrigir", "0006_presenca_report", "0007_ultimo_dia_limpo",
                 "0008_contas_e_permissoes"):
        cur.execute((PASTA / f"{nome}.sql").read_text(encoding="utf-8"))
    cur.execute("insert into public.membros (email, principal, dono) values (%s, true, true)", (DONO,))
    yield con
    con.close()
    srv.cleanup()


def usuario(con, email, provedor="google", confirmado=True):
    ident = str(uuid.uuid4())
    con.cursor().execute("insert into auth.users values (%s, %s, case when %s then now() end, %s)",
                         (ident, email, confirmado, json.dumps({"provider": provedor})))
    return ident


def rpc(con, uid, nome, *args, caminho=""):
    cur = con.cursor()
    cur.execute("select set_config('teste.uid', %s, false), set_config('request.path', %s, false)", (uid or "", caminho))
    cur.execute("set role " + ("authenticated" if uid else "anon"))
    try:
        cur.execute(f"select public.{nome}({', '.join(['%s'] * len(args))})", args)
        r = cur.fetchone()[0]
        return json.loads(r) if isinstance(r, str) else r
    finally:
        cur.execute("reset role")


def entrar(con, email):
    uid = usuario(con, email)
    assert rpc(con, uid, "meu_acesso")["ok"]
    return uid


def membro(con, dono, email):
    assert rpc(con, dono, "membro_definir", email, True)["ok"]
    return entrar(con, email)


def test_so_conta_google_do_dominio_confirmada_e_na_lista(banco):
    for email, provedor, confirmado in (("x@gmail.com", "google", True), (DONO, "email", True), (DONO, "google", False),
                                        ("fora@gamersclub.com.br", "google", True)):
        assert rpc(banco, usuario(banco, email, provedor, confirmado), "meu_acesso") == {"ok": False, "erro": "acesso_negado"}
    dono = entrar(banco, DONO)
    assert rpc(banco, dono, "meu_acesso")["principal"] is True
    assert rpc(banco, usuario(banco, DONO), "meu_acesso")["ok"] is False          # outro uid, mesmo e-mail


def test_sem_login_nao_chama_nada(banco):
    for nome in ("meu_acesso", "membros_listar"):
        with pytest.raises(psycopg2.errors.InsufficientPrivilege):
            rpc(banco, None, nome)
    cur = banco.cursor()
    for papel in ("anon", "authenticated"):
        cur.execute(f"set role {papel}")
        with pytest.raises(psycopg2.errors.InsufficientPrivilege):
            cur.execute("select * from public.membros")
        cur.execute("reset role")


def test_permissao_nasce_negada_e_replay_so_para_tres(banco):
    dono = entrar(banco, DONO)
    emails = [f"p{i}@gamersclub.com.br" for i in range(4)]
    uids = [membro(banco, dono, e) for e in emails]
    assert rpc(banco, uids[0], "meu_acesso")["funcoes"] == []
    for e in emails[:3]:
        assert rpc(banco, dono, "permissao_definir", e, "replay_gc", True)["ok"]
    assert rpc(banco, dono, "permissao_definir", emails[3], "replay_gc", True)["erro"] == "limite_de_tres"
    assert rpc(banco, dono, "permissao_definir", emails[0], "replay_gc", True)["ok"]            # repetir não conta
    assert rpc(banco, dono, "permissao_definir", emails[0], "replay_gc", False)["ok"]
    assert rpc(banco, dono, "permissao_definir", emails[3], "replay_gc", True)["ok"]


def test_dono_delegado_e_o_principal_protegido(banco):
    dono = entrar(banco, DONO)
    bia, caio = membro(banco, dono, BIA), membro(banco, dono, CAIO)
    assert rpc(banco, bia, "membros_listar")["erro"] == "so_o_dono"
    assert rpc(banco, bia, "dono_definir", BIA, True)["erro"] == "so_o_principal"
    assert rpc(banco, dono, "dono_definir", BIA, True)["ok"]
    assert rpc(banco, bia, "permissao_definir", CAIO, "punir", True)["ok"]
    assert rpc(banco, bia, "dono_definir", CAIO, True)["erro"] == "so_o_principal"
    assert rpc(banco, bia, "membro_definir", DONO, False)["erro"] == "so_o_principal"
    assert rpc(banco, dono, "membro_definir", DONO, False)["erro"] == "principal_protegido"
    assert rpc(banco, dono, "dono_definir", DONO, False)["erro"] == "principal_protegido"
    assert rpc(banco, dono, "dono_definir", BIA, False)["ok"]
    assert rpc(banco, bia, "membros_listar")["erro"] == "so_o_dono"
    assert rpc(banco, dono, "membro_definir", CAIO, False)["ok"]
    assert rpc(banco, caio, "meu_acesso")["ok"] is False


def test_hook_recusa_fora_do_dominio(banco):
    cur = banco.cursor()
    for email, provedor, aceito in ((BIA, "google", True), (BIA, "email", False), ("x@gmail.com", "google", False),
                                    ("x@gamersclub.com.br.evil.com", "google", False)):
        cur.execute("select public.hook_antes_de_criar_usuario(%s)",
                    (json.dumps({"user": {"email": email, "app_metadata": {"provider": provedor}}}),))
        assert (cur.fetchone()[0] == {}) is aceito


def test_0009_codigo_sozinho_nao_abre_e_cada_funcao_pede_a_sua(banco):
    import sys
    sys.path.insert(0, str(RAIZ / "tools"))
    import gerar_codigo_equipe as f
    codigo, salt = f.gerar_codigo(), f.gerar_salt()
    banco.cursor().execute(f.montar_sql(salt, f.calcular_hash(salt, codigo)))
    dono = entrar(banco, DONO)
    bia = membro(banco, dono, BIA)
    validar = lambda uid: rpc(banco, uid, "equipe_validar", codigo, *ANA, caminho="/rpc/equipe_validar")
    assert validar(None)["ok"] and validar(bia)["ok"]                       # antes da 0009 nada muda
    banco.cursor().execute((PASTA / "0009_bloqueio_por_pessoa.sql").read_text(encoding="utf-8"))
    with pytest.raises(psycopg2.errors.InsufficientPrivilege):
        validar(None)
    assert validar(bia)["ok"]
    assert validar(usuario(banco, "fora@gamersclub.com.br"))["ok"] is False
    placar = lambda caminho="/rpc/placar_ler": rpc(banco, bia, "placar_ler", codigo, "2026-12-01", "2026-12-07", None, caminho=caminho)
    assert placar()["ok"] is False
    assert rpc(banco, dono, "permissao_definir", BIA, "punir", True)["ok"]
    assert placar()["ok"] is True
    assert placar("/rpc/funcao_desconhecida")["ok"] is False
    # o autor é o logado, não o que o app mandou; e o código errado continua contando para o limite
    banco.cursor().execute("select set_config('request.headers', '{\"x-forwarded-for\": \"10.0.0.9\"}', false)")
    assert rpc(banco, bia, "presenca_bater", codigo, *ANA, "9100001", caminho="/rpc/presenca_bater")["ok"]
    cur = banco.cursor()
    cur.execute("select distinct autor_email from public.presenca_report")
    assert cur.fetchall() == [(BIA,)]
    for _ in range(31):
        assert rpc(banco, bia, "equipe_validar", "errado", *ANA, caminho="/rpc/equipe_validar")["ok"] is False
    assert validar(bia)["ok"] is False
