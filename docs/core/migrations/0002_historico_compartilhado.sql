-- *** OBSOLETA: substituída pela 0003_equipe_codigo_unico.sql (código único + admin GCID/nome). NÃO APLICAR. ***
-- Migration 0002 (v2): histórico compartilhado, placar e painel admin — tudo por RPC com código pessoal
--
-- NÃO APLICADA. Desenho: Trabalho/docs/historico_compartilhado.md. Sem credenciais neste arquivo.
-- APLICAR PRIMEIRO EM UM PROJETO DE TESTE do Supabase (roteiro na seção 8 do doc), nunca direto no real.
-- Ninguém faz login: o app envia um CÓDIGO PESSOAL (guardado no cofre DPAPI de cada PC/notebook) em cada chamada.
-- As tabelas ficam FECHADAS para anon/authenticated; só as funções abaixo (SECURITY DEFINER) as acessam.
-- Blocos: A (tabelas e internas), B (RPC públicas), C (bootstrap do 1º admin, manual), D (só depois de todos atualizarem).

-- =====================================================================================
-- BLOCO A - tabelas e funções internas
-- =====================================================================================
create extension if not exists pgcrypto with schema extensions;

create table if not exists public.equipe_membros (
    id          uuid primary key default gen_random_uuid(),
    nome        text        not null check (char_length(nome) between 1 and 80),
    admin_id    text        not null unique check (char_length(admin_id) between 1 and 40),
    codigo_hash bytea       not null unique,          -- sha256 do código; o código em si nunca é guardado
    papel       text        not null default 'membro' check (papel in ('membro', 'admin', 'dono')),
    ativo       boolean     not null default true,    -- sem validade: vale até ser revogado
    criado_em   timestamptz not null default now(),
    ultimo_uso  timestamptz
);

-- DONO IMUTÁVEL: no máximo UM dono (o Celso). Nem RPC nem admin comum mexem nele: sem revogar, rebaixar,
-- regerar código, apagar ou desativar. Só por SQL manual (função dono_regerar_codigo ou set_config, abaixo).
create unique index if not exists equipe_um_dono on public.equipe_membros ((papel)) where papel = 'dono';

create or replace function public._proteger_dono()
returns trigger
language plpgsql security definer set search_path = public as $$
begin
    if coalesce(current_setting('app.permitir_dono', true), '') = 'sim' then
        if tg_op = 'DELETE' then return old; end if;
        return new;
    end if;
    if tg_op = 'DELETE' then
        if old.papel = 'dono' then raise exception 'o dono não pode ser apagado' using errcode = 'P0001'; end if;
        return old;
    end if;
    if tg_op = 'UPDATE' and old.papel = 'dono' then
        if new.papel <> 'dono' or new.ativo is not true or new.codigo_hash <> old.codigo_hash
           or new.admin_id <> old.admin_id then
            raise exception 'o dono não pode ser alterado, rebaixado, desativado nem ter o código trocado' using errcode = 'P0001';
        end if;
    end if;
    if tg_op = 'UPDATE' and new.papel = 'dono' and old.papel <> 'dono' then
        raise exception 'o papel dono só é atribuído por SQL manual' using errcode = 'P0001';
    end if;
    return new;
end $$;

drop trigger if exists equipe_proteger_dono on public.equipe_membros;
create trigger equipe_proteger_dono before update or delete on public.equipe_membros
    for each row execute function public._proteger_dono();
revoke all on function public._proteger_dono() from public, anon, authenticated;

-- Uma execução de limpeza. Quem iniciou e quem concluiu ficam registrados (podem ser pessoas diferentes).
create table if not exists public.execucoes_limpeza (
    id                   uuid primary key,             -- gerado no app; reenvio é idempotente
    iniciada_por_membro  uuid        not null references public.equipe_membros (id),
    iniciada_por         text        not null,         -- admin_id de quem iniciou
    concluida_por_membro uuid        references public.equipe_membros (id),
    concluida_por        text,                         -- admin_id de quem concluiu
    atualizada_por       text        not null,
    dia                  date        not null,
    status               text        not null check (status in ('incompleto', 'completo')),
    iniciada_em          timestamptz not null,
    finalizada_em        timestamptz,
    numeros              jsonb       not null default '{}'::jsonb check (octet_length(numeros::text) <= 2000),
    app_versao           text        not null default '' check (char_length(app_versao) <= 40),
    recebido_em          timestamptz not null default now(),
    atualizado_em        timestamptz not null default now()
);
create index if not exists execucoes_dia_idx   on public.execucoes_limpeza (dia desc);
create index if not exists execucoes_ini_idx   on public.execucoes_limpeza (iniciada_por, dia desc);

