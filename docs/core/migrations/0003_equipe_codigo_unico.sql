-- Migration 0003: compartilhamento de dados da equipe com UM CÓDIGO POR EQUIPE e admin identificado por GCID + nome
--
-- NÃO APLICADA. Substitui a 0002 (que também nunca foi aplicada: NÃO aplique a 0002). Sem credenciais neste arquivo.
-- APLICAR PRIMEIRO EM UM PROJETO DE TESTE do Supabase (roteiro em docs/core/equipe_0003.md), nunca direto no real.
--
-- Modelo:
--   * UM código compartilhado por todos os PCs da equipe. No banco fica só o hash SALGADO (sha256(salt || código)); o
--     código nunca é guardado nem gerado pelo banco: nasce na máquina do dono (tools/gerar_codigo_equipe.py).
--   * Só o dono (Celso) cria/rotaciona o código, colando no SQL Editor do Supabase (logado na conta dele, com 2FA) o SQL
--     que a ferramenta gera (função equipe_definir_codigo, SEM permissão para anon/authenticated/código da equipe).
--     Ao rotacionar, o código antigo para de valer na hora. Rotação NÃO existe no app nem em nenhuma RPC pública.
--   * GCID e nome são autodeclarados: só rotulam quem fez a ação, nunca concedem permissão.
--   * Não se registra qual PC fez o quê: cada gravação leva o ADMIN (GCID + nome) informado uma vez no app.
--   * As tabelas ficam FECHADAS (RLS ligada, sem policy, sem GRANT). Só as funções abaixo (SECURITY DEFINER) as acessam,
--     e todas exigem o código da equipe. Nada de SELECT direto na tabela para anon.
--   * Tentativas erradas são limitadas por IP e no total (ver constantes em _autenticar).

-- =====================================================================================
-- BLOCO A - tabelas e funções internas
-- =====================================================================================
create extension if not exists pgcrypto with schema extensions;

-- Código da equipe: uma única linha. versao sobe a cada rotação.
create table if not exists public.equipe_codigo (
    id            smallint    primary key default 1 check (id = 1),
    salt          bytea       not null check (octet_length(salt) between 16 and 64),
    codigo_hash   bytea       not null check (octet_length(codigo_hash) = 32),   -- sha256(salt || código)
    versao        integer     not null default 1,
    rotacionado_em timestamptz not null default now()
);

-- Histórico detalhado (criado na 0001). admin_id passa a guardar o GCID; admin_nome é o nome informado no app.
alter table public.historico add column if not exists admin_nome text not null default '' check (char_length(admin_nome) <= 80);

-- Uma execução de limpeza. Quem iniciou e quem concluiu (GCID + nome) podem ser pessoas diferentes.
create table if not exists public.execucoes_limpeza (
    id                  uuid primary key,              -- gerado no app; reenvio é idempotente
    iniciada_por        text        not null check (iniciada_por ~ '^[0-9]{4,8}$'),
    iniciada_por_nome   text        not null check (char_length(iniciada_por_nome) between 1 and 80),
    concluida_por       text        check (concluida_por ~ '^[0-9]{4,8}$'),
    concluida_por_nome  text        check (char_length(concluida_por_nome) between 1 and 80),
    dia                 date        not null,
    status              text        not null check (status in ('incompleto', 'completo')),
    iniciada_em         timestamptz not null,
    finalizada_em       timestamptz,
    numeros             jsonb       not null default '{}'::jsonb check (octet_length(numeros::text) <= 2000),
    app_versao          text        not null default '' check (char_length(app_versao) <= 40),
    recebido_em         timestamptz not null default now(),
    atualizado_em       timestamptz not null default now()
);
create index if not exists execucoes_dia_idx on public.execucoes_limpeza (dia desc);
create index if not exists execucoes_ini_idx on public.execucoes_limpeza (iniciada_por, dia desc);

-- Placar: uma linha por (dia, admin). Totais ABSOLUTOS do dia; reenviar é seguro (GREATEST) e nunca diminui.
-- Sem identificação de PC. Se o mesmo admin limpar em dois PCs no mesmo dia, vale o MAIOR total (limitação assumida).
create table if not exists public.placar_dia (
    dia           date    not null,
    admin_id      text    not null check (admin_id ~ '^[0-9]{4,8}$'),
    admin_nome    text    not null check (char_length(admin_nome) between 1 and 80),
    smurfs        integer not null default 0 check (smurfs between 0 and 100000),
    principais    integer not null default 0 check (principais between 0 and 100000),
    atualizado_em timestamptz not null default now(),
    primary key (dia, admin_id)
);

