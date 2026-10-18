-- Migration 0002: histórico compartilhado da equipe (leitura/escrita só por RPC com código pessoal)
--
-- NÃO APLICADA. Desenho: Trabalho/docs/historico_compartilhado.md. Sem credenciais neste arquivo.
-- Aplicar no SQL Editor do Supabase (projeto Gargamel) como postgres, em 3 blocos (A, B, C).
-- Ninguém faz login: o app envia um CÓDIGO PESSOAL (guardado no cofre DPAPI de cada PC) em cada chamada.
-- As tabelas ficam FECHADAS para anon/authenticated; só as funções abaixo (SECURITY DEFINER) as acessam.

-- =====================================================================================
-- BLOCO A - tabelas e funções internas
-- =====================================================================================
create extension if not exists pgcrypto with schema extensions;

create table if not exists public.equipe_membros (
    id          uuid primary key default gen_random_uuid(),
    nome        text        not null check (char_length(nome) between 1 and 80),
    admin_id    text        not null unique check (char_length(admin_id) between 1 and 40),
    codigo_hash bytea       not null unique,          -- sha256 do código; o código em si nunca é guardado
    ativo       boolean     not null default true,
    expira_em   timestamptz,
    criado_em   timestamptz not null default now(),
    ultimo_uso  timestamptz
);

create table if not exists public.execucoes_limpeza (
    id            uuid primary key,                    -- gerado no app; reenvio é idempotente
    membro_id     uuid        not null references public.equipe_membros (id),
    admin_id      text        not null,
    dia           date        not null,
    status        text        not null check (status in ('incompleto', 'completo')),
    iniciada_em   timestamptz not null,
    finalizada_em timestamptz,
    numeros       jsonb       not null default '{}'::jsonb check (octet_length(numeros::text) <= 2000),
    app_versao    text        not null default '' check (char_length(app_versao) <= 40),
    recebido_em   timestamptz not null default now(),
    atualizado_em timestamptz not null default now()
);
create index if not exists execucoes_dia_idx    on public.execucoes_limpeza (dia desc);
create index if not exists execucoes_admin_idx  on public.execucoes_limpeza (admin_id, dia desc);

create table if not exists public.limite_uso (
    chave   text        not null,
    janela  timestamptz not null,
    n       integer     not null default 0,
    primary key (chave, janela)
);

alter table public.equipe_membros    enable row level security;
alter table public.execucoes_limpeza enable row level security;
alter table public.limite_uso        enable row level security;
-- Sem nenhuma policy: anon/authenticated não leem nem escrevem diretamente.
revoke all on public.equipe_membros, public.execucoes_limpeza, public.limite_uso from public, anon, authenticated;

-- Contador por janela fixa. Devolve true enquanto estiver dentro do limite.
create or replace function public._limite(p_chave text, p_max integer, p_janela_seg integer, p_incrementa boolean default true)
returns boolean
language plpgsql security definer set search_path = public as $$
declare
    v_janela timestamptz := to_timestamp(floor(extract(epoch from now()) / p_janela_seg) * p_janela_seg);
    v_n integer;
begin
    if p_incrementa then
        insert into public.limite_uso as l (chave, janela, n) values (p_chave, v_janela, 1)
        on conflict (chave, janela) do update set n = l.n + 1
        returning l.n into v_n;
    else
        select l.n into v_n from public.limite_uso l where l.chave = p_chave and l.janela = v_janela;
    end if;
    return coalesce(v_n, 0) <= p_max;
end $$;

-- Autentica pelo código. Devolve o id do membro ou NULL (sem exceção: o contador de falhas precisa persistir).
create or replace function public._autenticar(p_codigo text)
returns uuid
language plpgsql security definer set search_path = public, extensions as $$
declare
    v_ip text := coalesce(nullif(split_part(coalesce(nullif(current_setting('request.headers', true), '')::json ->> 'x-forwarded-for', ''), ',', 1), ''), 'desconhecido');
    v_id uuid;
begin
    if not public._limite('falha:' || v_ip, 30, 3600, false) then
        return null;
    end if;
    select m.id into v_id
      from public.equipe_membros m
     where m.codigo_hash = digest(coalesce(p_codigo, ''), 'sha256')
       and m.ativo and (m.expira_em is null or m.expira_em > now());
    if v_id is null then
        perform public._limite('falha:' || v_ip, 30, 3600, true);
        return null;
    end if;
    update public.equipe_membros set ultimo_uso = now() where id = v_id;
    return v_id;