-- Placar (substitui a escrita direta em ban_stats). Uma linha por (dia, pessoa, aparelho) com TOTAIS absolutos:
-- reenviar é seguro (GREATEST) e dois aparelhos da mesma pessoa somam sem se sobrescrever.
create table if not exists public.placar_dia (
    dia           date    not null,
    membro_id     uuid    not null references public.equipe_membros (id),
    dispositivo   uuid    not null,                    -- gerado uma vez por instalação; 000…0 = importação histórica
    admin_id      text    not null,
    smurfs        integer not null default 0 check (smurfs between 0 and 100000),
    principais    integer not null default 0 check (principais between 0 and 100000),
    atualizado_em timestamptz not null default now(),
    primary key (dia, membro_id, dispositivo)
);
create index if not exists placar_dia_admin_idx on public.placar_dia (admin_id, dia desc);

create table if not exists public.auditoria_admin (
    id             bigint generated always as identity primary key,
    quando         timestamptz not null default now(),
    ator_admin_id  text        not null,
    acao           text        not null,
    alvo_admin_id  text,
    detalhes       jsonb       not null default '{}'::jsonb check (octet_length(detalhes::text) <= 2000)
);

create table if not exists public.limite_uso (
    chave   text        not null,
    janela  timestamptz not null,
    n       integer     not null default 0,
    primary key (chave, janela)
);

alter table public.equipe_membros    enable row level security;
alter table public.execucoes_limpeza enable row level security;
alter table public.placar_dia        enable row level security;
alter table public.auditoria_admin   enable row level security;
alter table public.limite_uso        enable row level security;
-- Sem nenhuma policy: anon/authenticated não leem nem escrevem diretamente.
revoke all on public.equipe_membros, public.execucoes_limpeza, public.placar_dia,
    public.auditoria_admin, public.limite_uso from public, anon, authenticated;

-- Reforço: a leitura do histórico detalhado NUNCA é aberta (mesmo que a 0001 original, com SELECT, tenha sido
-- aplicada por engano). O INSERT anônimo antigo segue até o bloco D.
drop policy if exists historico_select_anon on public.historico;
revoke select, update, delete on public.historico from public, anon, authenticated;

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
     where m.codigo_hash = digest(coalesce(p_codigo, ''), 'sha256') and m.ativo;
    if v_id is null then
        perform public._limite('falha:' || v_ip, 30, 3600, true);
        return null;
    end if;
    update public.equipe_membros set ultimo_uso = now() where id = v_id;
    return v_id;
end $$;

-- Autentica e exige papel admin. NULL se o código for inválido OU não for de admin.
create or replace function public._autenticar_admin(p_codigo text)
returns uuid
language plpgsql security definer set search_path = public, extensions as $$
declare v_id uuid := public._autenticar(p_codigo);
begin
    if v_id is null then return null; end if;
    if not exists (select 1 from public.equipe_membros where id = v_id and papel in ('admin', 'dono')) then
        return null;
    end if;
    return v_id;
end $$;

create or replace function public._auditar(p_ator uuid, p_acao text, p_alvo text, p_detalhes jsonb default '{}'::jsonb)
returns void
language sql security definer set search_path = public as $$
    insert into public.auditoria_admin (ator_admin_id, acao, alvo_admin_id, detalhes)
    select m.admin_id, p_acao, p_alvo, coalesce(p_detalhes, '{}'::jsonb) from public.equipe_membros m where m.id = p_ator;
$$;

revoke all on function public._limite(text, integer, integer, boolean) from public, anon, authenticated;
revoke all on function public._autenticar(text) from public, anon, authenticated;
revoke all on function public._autenticar_admin(text) from public, anon, authenticated;
revoke all on function public._auditar(uuid, text, text, jsonb) from public, anon, authenticated;

-- =====================================================================================
-- BLOCO B - funções públicas (RPC) chamadas pelo app com o código pessoal
-- Todas devolvem jsonb {"ok": true, ...} ou {"ok": false, "erro": "..."} (HTTP 200).
-- =====================================================================================

