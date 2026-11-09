-- Migration 0004: reports limpos compartilhados pela equipe (Histórico > Limpezas por dia)
--
-- Depende da 0003 (já aplicada). Só ACRESCENTA: uma tabela fechada e duas funções que exigem o código da equipe.
-- Não altera nem apaga nada que já existe. Sem credenciais neste arquivo.
-- Aplicar colando no SQL Editor do Supabase (logado na conta do dono, com 2FA), como a 0003.
--
-- Guarda o MÍNIMO de cada report limpo: número, dia reportado, grupo, resultado, motivo curto, o original (se for
-- duplicado) e quem limpou (o admin informado no app). Nada de descrição, provas, texto da página, e-mail,
-- reportante ou jogadores. Mesmo modelo da 0003: tabela com RLS e sem GRANT; só as funções abaixo a acessam.

create table if not exists public.reports_limpos (
    report_id       text        primary key check (report_id ~ '^[0-9]{1,12}$'),
    dia             date        not null,
    grupo           text        not null check (grupo in ('aprovados', 'smurf', 'sem_prova', 'hack', 'link',
                                                          'duplicado', 'revisao', 'outros')),
    resultado       text        not null default '' check (char_length(resultado) <= 60),
    motivo          text        not null default '' check (char_length(motivo) <= 200),
    duplicado_de    text        not null default '' check (duplicado_de ~ '^[0-9]{0,12}$'),
    limpo_em        timestamptz not null,
    limpo_por       text        not null check (limpo_por ~ '^[0-9]{4,8}$'),
    limpo_por_nome  text        not null check (char_length(limpo_por_nome) between 1 and 80),
    recebido_em     timestamptz not null default now()
);
create index if not exists reports_limpos_dia_idx on public.reports_limpos (dia desc);
alter table public.reports_limpos enable row level security;
revoke all on public.reports_limpos from public, anon, authenticated;

-- Grava (ou atualiza) os reports limpos neste PC. Reenviar é seguro: o mesmo report só muda se a limpeza for MAIS NOVA
-- (um report limpo de novo em outro PC fica com o resultado mais recente). Quem limpou é o admin informado no app.
create or replace function public.registrar_reports(p_codigo text, p_gcid text, p_nome text, p_reports jsonb)
returns jsonb
language plpgsql security definer set search_path = public, extensions as $$
declare
    v_erro text;
    v_nome text := btrim(p_nome);
    v_r jsonb;
    v_hoje date := (now() at time zone 'America/Sao_Paulo')::date;
    v_dia date;
    v_aceitas integer := 0;
begin
    if not public._autenticar(p_codigo) then return jsonb_build_object('ok', false, 'erro', 'acesso_negado'); end if;
    v_erro := public._erro_identidade(p_gcid, p_nome);
    if v_erro is not null then return jsonb_build_object('ok', false, 'erro', v_erro); end if;
    if not public._limite('escrita_reports:' || p_gcid, 600, 3600)
       or not public._limite('escrita_reports:total', 3000, 3600) then      -- o GCID é informado: limite da equipe toda
        return jsonb_build_object('ok', false, 'erro', 'limite_excedido');
    end if;
    if coalesce(jsonb_typeof(p_reports), '') <> 'array' or jsonb_array_length(p_reports) > 200 then
        return jsonb_build_object('ok', false, 'erro', 'lote_invalido');
    end if;

    -- confere o lote inteiro antes de gravar: um item ruim não deixa metade do lote gravada
    for v_r in select * from jsonb_array_elements(p_reports) loop
        v_dia := (v_r ->> 'dia')::date;
        if v_dia is null or v_dia < v_hoje - 120 or v_dia > v_hoje + 1 then
            return jsonb_build_object('ok', false, 'erro', 'dia_invalido');
        end if;
        if (v_r ->> 'limpo_em')::timestamptz > now() + interval '10 minutes' then   -- data no futuro travaria a linha
            return jsonb_build_object('ok', false, 'erro', 'limpo_em_invalido');
        end if;
    end loop;

    for v_r in select * from jsonb_array_elements(p_reports) loop
        v_dia := (v_r ->> 'dia')::date;
        insert into public.reports_limpos as x
               (report_id, dia, grupo, resultado, motivo, duplicado_de, limpo_em, limpo_por, limpo_por_nome)
        values (v_r ->> 'report_id', v_dia, v_r ->> 'grupo',
                coalesce(v_r ->> 'resultado', ''), coalesce(v_r ->> 'motivo', ''), coalesce(v_r ->> 'duplicado_de', ''),
                (v_r ->> 'limpo_em')::timestamptz, p_gcid, v_nome)
        on conflict (report_id) do update
            set dia = excluded.dia, grupo = excluded.grupo, resultado = excluded.resultado, motivo = excluded.motivo,
                duplicado_de = excluded.duplicado_de, limpo_em = excluded.limpo_em,
                limpo_por = excluded.limpo_por, limpo_por_nome = excluded.limpo_por_nome, recebido_em = now()
          where excluded.limpo_em > x.limpo_em;
        v_aceitas := v_aceitas + 1;
    end loop;
    return jsonb_build_object('ok', true, 'recebidas', v_aceitas);
exception when invalid_text_representation or datetime_field_overflow or invalid_datetime_format
          or not_null_violation or check_violation then
    return jsonb_build_object('ok', false, 'erro', 'formato_invalido');
end $$;

-- Lê os reports limpos pela equipe num período de dias reportados (no máximo 92 dias).
create or replace function public.ler_reports(p_codigo text, p_desde date, p_ate date)
returns jsonb
language plpgsql security definer set search_path = public, extensions as $$
declare v_linhas jsonb;
begin
    if not public._autenticar(p_codigo) then return jsonb_build_object('ok', false, 'erro', 'acesso_negado'); end if;
    if not public._limite('leitura_reports:' || public._chave_leitura(), 3000, 3600) then
        return jsonb_build_object('ok', false, 'erro', 'limite_excedido');
    end if;
    if p_desde is null or p_ate is null or p_ate < p_desde or p_ate - p_desde > 92 then
        return jsonb_build_object('ok', false, 'erro', 'periodo_invalido');
    end if;
    select coalesce(jsonb_agg(to_jsonb(t) order by t.dia desc, t.report_id), '[]'::jsonb) into v_linhas
      from (select r.report_id, r.dia, r.grupo, r.resultado, r.motivo, r.duplicado_de, r.limpo_em,
                   r.limpo_por, r.limpo_por_nome
              from public.reports_limpos r
             where r.dia between p_desde and p_ate
             order by r.dia desc, r.report_id
             limit 5000) t;
    return jsonb_build_object('ok', true, 'linhas', v_linhas);
end $$;

revoke all on function public.registrar_reports(text, text, text, jsonb), public.ler_reports(text, date, date) from public;
grant execute on function public.registrar_reports(text, text, text, jsonb), public.ler_reports(text, date, date)
    to anon, authenticated;