-- Registro do que o DONO fez no código (criar/rotacionar). Nunca contém o código.
create table if not exists public.auditoria_equipe (
    id      bigint generated always as identity primary key,
    quando  timestamptz not null default now(),
    acao    text        not null,
    detalhes jsonb      not null default '{}'::jsonb check (octet_length(detalhes::text) <= 2000)
);

create table if not exists public.limite_uso (
    chave   text        not null,
    janela  timestamptz not null,
    n       integer     not null default 0,
    primary key (chave, janela)
);

alter table public.equipe_codigo     enable row level security;
alter table public.execucoes_limpeza enable row level security;
alter table public.placar_dia        enable row level security;
alter table public.auditoria_equipe  enable row level security;
alter table public.limite_uso        enable row level security;
-- Sem nenhuma policy: anon/authenticated não leem nem escrevem diretamente.
revoke all on public.equipe_codigo, public.execucoes_limpeza, public.placar_dia,
    public.auditoria_equipe, public.limite_uso from public, anon, authenticated;

-- A leitura do histórico detalhado NUNCA é aberta direto na tabela (mesmo que a 0001, com SELECT, tenha sido
-- aplicada por engano). Quem precisa ler usa ler_historico(código). O INSERT anônimo antigo segue até o bloco D.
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

-- Confere o código da equipe (hash). true/false, sem exceção: o contador de falhas precisa persistir.
-- Limites de tentativa ERRADA: por IP (cf-connecting-ip ou último x-forwarded-for) e no total do projeto.
-- O código gerado pelo servidor tem 160 bits; adivinhar não é viável, o limite é uma segunda camada.
create or replace function public._autenticar(p_codigo text)
returns boolean
language plpgsql security definer set search_path = public, extensions as $$
declare
    c_max_ip      constant integer := 30;      -- falhas por IP por hora
    c_max_total   constant integer := 300;     -- falhas no projeto inteiro por hora
    v_hdr  json := coalesce(nullif(current_setting('request.headers', true), '')::json, '{}'::json);
    v_ip   text := coalesce(nullif(v_hdr ->> 'cf-connecting-ip', ''),
                            nullif(trim(regexp_replace(coalesce(v_hdr ->> 'x-forwarded-for', ''), '^.*,', '')), ''),
                            'desconhecido');
    v_ok   boolean;
begin
    if not public._limite('falha:ip:' || v_ip, c_max_ip, 3600, false)
       or not public._limite('falha:total', c_max_total, 3600, false) then
        return false;
    end if;
    select exists (select 1 from public.equipe_codigo e
                    where e.codigo_hash = digest(e.salt || convert_to(coalesce(p_codigo, ''), 'UTF8'), 'sha256')) into v_ok;
    if not v_ok then
        perform public._limite('falha:ip:' || v_ip, c_max_ip, 3600, true);
        perform public._limite('falha:total', c_max_total, 3600, true);
    end if;
    return v_ok;
end $$;

-- Valida a identidade do admin enviada pelo app. Devolve o motivo ou NULL se estiver ok.
create or replace function public._erro_identidade(p_gcid text, p_nome text)
returns text
language sql immutable set search_path = public as $$
    select case
        when p_gcid is null or p_gcid !~ '^[0-9]{4,8}$' then 'gcid_invalido'
        when p_nome is null or char_length(btrim(p_nome)) not between 1 and 80
             or p_nome ~ '[[:cntrl:]]' then 'nome_invalido'
    end
$$;

revoke all on function public._limite(text, integer, integer, boolean) from public, anon, authenticated;
revoke all on function public._autenticar(text) from public, anon, authenticated;
revoke all on function public._erro_identidade(text, text) from public, anon, authenticated;

-- =====================================================================================
-- BLOCO B - funções públicas (RPC) chamadas pelo app com o código da equipe
-- Todas devolvem jsonb {"ok": true, ...} ou {"ok": false, "erro": "..."} (HTTP 200).
-- =====================================================================================