-- Confirma o código no pareamento. Devolve só nome, admin_id e papel.
create or replace function public.quem_sou_eu(p_codigo text)
returns jsonb
language plpgsql security definer set search_path = public, extensions as $$
declare v_id uuid := public._autenticar(p_codigo); v_r record;
begin
    if v_id is null then return jsonb_build_object('ok', false, 'erro', 'acesso_negado'); end if;
    select nome, admin_id, papel into v_r from public.equipe_membros where id = v_id;
    return jsonb_build_object('ok', true, 'nome', v_r.nome, 'admin_id', v_r.admin_id, 'papel', v_r.papel);
end $$;

-- Execuções de limpeza. O admin vem do CÓDIGO, nunca do corpo. Regras:
--  * qualquer pessoa com código válido pode CONCLUIR uma execução incompleta de outra (fica registrado quem
--    iniciou e quem concluiu); * 'completo' nunca volta a 'incompleto' nem é alterado; * nunca se apaga.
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
    v_status text;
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
        v_status := v_e ->> 'status';
        if v_status is null or v_status not in ('incompleto', 'completo') then
            return jsonb_build_object('ok', false, 'erro', 'status_invalido');
        end if;
        v_num := coalesce(v_e -> 'numeros', '{}'::jsonb);
        if jsonb_typeof(v_num) <> 'object' then
            return jsonb_build_object('ok', false, 'erro', 'numeros_invalidos');
        end if;
        if exists (select 1 from jsonb_each(v_num) kv
                    where kv.key <> all (v_chaves_ok) or jsonb_typeof(kv.value) <> 'number') then
            return jsonb_build_object('ok', false, 'erro', 'numeros_invalidos');
        end if;
        insert into public.execucoes_limpeza as x
               (id, iniciada_por_membro, iniciada_por, concluida_por_membro, concluida_por, atualizada_por,
                dia, status, iniciada_em, finalizada_em, numeros, app_versao)
        values ((v_e ->> 'id')::uuid, v_id, v_admin,
                case when v_status = 'completo' then v_id end,
                case when v_status = 'completo' then v_admin end,
                v_admin, v_dia, v_status,
                (v_e ->> 'iniciada_em')::timestamptz, (v_e ->> 'finalizada_em')::timestamptz,
                v_num, left(coalesce(v_e ->> 'app_versao', ''), 40))
        on conflict (id) do update
            set status = excluded.status,
                finalizada_em = excluded.finalizada_em,
                numeros = excluded.numeros,
                concluida_por_membro = excluded.concluida_por_membro,
                concluida_por = excluded.concluida_por,
                atualizada_por = excluded.atualizada_por,
                atualizado_em = now()
          where x.status = 'incompleto';      -- completo é imutável; iniciada_por/dia/iniciada_em nunca mudam
        v_aceitas := v_aceitas + 1;
    end loop;
    return jsonb_build_object('ok', true, 'recebidas', v_aceitas);
exception when invalid_text_representation or datetime_field_overflow or invalid_datetime_format
          or not_null_violation or check_violation or foreign_key_violation then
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
-- Uma execução 'incompleto' aparece com 'iniciada_por' (o app mostra "incompleta por X" e oferece continuar).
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
      from (select x.id, x.dia, x.status, x.iniciada_em, x.finalizada_em, x.numeros,
                   x.iniciada_por, m1.nome as iniciada_por_nome,
                   x.concluida_por, m2.nome as concluida_por_nome
              from public.execucoes_limpeza x
              join public.equipe_membros m1 on m1.id = x.iniciada_por_membro
              left join public.equipe_membros m2 on m2.id = x.concluida_por_membro
             where x.dia between p_desde and p_ate
               and (p_admin_id is null or x.iniciada_por = p_admin_id or x.concluida_por = p_admin_id)
             order by x.dia desc, x.iniciada_em desc
             limit 1000) t;
    return jsonb_build_object('ok', true, 'linhas', v_linhas);
end $$;