end $$;

revoke all on function public._limite(text, integer, integer, boolean) from public, anon, authenticated;
revoke all on function public._autenticar(text) from public, anon, authenticated;

-- =====================================================================================
-- BLOCO B - funções públicas (RPC) chamadas pelo app com o código pessoal
-- =====================================================================================

-- Confirma o código no pareamento e devolve só nome e admin_id.
create or replace function public.quem_sou_eu(p_codigo text)
returns jsonb
language plpgsql security definer set search_path = public, extensions as $$
declare v_id uuid := public._autenticar(p_codigo); v_nome text; v_admin text;
begin
    if v_id is null then return jsonb_build_object('ok', false, 'erro', 'acesso_negado'); end if;
    select nome, admin_id into v_nome, v_admin from public.equipe_membros where id = v_id;
    return jsonb_build_object('ok', true, 'nome', v_nome, 'admin_id', v_admin);
end $$;

-- Execuções de limpeza (uma linha por execução). O admin vem do CÓDIGO, nunca do corpo da chamada.
-- Um registro só avança de 'incompleto' para 'completo' e só pelo próprio dono.
create or replace function public.registrar_execucoes(p_codigo text, p_execucoes jsonb)
returns jsonb
language plpgsql security definer set search_path = public, extensions as $$
declare
    v_id uuid := public._autenticar(p_codigo);
    v_admin text;
    v_e jsonb;
    v_num jsonb;
    v_chaves_ok constant text[] := array['total', 'analisados', 'invalidados', 'duplicados', 'punidos', 'pulados', 'erros'];
    v_hoje date := (now() at time zone 'America/Sao_Paulo')::date;
    v_dia date;
    v_aceitas integer := 0;
begin
    if v_id is null then return jsonb_build_object('ok', false, 'erro', 'acesso_negado'); end if;
    if not public._limite('escrita:' || v_id, 240, 3600) then
        return jsonb_build_object('ok', false, 'erro', 'limite_excedido');
    end if;
    if coalesce(jsonb_typeof(p_execucoes), '') <> 'array' then
        return jsonb_build_object('ok', false, 'erro', 'lote_invalido');
    end if;
    if jsonb_array_length(p_execucoes) > 50 then
        return jsonb_build_object('ok', false, 'erro', 'lote_invalido');
    end if;
    select admin_id into v_admin from public.equipe_membros where id = v_id;

    for v_e in select * from jsonb_array_elements(p_execucoes) loop
        v_dia := (v_e ->> 'dia')::date;
        if v_dia < v_hoje - 30 or v_dia > v_hoje + 1 then
            return jsonb_build_object('ok', false, 'erro', 'dia_invalido');
        end if;
        if (v_e ->> 'status') not in ('incompleto', 'completo') then
            return jsonb_build_object('ok', false, 'erro', 'status_invalido');
        end if;
        v_num := coalesce(v_e -> 'numeros', '{}'::jsonb);
        if jsonb_typeof(v_num) <> 'object'
           or exists (select 1 from jsonb_each(v_num) kv
                       where kv.key <> all (v_chaves_ok) or jsonb_typeof(kv.value) <> 'number') then
            return jsonb_build_object('ok', false, 'erro', 'numeros_invalidos');
        end if;
        insert into public.execucoes_limpeza as x
               (id, membro_id, admin_id, dia, status, iniciada_em, finalizada_em, numeros, app_versao)
        values ((v_e ->> 'id')::uuid, v_id, v_admin, v_dia, v_e ->> 'status',
                (v_e ->> 'iniciada_em')::timestamptz, (v_e ->> 'finalizada_em')::timestamptz,
                v_num, left(coalesce(v_e ->> 'app_versao', ''), 40))
        on conflict (id) do update
            set status = excluded.status, finalizada_em = excluded.finalizada_em,
                numeros = excluded.numeros, atualizado_em = now()
          where x.membro_id = excluded.membro_id and x.status = 'incompleto';
        v_aceitas := v_aceitas + 1;
    end loop;
    return jsonb_build_object('ok', true, 'recebidas', v_aceitas);