-- Confirma o código e a identidade no pareamento (o app só grava no cofre se isto der ok).
create or replace function public.equipe_validar(p_codigo text, p_gcid text, p_nome text)
returns jsonb
language plpgsql security definer set search_path = public, extensions as $$
declare v_erro text; v_versao integer;
begin
    if not public._autenticar(p_codigo) then return jsonb_build_object('ok', false, 'erro', 'acesso_negado'); end if;
    v_erro := public._erro_identidade(p_gcid, p_nome);
    if v_erro is not null then return jsonb_build_object('ok', false, 'erro', v_erro); end if;
    select versao into v_versao from public.equipe_codigo;
    return jsonb_build_object('ok', true, 'versao', v_versao);
end $$;

-- Execuções de limpeza. Regras:
--  * qualquer admin com o código pode CONCLUIR uma execução incompleta de outro (fica registrado quem iniciou e quem
--    concluiu); * 'completo' nunca volta a 'incompleto' nem é alterado; * nunca se apaga.
create or replace function public.registrar_execucoes(p_codigo text, p_gcid text, p_nome text, p_execucoes jsonb)
returns jsonb
language plpgsql security definer set search_path = public, extensions as $$
declare
    v_erro text;
    v_nome text := btrim(p_nome);
    v_e jsonb;
    v_num jsonb;
    v_chaves_ok constant text[] := array['total', 'analisados', 'invalidados', 'duplicados', 'punidos', 'pulados', 'erros'];
    v_hoje date := (now() at time zone 'America/Sao_Paulo')::date;
    v_dia date;
    v_status text;
    v_aceitas integer := 0;
begin
    if not public._autenticar(p_codigo) then return jsonb_build_object('ok', false, 'erro', 'acesso_negado'); end if;
    v_erro := public._erro_identidade(p_gcid, p_nome);
    if v_erro is not null then return jsonb_build_object('ok', false, 'erro', v_erro); end if;
    if not public._limite('escrita:' || p_gcid, 240, 3600) then
        return jsonb_build_object('ok', false, 'erro', 'limite_excedido');
    end if;
    if coalesce(jsonb_typeof(p_execucoes), '') <> 'array' or jsonb_array_length(p_execucoes) > 50 then
        return jsonb_build_object('ok', false, 'erro', 'lote_invalido');
    end if;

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
               (id, iniciada_por, iniciada_por_nome, concluida_por, concluida_por_nome,
                dia, status, iniciada_em, finalizada_em, numeros, app_versao)
        values ((v_e ->> 'id')::uuid, p_gcid, v_nome,
                case when v_status = 'completo' then p_gcid end,
                case when v_status = 'completo' then v_nome end,
                v_dia, v_status,
                (v_e ->> 'iniciada_em')::timestamptz, (v_e ->> 'finalizada_em')::timestamptz,
                v_num, left(coalesce(v_e ->> 'app_versao', ''), 40))
        on conflict (id) do update
            set status = excluded.status,
                finalizada_em = excluded.finalizada_em,
                numeros = excluded.numeros,
                concluida_por = excluded.concluida_por,
                concluida_por_nome = excluded.concluida_por_nome,
                atualizado_em = now()
          where x.status = 'incompleto';      -- completo é imutável; iniciada_por/dia/iniciada_em nunca mudam
        v_aceitas := v_aceitas + 1;
    end loop;
    return jsonb_build_object('ok', true, 'recebidas', v_aceitas);
exception when invalid_text_representation or datetime_field_overflow or invalid_datetime_format
          or not_null_violation or check_violation then
    return jsonb_build_object('ok', false, 'erro', 'formato_invalido');
end $$;

-- Eventos do histórico detalhado. O admin gravado é o INFORMADO NO APP (gcid + nome), nunca o que vier dentro do evento.
create or replace function public.registrar_eventos(p_codigo text, p_gcid text, p_nome text, p_eventos jsonb)
returns jsonb
language plpgsql security definer set search_path = public, extensions as $$
declare
    v_erro text;
    v_nome text := btrim(p_nome);
    v_e jsonb;
    v_n integer := 0;