-- "Dia limpo por X": quem concluiu (e quem iniciou) a execução 'completo' mais antiga do dia.
create or replace function public.dia_limpo(p_codigo text, p_dia date)
returns jsonb
language plpgsql security definer set search_path = public, extensions as $$
declare v_id uuid := public._autenticar(p_codigo); v_r record;
begin
    if v_id is null then return jsonb_build_object('ok', false, 'erro', 'acesso_negado'); end if;
    if not public._limite('leitura:' || v_id, 600, 3600) then
        return jsonb_build_object('ok', false, 'erro', 'limite_excedido');
    end if;
    select x.concluida_por, m2.nome as concluiu_nome, x.iniciada_por, m1.nome as iniciou_nome, x.finalizada_em
      into v_r
      from public.execucoes_limpeza x
      join public.equipe_membros m1 on m1.id = x.iniciada_por_membro
      join public.equipe_membros m2 on m2.id = x.concluida_por_membro
     where x.dia = p_dia and x.status = 'completo'
     order by coalesce(x.finalizada_em, x.iniciada_em) limit 1;
    if not found then return jsonb_build_object('ok', true, 'limpo', false); end if;
    return jsonb_build_object('ok', true, 'limpo', true,
        'por', v_r.concluiu_nome, 'concluida_por', v_r.concluida_por,
        'iniciada_por_nome', v_r.iniciou_nome, 'iniciada_por', v_r.iniciada_por,
        'quando', v_r.finalizada_em);
end $$;

-- ---------- Placar da equipe ----------
-- Grava os TOTAIS DO DIA deste aparelho (absolutos; GREATEST torna o reenvio idempotente e atômico).
-- Devolve o total da pessoa no dia (soma dos seus aparelhos), para a tela mostrar.
create or replace function public.placar_registrar(p_codigo text, p_dispositivo uuid, p_dia date, p_smurfs integer, p_principais integer)
returns jsonb
language plpgsql security definer set search_path = public, extensions as $$
declare
    v_id uuid := public._autenticar(p_codigo);
    v_admin text;
    v_hoje date := (now() at time zone 'America/Sao_Paulo')::date;
    v_s integer; v_p integer;
begin
    if v_id is null then return jsonb_build_object('ok', false, 'erro', 'acesso_negado'); end if;
    if not public._limite('placar:' || v_id, 1200, 3600) then
        return jsonb_build_object('ok', false, 'erro', 'limite_excedido');
    end if;
    if p_dispositivo is null or p_dia is null or p_dia < v_hoje - 3 or p_dia > v_hoje + 1
       or p_smurfs is null or p_principais is null or p_smurfs < 0 or p_principais < 0 then
        return jsonb_build_object('ok', false, 'erro', 'formato_invalido');
    end if;
    select admin_id into v_admin from public.equipe_membros where id = v_id;
    insert into public.placar_dia as pd (dia, membro_id, dispositivo, admin_id, smurfs, principais)
    values (p_dia, v_id, p_dispositivo, v_admin, p_smurfs, p_principais)
    on conflict (dia, membro_id, dispositivo) do update
        set smurfs = greatest(pd.smurfs, excluded.smurfs),
            principais = greatest(pd.principais, excluded.principais),
            atualizado_em = now();
    select coalesce(sum(smurfs), 0), coalesce(sum(principais), 0) into v_s, v_p
      from public.placar_dia where dia = p_dia and membro_id = v_id;
    return jsonb_build_object('ok', true, 'smurfs', v_s, 'principais', v_p);
exception when check_violation or numeric_value_out_of_range then
    return jsonb_build_object('ok', false, 'erro', 'formato_invalido');
end $$;

-- Importação ÚNICA do placar local antigo da própria pessoa: p_linhas = [{"dia":"2026-10-08","smurfs":3,"principais":5}, ...]
-- Só dias anteriores a hoje; aparelho fixo 000…0 (rodar de novo não duplica: GREATEST).
create or replace function public.placar_importar(p_codigo text, p_linhas jsonb)
returns jsonb
language plpgsql security definer set search_path = public, extensions as $$
declare
    v_id uuid := public._autenticar(p_codigo);
    v_admin text;
    v_hoje date := (now() at time zone 'America/Sao_Paulo')::date;
    v_l jsonb; v_dia date; v_n integer := 0;