exception when invalid_text_representation or datetime_field_overflow or invalid_datetime_format
          or not_null_violation or check_violation then
    return jsonb_build_object('ok', false, 'erro', 'formato_invalido');
end $$;

-- Eventos do histórico detalhado (alvo = nick/id do jogador): SÓ ESCRITA, nunca devolvidos a ninguém.
create or replace function public.registrar_eventos(p_codigo text, p_eventos jsonb)
returns jsonb
language plpgsql security definer set search_path = public, extensions as $$
declare
    v_id uuid := public._autenticar(p_codigo);
    v_admin text;
    v_e jsonb;
    v_n integer := 0;
begin
    if v_id is null then return jsonb_build_object('ok', false, 'erro', 'acesso_negado'); end if;
    if not public._limite('eventos:' || v_id, 3000, 3600) then
        return jsonb_build_object('ok', false, 'erro', 'limite_excedido');
    end if;
    if coalesce(jsonb_typeof(p_eventos), '') <> 'array' then
        return jsonb_build_object('ok', false, 'erro', 'lote_invalido');
    end if;
    if jsonb_array_length(p_eventos) > 200 then
        return jsonb_build_object('ok', false, 'erro', 'lote_invalido');
    end if;
    select admin_id into v_admin from public.equipe_membros where id = v_id;
    for v_e in select * from jsonb_array_elements(p_eventos) loop
        insert into public.historico (id, modulo, tipo, admin_id, alvo, payload, criado_em, app_versao)
        values ((v_e ->> 'id')::uuid, v_e ->> 'modulo', left(v_e ->> 'tipo', 80), v_admin,
                left(coalesce(v_e ->> 'alvo', ''), 200), coalesce(v_e -> 'payload', '{}'::jsonb),
                (v_e ->> 'criado_em')::timestamptz, left(coalesce(v_e ->> 'app_versao', ''), 40))
        on conflict (id) do nothing;
        v_n := v_n + 1;
    end loop;
    return jsonb_build_object('ok', true, 'recebidos', v_n);
exception when invalid_text_representation or datetime_field_overflow or invalid_datetime_format
          or not_null_violation or check_violation then
    return jsonb_build_object('ok', false, 'erro', 'formato_invalido');
end $$;

-- Leitura limitada: SÓ execuções (sem nick/id de jogador, sem payload do histórico). Máx. 92 dias / 1000 linhas.
create or replace function public.resumo_limpezas(p_codigo text, p_desde date, p_ate date, p_admin_id text default null)
returns jsonb
language plpgsql security definer set search_path = public, extensions as $$
declare v_id uuid := public._autenticar(p_codigo); v_linhas jsonb;
begin
    if v_id is null then return jsonb_build_object('ok', false, 'erro', 'acesso_negado'); end if;
    if not public._limite('leitura:' || v_id, 600, 3600) then
        return jsonb_build_object('ok', false, 'erro', 'limite_excedido');
    end if;
    if p_desde is null or p_ate is null or p_ate < p_desde or p_ate - p_desde > 92 then
        return jsonb_build_object('ok', false, 'erro', 'periodo_invalido');
    end if;
    select coalesce(jsonb_agg(to_jsonb(t) order by t.dia desc, t.iniciada_em desc), '[]'::jsonb) into v_linhas
      from (select x.id, x.admin_id, m.nome, x.dia, x.status, x.iniciada_em, x.finalizada_em, x.numeros
              from public.execucoes_limpeza x
              join public.equipe_membros m on m.id = x.membro_id
             where x.dia between p_desde and p_ate
               and (p_admin_id is null or x.admin_id = p_admin_id)
             order by x.dia desc, x.iniciada_em desc
             limit 1000) t;
    return jsonb_build_object('ok', true, 'linhas', v_linhas);
end $$;

-- "Dia limpo por X": quem concluiu a limpeza do dia (a execução 'completo' mais antiga).
create or replace function public.dia_limpo(p_codigo text, p_dia date)
returns jsonb
language plpgsql security definer set search_path = public, extensions as $$
declare v_id uuid := public._autenticar(p_codigo); v_r record;
begin
    if v_id is null then return jsonb_build_object('ok', false, 'erro', 'acesso_negado'); end if;
    if not public._limite('leitura:' || v_id, 600, 3600) then
        return jsonb_build_object('ok', false, 'erro', 'limite_excedido');
    end if;
    select x.admin_id, m.nome, x.finalizada_em into v_r
      from public.execucoes_limpeza x join public.equipe_membros m on m.id = x.membro_id
     where x.dia = p_dia and x.status = 'completo'
     order by coalesce(x.finalizada_em, x.iniciada_em) limit 1;
    if not found then return jsonb_build_object('ok', true, 'limpo', false); end if;
    return jsonb_build_object('ok', true, 'limpo', true, 'por', v_r.nome, 'admin_id', v_r.admin_id,
                              'quando', v_r.finalizada_em);