begin
    if not public._autenticar(p_codigo) then return jsonb_build_object('ok', false, 'erro', 'acesso_negado'); end if;
    v_erro := public._erro_identidade(p_gcid, p_nome);
    if v_erro is not null then return jsonb_build_object('ok', false, 'erro', v_erro); end if;
    if not public._limite('eventos:' || p_gcid, 3000, 3600) then
        return jsonb_build_object('ok', false, 'erro', 'limite_excedido');
    end if;
    if coalesce(jsonb_typeof(p_eventos), '') <> 'array' or jsonb_array_length(p_eventos) > 200 then
        return jsonb_build_object('ok', false, 'erro', 'lote_invalido');
    end if;
    for v_e in select * from jsonb_array_elements(p_eventos) loop
        insert into public.historico (id, modulo, tipo, admin_id, admin_nome, alvo, payload, criado_em, app_versao)
        values ((v_e ->> 'id')::uuid, v_e ->> 'modulo', left(v_e ->> 'tipo', 80), p_gcid, v_nome,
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

-- LEITURA do histórico da equipe (Histórico > Equipe): quem baniu/puniu quem. Exige o código; mais recentes primeiro.
-- Máx. 1000 linhas por chamada. A tabela continua sem SELECT para anon: só esta função a lê.
create or replace function public.ler_historico(p_codigo text, p_limite integer default 300,
                                                p_modulo text default null, p_desde timestamptz default null)
returns jsonb
language plpgsql security definer set search_path = public, extensions as $$
declare v_linhas jsonb;
begin
    if not public._autenticar(p_codigo) then return jsonb_build_object('ok', false, 'erro', 'acesso_negado'); end if;
    if not public._limite('leitura:' || public._chave_leitura(), 600, 3600) then
        return jsonb_build_object('ok', false, 'erro', 'limite_excedido');
    end if;
    if p_modulo is not null and p_modulo not in ('garga', 'toxi') then
        return jsonb_build_object('ok', false, 'erro', 'modulo_invalido');
    end if;
    select coalesce(jsonb_agg(to_jsonb(t) order by t.criado_em desc), '[]'::jsonb) into v_linhas
      from (select h.id, h.modulo, h.tipo, h.admin_id, h.admin_nome, h.alvo, h.payload, h.criado_em, h.app_versao
              from public.historico h
             where (p_modulo is null or h.modulo = p_modulo) and (p_desde is null or h.criado_em >= p_desde)
             order by h.criado_em desc
             limit least(greatest(coalesce(p_limite, 300), 1), 1000)) t;
    return jsonb_build_object('ok', true, 'linhas', v_linhas);
end $$;

-- Resumo das limpezas: SÓ execuções (sem nick/id de jogador). Máx. 92 dias / 1000 linhas.
create or replace function public.resumo_limpezas(p_codigo text, p_desde date, p_ate date, p_gcid text default null)
returns jsonb
language plpgsql security definer set search_path = public, extensions as $$
declare v_linhas jsonb;
begin
    if not public._autenticar(p_codigo) then return jsonb_build_object('ok', false, 'erro', 'acesso_negado'); end if;
    if not public._limite('leitura:' || public._chave_leitura(), 600, 3600) then
        return jsonb_build_object('ok', false, 'erro', 'limite_excedido');
    end if;
    if p_desde is null or p_ate is null or p_ate < p_desde or p_ate - p_desde > 92 then
        return jsonb_build_object('ok', false, 'erro', 'periodo_invalido');
    end if;
    select coalesce(jsonb_agg(to_jsonb(t) order by t.dia desc, t.iniciada_em desc), '[]'::jsonb) into v_linhas
      from (select x.id, x.dia, x.status, x.iniciada_em, x.finalizada_em, x.numeros,
                   x.iniciada_por, x.iniciada_por_nome, x.concluida_por, x.concluida_por_nome
              from public.execucoes_limpeza x
             where x.dia between p_desde and p_ate
               and (p_gcid is null or x.iniciada_por = p_gcid or x.concluida_por = p_gcid)
             order by x.dia desc, x.iniciada_em desc
             limit 1000) t;
    return jsonb_build_object('ok', true, 'linhas', v_linhas);
end $$;

-- "Dia limpo por X": quem concluiu (e quem iniciou) a execução 'completo' mais antiga do dia.
create or replace function public.dia_limpo(p_codigo text, p_dia date)
returns jsonb
language plpgsql security definer set search_path = public, extensions as $$
declare v_r record;
begin
    if not public._autenticar(p_codigo) then return jsonb_build_object('ok', false, 'erro', 'acesso_negado'); end if;
    if not public._limite('leitura:' || public._chave_leitura(), 600, 3600) then
        return jsonb_build_object('ok', false, 'erro', 'limite_excedido');
    end if;
    select x.concluida_por, x.concluida_por_nome, x.iniciada_por, x.iniciada_por_nome, x.finalizada_em
      into v_r
      from public.execucoes_limpeza x
     where x.dia = p_dia and x.status = 'completo'
     order by coalesce(x.finalizada_em, x.iniciada_em) limit 1;
    if not found then return jsonb_build_object('ok', true, 'limpo', false); end if;
    return jsonb_build_object('ok', true, 'limpo', true,
        'concluida_por', v_r.concluida_por, 'por', v_r.concluida_por_nome,
        'iniciada_por', v_r.iniciada_por, 'iniciada_por_nome', v_r.iniciada_por_nome,
        'quando', v_r.finalizada_em);
end $$;

-- ---------- Placar da equipe ----------
-- Grava os TOTAIS DO DIA deste admin (absolutos; GREATEST torna o reenvio idempotente e atômico). Devolve o total do admin.
create or replace function public.placar_registrar(p_codigo text, p_gcid text, p_nome text, p_dia date, p_smurfs integer, p_principais integer)
returns jsonb
language plpgsql security definer set search_path = public, extensions as $$
declare
    v_erro text;
    v_hoje date := (now() at time zone 'America/Sao_Paulo')::date;
    v_s integer; v_p integer;
begin
    if not public._autenticar(p_codigo) then return jsonb_build_object('ok', false, 'erro', 'acesso_negado'); end if;
    v_erro := public._erro_identidade(p_gcid, p_nome);
    if v_erro is not null then return jsonb_build_object('ok', false, 'erro', v_erro); end if;
    if not public._limite('placar:' || p_gcid, 1200, 3600) then
        return jsonb_build_object('ok', false, 'erro', 'limite_excedido');
    end if;
    if p_dia is null or p_dia < v_hoje - 3 or p_dia > v_hoje + 1
       or p_smurfs is null or p_principais is null or p_smurfs < 0 or p_principais < 0 then
        return jsonb_build_object('ok', false, 'erro', 'formato_invalido');
    end if;
    insert into public.placar_dia as pd (dia, admin_id, admin_nome, smurfs, principais)
    values (p_dia, p_gcid, btrim(p_nome), p_smurfs, p_principais)
    on conflict (dia, admin_id) do update
        set smurfs = greatest(pd.smurfs, excluded.smurfs),
            principais = greatest(pd.principais, excluded.principais),
            admin_nome = excluded.admin_nome,
            atualizado_em = now()
    returning pd.smurfs, pd.principais into v_s, v_p;
    return jsonb_build_object('ok', true, 'smurfs', v_s, 'principais', v_p);
exception when check_violation or numeric_value_out_of_range then
    return jsonb_build_object('ok', false, 'erro', 'formato_invalido');
end $$;

-- Importação ÚNICA do placar local antigo do próprio admin: p_linhas = [{"dia":"2026-10-08","smurfs":3,"principais":5}, ...]
-- Só dias anteriores a hoje (rodar de novo não duplica: GREATEST).
create or replace function public.placar_importar(p_codigo text, p_gcid text, p_nome text, p_linhas jsonb)
returns jsonb
language plpgsql security definer set search_path = public, extensions as $$
declare
    v_erro text;
    v_hoje date := (now() at time zone 'America/Sao_Paulo')::date;
    v_l jsonb; v_dia date; v_n integer := 0;
begin
    if not public._autenticar(p_codigo) then return jsonb_build_object('ok', false, 'erro', 'acesso_negado'); end if;
    v_erro := public._erro_identidade(p_gcid, p_nome);
    if v_erro is not null then return jsonb_build_object('ok', false, 'erro', v_erro); end if;
    if not public._limite('importar:' || p_gcid, 20, 3600) then
        return jsonb_build_object('ok', false, 'erro', 'limite_excedido');
    end if;
    if coalesce(jsonb_typeof(p_linhas), '') <> 'array' or jsonb_array_length(p_linhas) > 800 then
        return jsonb_build_object('ok', false, 'erro', 'lote_invalido');
    end if;
    for v_l in select * from jsonb_array_elements(p_linhas) loop
        v_dia := (v_l ->> 'dia')::date;
        if v_dia >= v_hoje or v_dia < date '2020-01-01' then
            return jsonb_build_object('ok', false, 'erro', 'dia_invalido');
        end if;
        insert into public.placar_dia as pd (dia, admin_id, admin_nome, smurfs, principais)
        values (v_dia, p_gcid, btrim(p_nome),
                coalesce((v_l ->> 'smurfs')::integer, 0), coalesce((v_l ->> 'principais')::integer, 0))
        on conflict (dia, admin_id) do update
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

-- Todo mundo com o código LÊ o placar da equipe (por dia e admin; sem dado de jogador).
create or replace function public.placar_ler(p_codigo text, p_desde date, p_ate date, p_gcid text default null)
returns jsonb
language plpgsql security definer set search_path = public, extensions as $$
declare v_linhas jsonb;
begin
    if not public._autenticar(p_codigo) then return jsonb_build_object('ok', false, 'erro', 'acesso_negado'); end if;
    if not public._limite('leitura:' || public._chave_leitura(), 600, 3600) then
        return jsonb_build_object('ok', false, 'erro', 'limite_excedido');
    end if;
    if p_desde is null or p_ate is null or p_ate < p_desde or p_ate - p_desde > 366 then
        return jsonb_build_object('ok', false, 'erro', 'periodo_invalido');
    end if;
    select coalesce(jsonb_agg(to_jsonb(t) order by t.dia desc, t.admin_id), '[]'::jsonb) into v_linhas
      from (select pd.dia, pd.admin_id, pd.admin_nome as nome, pd.smurfs, pd.principais
              from public.placar_dia pd
             where pd.dia between p_desde and p_ate and (p_gcid is null or pd.admin_id = p_gcid)
             order by pd.dia desc, pd.admin_id
             limit 3000) t;
    return jsonb_build_object('ok', true, 'linhas', v_linhas);
end $$;

-- Chave do limite de LEITURA: uma por projeto (sem identidade de PC/pessoa nas leituras).
create or replace function public._chave_leitura()
returns text
language sql immutable as $$ select 'equipe' $$;
revoke all on function public._chave_leitura() from public, anon, authenticated;

revoke all on function public.equipe_validar(text, text, text), public.registrar_execucoes(text, text, text, jsonb),
    public.registrar_eventos(text, text, text, jsonb), public.ler_historico(text, integer, text, timestamptz),
    public.resumo_limpezas(text, date, date, text), public.dia_limpo(text, date),
    public.placar_registrar(text, text, text, date, integer, integer),
    public.placar_importar(text, text, text, jsonb), public.placar_ler(text, date, date, text) from public;
grant execute on function public.equipe_validar(text, text, text), public.registrar_execucoes(text, text, text, jsonb),
    public.registrar_eventos(text, text, text, jsonb), public.ler_historico(text, integer, text, timestamptz),
    public.resumo_limpezas(text, date, date, text), public.dia_limpo(text, date),
    public.placar_registrar(text, text, text, date, integer, integer),
    public.placar_importar(text, text, text, jsonb), public.placar_ler(text, date, date, text) to anon, authenticated;

-- =====================================================================================
-- BLOCO C - CÓDIGO DA EQUIPE (manual, só o dono, no SQL Editor; sem permissão para a API)
-- =====================================================================================
-- Grava o hash salgado do código (1ª vez) ou ROTACIONA (as próximas): troca salt+hash, sobe a versão e registra a data.
-- O código anterior deixa de valer na hora. Recebe SÓ salt e hash (nunca o código). Quem gera o código e o SQL é
-- tools/gerar_codigo_equipe.py, na máquina do dono. EXECUTE só para o dono do projeto (postgres/service_role):
-- anon, authenticated e o código da equipe não conseguem chamar nem ler a tabela.
create or replace function public.equipe_definir_codigo(p_salt bytea, p_hash bytea)
returns integer
language plpgsql security definer set search_path = public, extensions as $$
declare v_versao integer;
begin
    if p_salt is null or octet_length(p_salt) not between 16 and 64 or p_hash is null or octet_length(p_hash) <> 32 then
        raise exception 'salt (16 a 64 bytes) e hash sha256 (32 bytes) são obrigatórios';
    end if;
    insert into public.equipe_codigo as e (id, salt, codigo_hash, versao, rotacionado_em)
    values (1, p_salt, p_hash, 1, now())
    on conflict (id) do update
        set salt = excluded.salt, codigo_hash = excluded.codigo_hash, versao = e.versao + 1, rotacionado_em = now()
    returning e.versao into v_versao;
    insert into public.auditoria_equipe (acao, detalhes)
    values (case when v_versao = 1 then 'criar_codigo' else 'rotacionar_codigo' end, jsonb_build_object('versao', v_versao));
    return v_versao;
end $$;
revoke all on function public.equipe_definir_codigo(bytea, bytea) from public, anon, authenticated;

-- Uso: python tools/gerar_codigo_equipe.py  -> imprime o código UMA vez e o SQL (só hash+salt) para colar aqui:
--   select public.equipe_definir_codigo(decode('<salt em hex>', 'hex'), decode('<hash em hex>', 'hex'));
-- Conferir as rotações (sem o código):  select * from public.auditoria_equipe order by id desc;

-- =====================================================================================
-- BLOCO D - APLICAR SÓ DEPOIS que todos os PCs estiverem com a versão nova do app
-- =====================================================================================
-- Fecha a escrita direta antiga: historico e ban_stats passam a aceitar apenas as RPCs.
-- drop policy if exists historico_insert_anon on public.historico;
-- revoke insert on public.historico from anon, authenticated;
-- revoke all on public.ban_stats from anon, authenticated;     -- tabela antiga do placar (fica só para consulta do Celso)

-- Importação opcional dos dados que JÁ existam na ban_stats antiga (colunas do código do Garga: data, admin_id,
-- smurfs_banidas, principais_punidas). admin_id precisa ser um GCID válido; o nome fica igual ao GCID até o admin entrar.
-- insert into public.placar_dia (dia, admin_id, admin_nome, smurfs, principais)
-- select b.data::date, b.admin_id::text, b.admin_id::text, coalesce(b.smurfs_banidas, 0), coalesce(b.principais_punidas, 0)
--   from public.ban_stats b
--  where b.admin_id::text ~ '^[0-9]{4,8}$' and b.data::date < (now() at time zone 'America/Sao_Paulo')::date
-- on conflict (dia, admin_id) do update
--    set smurfs = greatest(public.placar_dia.smurfs, excluded.smurfs),
--        principais = greatest(public.placar_dia.principais, excluded.principais);

-- Conferência (rodar depois): todas as tabelas com rls = true
-- select c.relname, c.relrowsecurity as rls from pg_class c join pg_namespace n on n.oid = c.relnamespace
--  where n.nspname = 'public' and c.relkind = 'r' order by 1;

-- Se a 0002 tiver sido aplicada por engano (ela substitui nada aqui): limpar antes, SÓ em projeto de teste:
--   drop table if exists public.equipe_membros, public.auditoria_admin cascade;  (e as funções admin_*, quem_sou_eu...)

-- Reversão da 0003 (não executar junto):
--   drop function if exists public.equipe_definir_codigo(bytea, bytea), public.equipe_validar(text, text, text),
--     public.registrar_execucoes(text, text, text, jsonb), public.registrar_eventos(text, text, text, jsonb),
--     public.ler_historico(text, integer, text, timestamptz), public.resumo_limpezas(text, date, date, text),
--     public.dia_limpo(text, date), public.placar_registrar(text, text, text, date, integer, integer),
--     public.placar_importar(text, text, text, jsonb), public.placar_ler(text, date, date, text),
--     public._autenticar(text), public._erro_identidade(text, text), public._chave_leitura(),
--     public._limite(text, integer, integer, boolean);
--   drop table public.execucoes_limpeza, public.placar_dia, public.auditoria_equipe, public.limite_uso, public.equipe_codigo;
--   alter table public.historico drop column admin_nome;