begin
    if v_id is null then return jsonb_build_object('ok', false, 'erro', 'acesso_negado'); end if;
    if not public._limite('importar:' || v_id, 20, 3600) then
        return jsonb_build_object('ok', false, 'erro', 'limite_excedido');
    end if;
    if coalesce(jsonb_typeof(p_linhas), '') <> 'array' then
        return jsonb_build_object('ok', false, 'erro', 'lote_invalido');
    end if;
    if jsonb_array_length(p_linhas) > 800 then
        return jsonb_build_object('ok', false, 'erro', 'lote_invalido');
    end if;
    select admin_id into v_admin from public.equipe_membros where id = v_id;
    for v_l in select * from jsonb_array_elements(p_linhas) loop
        v_dia := (v_l ->> 'dia')::date;
        if v_dia >= v_hoje or v_dia < date '2020-01-01' then
            return jsonb_build_object('ok', false, 'erro', 'dia_invalido');
        end if;
        insert into public.placar_dia as pd (dia, membro_id, dispositivo, admin_id, smurfs, principais)
        values (v_dia, v_id, '00000000-0000-0000-0000-000000000000'::uuid, v_admin,
                coalesce((v_l ->> 'smurfs')::integer, 0), coalesce((v_l ->> 'principais')::integer, 0))
        on conflict (dia, membro_id, dispositivo) do update
            set smurfs = greatest(pd.smurfs, excluded.smurfs),
                principais = greatest(pd.principais, excluded.principais),
                atualizado_em = now();
        v_n := v_n + 1;
    end loop;
    return jsonb_build_object('ok', true, 'importadas', v_n);
exception when invalid_text_representation or datetime_field_overflow or invalid_datetime_format
          or check_violation or numeric_value_out_of_range then
    return jsonb_build_object('ok', false, 'erro', 'formato_invalido');
end $$;

-- Todo mundo com código válido LÊ o placar da equipe (por dia e pessoa; sem dado de jogador).
create or replace function public.placar_ler(p_codigo text, p_desde date, p_ate date, p_admin_id text default null)
returns jsonb
language plpgsql security definer set search_path = public, extensions as $$
declare v_id uuid := public._autenticar(p_codigo); v_linhas jsonb;
begin
    if v_id is null then return jsonb_build_object('ok', false, 'erro', 'acesso_negado'); end if;
    if not public._limite('leitura:' || v_id, 600, 3600) then
        return jsonb_build_object('ok', false, 'erro', 'limite_excedido');
    end if;
    if p_desde is null or p_ate is null or p_ate < p_desde or p_ate - p_desde > 366 then
        return jsonb_build_object('ok', false, 'erro', 'periodo_invalido');
    end if;
    select coalesce(jsonb_agg(to_jsonb(t) order by t.dia desc, t.admin_id), '[]'::jsonb) into v_linhas
      from (select pd.dia, m.admin_id, m.nome, sum(pd.smurfs)::integer as smurfs, sum(pd.principais)::integer as principais
              from public.placar_dia pd join public.equipe_membros m on m.id = pd.membro_id
             where pd.dia between p_desde and p_ate and (p_admin_id is null or m.admin_id = p_admin_id)
             group by pd.dia, m.admin_id, m.nome
             order by pd.dia desc, m.admin_id
             limit 3000) t;
    return jsonb_build_object('ok', true, 'linhas', v_linhas);
end $$;

-- ---------- Painel admin (só executa se o código chamador tiver papel admin; tudo auditado) ----------
create or replace function public.admin_listar_pessoas(p_codigo text)
returns jsonb
language plpgsql security definer set search_path = public, extensions as $$
declare v_id uuid := public._autenticar_admin(p_codigo); v_linhas jsonb;
begin
    if v_id is null then return jsonb_build_object('ok', false, 'erro', 'acesso_negado'); end if;
    select coalesce(jsonb_agg(to_jsonb(t) order by t.nome), '[]'::jsonb) into v_linhas
      from (select nome, admin_id, papel, ativo, criado_em, ultimo_uso from public.equipe_membros) t;
    return jsonb_build_object('ok', true, 'pessoas', v_linhas);
end $$;

-- Cria a pessoa e devolve o código UMA vez (no banco fica só o hash).
create or replace function public.admin_criar_pessoa(p_codigo text, p_nome text, p_admin_id text, p_papel text default 'membro')
returns jsonb
language plpgsql security definer set search_path = public, extensions as $$
declare v_id uuid := public._autenticar_admin(p_codigo); v_novo text := 'tg_' || encode(gen_random_bytes(20), 'hex');
begin
    if v_id is null then return jsonb_build_object('ok', false, 'erro', 'acesso_negado'); end if;
    if not public._limite('admin:' || v_id, 60, 3600) then
        return jsonb_build_object('ok', false, 'erro', 'limite_excedido');
    end if;
    if p_papel not in ('membro', 'admin') then return jsonb_build_object('ok', false, 'erro', 'papel_invalido'); end if;
    if exists (select 1 from public.equipe_membros where admin_id = p_admin_id) then
        return jsonb_build_object('ok', false, 'erro', 'ja_existe');
    end if;
    insert into public.equipe_membros (nome, admin_id, codigo_hash, papel)
    values (p_nome, p_admin_id, digest(v_novo, 'sha256'), p_papel);
    perform public._auditar(v_id, 'criar_pessoa', p_admin_id, jsonb_build_object('papel', p_papel));
    return jsonb_build_object('ok', true, 'codigo', v_novo);