end $$;

revoke all on function public.quem_sou_eu(text), public.registrar_execucoes(text, jsonb),
    public.registrar_eventos(text, jsonb), public.resumo_limpezas(text, date, date, text),
    public.dia_limpo(text, date) from public;
grant execute on function public.quem_sou_eu(text), public.registrar_execucoes(text, jsonb),
    public.registrar_eventos(text, jsonb), public.resumo_limpezas(text, date, date, text),
    public.dia_limpo(text, date) to anon, authenticated;

-- =====================================================================================
-- Administração (SÓ o Celso, no SQL Editor; nunca expostas à API)
-- =====================================================================================
-- Cria o membro e devolve o código UMA vez. Entregar em canal privado; só o hash fica no banco.
create or replace function public.admin_criar_membro(p_nome text, p_admin_id text, p_dias_validade integer default null)
returns text
language plpgsql security definer set search_path = public, extensions as $$
declare v_codigo text := 'tg_' || encode(gen_random_bytes(20), 'hex');   -- 160 bits
begin
    insert into public.equipe_membros (nome, admin_id, codigo_hash, expira_em)
    values (p_nome, p_admin_id, digest(v_codigo, 'sha256'),
            case when p_dias_validade is null then null else now() + make_interval(days => p_dias_validade) end);
    return v_codigo;
end $$;

-- Revoga na hora (código vazado ou pessoa que saiu). Para trocar o código: revogar e criar de novo com outro admin_id
-- temporário, ou use admin_rotacionar_codigo.
create or replace function public.admin_revogar_membro(p_admin_id text)
returns void
language sql security definer set search_path = public as $$
    update public.equipe_membros set ativo = false where admin_id = p_admin_id;
$$;

create or replace function public.admin_rotacionar_codigo(p_admin_id text)
returns text
language plpgsql security definer set search_path = public, extensions as $$
declare v_codigo text := 'tg_' || encode(gen_random_bytes(20), 'hex');
begin
    update public.equipe_membros
       set codigo_hash = digest(v_codigo, 'sha256'), ativo = true
     where admin_id = p_admin_id;
    if not found then raise exception 'admin_id inexistente'; end if;
    return v_codigo;
end $$;

revoke all on function public.admin_criar_membro(text, text, integer), public.admin_revogar_membro(text),
    public.admin_rotacionar_codigo(text) from public, anon, authenticated;

-- Uso (exemplos, rodar um de cada vez):
--   select public.admin_criar_membro('Fulano', '12345');          -- anote o código mostrado
--   select public.admin_rotacionar_codigo('12345');
--   select public.admin_revogar_membro('12345');

-- =====================================================================================
-- BLOCO C - APLICAR SÓ DEPOIS que todos os PCs estiverem com a versão nova do app
-- (fecha a escrita direta antiga na tabela historico: a partir daqui só entra por RPC)
-- =====================================================================================
-- drop policy if exists historico_insert_anon on public.historico;
-- revoke insert on public.historico from anon, authenticated;

-- Conferência (rodar depois): todas as 4 tabelas com rls = true
-- select c.relname, c.relrowsecurity as rls from pg_class c join pg_namespace n on n.oid = c.relnamespace
--  where n.nspname = 'public' and c.relkind = 'r' order by 1;

-- Reversão (não executar junto):
--   drop function if exists public.dia_limpo(text, date), public.resumo_limpezas(text, date, date, text),
--     public.registrar_eventos(text, jsonb), public.registrar_execucoes(text, jsonb), public.quem_sou_eu(text),
--     public._autenticar(text), public._limite(text, integer, integer, boolean),
--     public.admin_criar_membro(text, text, integer), public.admin_revogar_membro(text), public.admin_rotacionar_codigo(text);
--   drop table public.execucoes_limpeza, public.limite_uso, public.equipe_membros;