exception when check_violation or not_null_violation or unique_violation then
    return jsonb_build_object('ok', false, 'erro', 'formato_invalido');
end $$;

-- Gera um código novo (o antigo deixa de valer) e reativa a pessoa. Devolve o código UMA vez.
create or replace function public.admin_regerar_codigo(p_codigo text, p_admin_id text)
returns jsonb
language plpgsql security definer set search_path = public, extensions as $$
declare v_id uuid := public._autenticar_admin(p_codigo); v_novo text := 'tg_' || encode(gen_random_bytes(20), 'hex');
begin
    if v_id is null then return jsonb_build_object('ok', false, 'erro', 'acesso_negado'); end if;
    if not public._limite('admin:' || v_id, 60, 3600) then
        return jsonb_build_object('ok', false, 'erro', 'limite_excedido');
    end if;
    if exists (select 1 from public.equipe_membros where admin_id = p_admin_id and papel = 'dono') then
        perform public._auditar(v_id, 'tentativa_contra_dono:regerar_codigo', p_admin_id);
        return jsonb_build_object('ok', false, 'erro', 'dono_protegido');
    end if;
    update public.equipe_membros set codigo_hash = digest(v_novo, 'sha256'), ativo = true where admin_id = p_admin_id;
    if not found then return jsonb_build_object('ok', false, 'erro', 'nao_encontrado'); end if;
    perform public._auditar(v_id, 'regerar_codigo', p_admin_id);
    return jsonb_build_object('ok', true, 'codigo', v_novo);
end $$;

-- Revoga o código da pessoa (vale na hora). Nunca deixa o sistema sem admin ativo.
create or replace function public.admin_revogar(p_codigo text, p_admin_id text)
returns jsonb
language plpgsql security definer set search_path = public, extensions as $$
declare v_id uuid := public._autenticar_admin(p_codigo); v_alvo record; v_outros integer;
begin
    if v_id is null then return jsonb_build_object('ok', false, 'erro', 'acesso_negado'); end if;
    if not public._limite('admin:' || v_id, 60, 3600) then
        return jsonb_build_object('ok', false, 'erro', 'limite_excedido');
    end if;
    perform 1 from public.equipe_membros where papel in ('admin', 'dono') and ativo for update;   -- serializa a regra do último admin
    select id, papel, ativo into v_alvo from public.equipe_membros where admin_id = p_admin_id;
    if not found then return jsonb_build_object('ok', false, 'erro', 'nao_encontrado'); end if;
    if v_alvo.papel = 'dono' then
        perform public._auditar(v_id, 'tentativa_contra_dono:revogar', p_admin_id);
        return jsonb_build_object('ok', false, 'erro', 'dono_protegido');
    end if;
    if v_alvo.papel = 'admin' and v_alvo.ativo then
        select count(*) into v_outros from public.equipe_membros where papel in ('admin', 'dono') and ativo and admin_id <> p_admin_id;
        if v_outros = 0 then return jsonb_build_object('ok', false, 'erro', 'ultimo_admin'); end if;
    end if;
    update public.equipe_membros set ativo = false where id = v_alvo.id;
    perform public._auditar(v_id, 'revogar', p_admin_id);
    return jsonb_build_object('ok', true);
end $$;

-- Habilita/remove o papel admin ("transmitir admin"). Nunca remove o último admin ativo.
create or replace function public.admin_definir_papel(p_codigo text, p_admin_id text, p_papel text)
returns jsonb
language plpgsql security definer set search_path = public, extensions as $$
declare v_id uuid := public._autenticar_admin(p_codigo); v_alvo record; v_outros integer;
begin
    if v_id is null then return jsonb_build_object('ok', false, 'erro', 'acesso_negado'); end if;
    if not public._limite('admin:' || v_id, 60, 3600) then
        return jsonb_build_object('ok', false, 'erro', 'limite_excedido');
    end if;
    if p_papel not in ('membro', 'admin') then return jsonb_build_object('ok', false, 'erro', 'papel_invalido'); end if;
    perform 1 from public.equipe_membros where papel in ('admin', 'dono') and ativo for update;
    select id, papel, ativo into v_alvo from public.equipe_membros where admin_id = p_admin_id;
    if not found then return jsonb_build_object('ok', false, 'erro', 'nao_encontrado'); end if;
    if v_alvo.papel = 'dono' then
        perform public._auditar(v_id, 'tentativa_contra_dono:definir_papel', p_admin_id);
        return jsonb_build_object('ok', false, 'erro', 'dono_protegido');
    end if;
    if p_papel = 'membro' and v_alvo.papel = 'admin' and v_alvo.ativo then
        select count(*) into v_outros from public.equipe_membros where papel in ('admin', 'dono') and ativo and admin_id <> p_admin_id;
        if v_outros = 0 then return jsonb_build_object('ok', false, 'erro', 'ultimo_admin'); end if;
    end if;
    update public.equipe_membros set papel = p_papel where id = v_alvo.id;
    perform public._auditar(v_id, 'definir_papel', p_admin_id, jsonb_build_object('papel', p_papel));
    return jsonb_build_object('ok', true);
end $$;

create or replace function public.admin_auditoria(p_codigo text, p_limite integer default 100)
returns jsonb
language plpgsql security definer set search_path = public, extensions as $$
declare v_id uuid := public._autenticar_admin(p_codigo); v_linhas jsonb;
begin
    if v_id is null then return jsonb_build_object('ok', false, 'erro', 'acesso_negado'); end if;
    select coalesce(jsonb_agg(to_jsonb(t) order by t.quando desc), '[]'::jsonb) into v_linhas
      from (select quando, ator_admin_id, acao, alvo_admin_id, detalhes from public.auditoria_admin
             order by id desc limit least(greatest(coalesce(p_limite, 100), 1), 500)) t;
    return jsonb_build_object('ok', true, 'linhas', v_linhas);
end $$;

revoke all on function public.quem_sou_eu(text), public.registrar_execucoes(text, jsonb),
    public.registrar_eventos(text, jsonb), public.resumo_limpezas(text, date, date, text),
    public.dia_limpo(text, date), public.placar_registrar(text, uuid, date, integer, integer),
    public.placar_importar(text, jsonb), public.placar_ler(text, date, date, text),
    public.admin_listar_pessoas(text), public.admin_criar_pessoa(text, text, text, text),
    public.admin_regerar_codigo(text, text), public.admin_revogar(text, text),
    public.admin_definir_papel(text, text, text), public.admin_auditoria(text, integer) from public;
grant execute on function public.quem_sou_eu(text), public.registrar_execucoes(text, jsonb),
    public.registrar_eventos(text, jsonb), public.resumo_limpezas(text, date, date, text),
    public.dia_limpo(text, date), public.placar_registrar(text, uuid, date, integer, integer),
    public.placar_importar(text, jsonb), public.placar_ler(text, date, date, text),
    public.admin_listar_pessoas(text), public.admin_criar_pessoa(text, text, text, text),
    public.admin_regerar_codigo(text, text), public.admin_revogar(text, text),
    public.admin_definir_papel(text, text, text), public.admin_auditoria(text, integer) to anon, authenticated;

-- =====================================================================================
-- BLOCO C - BOOTSTRAP do primeiro admin (manual, só o Celso, no SQL Editor; fora do repositório o valor)
-- =====================================================================================
-- Cria o primeiro admin e devolve o código UMA vez. Só funciona enquanto NÃO existir admin ativo.
-- Nunca exposta à API. Anote o código num gerenciador de senhas; não cole em chat nem em arquivo do projeto.
create or replace function public.bootstrap_dono(p_nome text, p_admin_id text)
returns text
language plpgsql security definer set search_path = public, extensions as $$
declare v_codigo text := 'tg_' || encode(gen_random_bytes(20), 'hex');
begin
    if exists (select 1 from public.equipe_membros where papel = 'dono') then
        raise exception 'o dono já existe; ele só muda por SQL manual (dono_regerar_codigo)';
    end if;
    perform set_config('app.permitir_dono', 'sim', true);   -- só nesta transação
    insert into public.equipe_membros (nome, admin_id, codigo_hash, papel)
    values (p_nome, p_admin_id, digest(v_codigo, 'sha256'), 'dono')
    on conflict (admin_id) do update set codigo_hash = excluded.codigo_hash, papel = 'dono', ativo = true;
    insert into public.auditoria_admin (ator_admin_id, acao, alvo_admin_id)
    values ('sql-editor', 'bootstrap_dono', p_admin_id);
    return v_codigo;
end $$;

-- Troca o código do dono (perdeu/vazou). Só por SQL manual, como o próprio postgres; devolve o código UMA vez.
create or replace function public.dono_regerar_codigo()
returns text
language plpgsql security definer set search_path = public, extensions as $$
declare v_codigo text := 'tg_' || encode(gen_random_bytes(20), 'hex');
begin
    perform set_config('app.permitir_dono', 'sim', true);
    update public.equipe_membros set codigo_hash = digest(v_codigo, 'sha256'), ativo = true where papel = 'dono';
    if not found then raise exception 'não há dono; use bootstrap_dono'; end if;
    insert into public.auditoria_admin (ator_admin_id, acao) values ('sql-editor', 'dono_regerar_codigo');
    return v_codigo;
end $$;
revoke all on function public.bootstrap_dono(text, text), public.dono_regerar_codigo() from public, anon, authenticated;

-- Uso (o Celso, UMA vez, trocando pelo seu nome e seu ID de admin da GC; o resultado aparece uma única vez):
--   select public.bootstrap_dono('Celso', '<SEU_ADMIN_ID>');
-- Se perder/vazar o código do dono:   select public.dono_regerar_codigo();
-- Qualquer outra mudança no dono exige, na MESMA execução:  select set_config('app.permitir_dono','sim',true);  + o UPDATE.

-- =====================================================================================
-- BLOCO D - APLICAR SÓ DEPOIS que todos os PCs estiverem com a versão nova do app
-- =====================================================================================
-- Fecha a escrita direta antiga: historico e ban_stats passam a aceitar apenas as RPCs.
-- drop policy if exists historico_insert_anon on public.historico;
-- revoke insert on public.historico from anon, authenticated;
-- revoke all on public.ban_stats from anon, authenticated;     -- tabela antiga do placar (fica só para consulta do Celso)

-- Importação opcional dos dados que JÁ existam na ban_stats antiga (ajuste os nomes das colunas ao que você vê
-- em Table Editor; no código do Garga eram: data, admin_id, smurfs_banidas, principais_punidas). Só linhas de pessoas
-- já cadastradas em equipe_membros; rodar de novo não duplica (GREATEST).
-- insert into public.placar_dia (dia, membro_id, dispositivo, admin_id, smurfs, principais)
-- select b.data::date, m.id, '00000000-0000-0000-0000-000000000000'::uuid, m.admin_id,
--        coalesce(b.smurfs_banidas, 0), coalesce(b.principais_punidas, 0)
--   from public.ban_stats b join public.equipe_membros m on m.admin_id = b.admin_id::text
--  where b.data::date < (now() at time zone 'America/Sao_Paulo')::date
-- on conflict (dia, membro_id, dispositivo) do update
--    set smurfs = greatest(public.placar_dia.smurfs, excluded.smurfs),
--        principais = greatest(public.placar_dia.principais, excluded.principais);

-- Conferência (rodar depois): todas as tabelas com rls = true
-- select c.relname, c.relrowsecurity as rls from pg_class c join pg_namespace n on n.oid = c.relnamespace
--  where n.nspname = 'public' and c.relkind = 'r' order by 1;

-- Reversão (não executar junto):
--   drop function if exists public.dia_limpo(text, date), public.resumo_limpezas(text, date, date, text),
--     public.registrar_eventos(text, jsonb), public.registrar_execucoes(text, jsonb), public.quem_sou_eu(text),
--     public.placar_registrar(text, uuid, date, integer, integer), public.placar_importar(text, jsonb),
--     public.placar_ler(text, date, date, text), public.admin_listar_pessoas(text),
--     public.admin_criar_pessoa(text, text, text, text), public.admin_regerar_codigo(text, text),
--     public.admin_revogar(text, text), public.admin_definir_papel(text, text, text), public.admin_auditoria(text, integer),
--     public.bootstrap_dono(text, text), public.dono_regerar_codigo(), public._proteger_dono(), public._auditar(uuid, text, text, jsonb),
--     public._autenticar_admin(text), public._autenticar(text), public._limite(text, integer, integer, boolean);
--   drop table public.execucoes_limpeza, public.placar_dia, public.auditoria_admin, public.limite_uso, public.equipe_membros;
