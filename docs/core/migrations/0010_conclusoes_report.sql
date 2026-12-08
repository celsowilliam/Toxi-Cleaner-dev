-- Migration 0010: conclusão de cada report respondido, compartilhada pela equipe (check verde em todos os PCs)
--
-- Se a 0009 já estiver aplicada neste projeto, rode a 0009 DE NOVO depois desta (senão as duas funções negam).
-- Depende da 0003 (já aplicada). Só ACRESCENTA: uma tabela fechada e duas funções que exigem o código da equipe.
-- Não altera nem apaga nada que já existe. Sem credenciais neste arquivo.
-- Aplicar colando no SQL Editor do Supabase (logado na conta do dono, com 2FA), como as anteriores.
--
-- Guarda o MÍNIMO: número do report, resultado, punição por letra (A..F, sem dizer quem é), quem concluiu (o admin
-- informado no app) e quando. Nada de nome, ID ou Steam de jogador, descrição ou prova. Tabela com RLS e sem GRANT.

create table if not exists public.conclusoes_report (
    report_id          text        primary key check (report_id ~ '^[0-9]{1,12}$'),
    resultado          text        not null check (char_length(resultado) between 1 and 60),
    punicao            text        not null default ''
                                   check (punicao ~ '^([A-F]: (C[1-5]|Ban|Alerta)(; )?){0,6}$'),
    concluido_em       timestamptz not null,
    concluido_por      text        not null check (concluido_por ~ '^[0-9]{4,8}$'),
    concluido_por_nome text        not null check (char_length(concluido_por_nome) between 1 and 80),
    recebido_em        timestamptz not null default now()
);
create index if not exists conclusoes_report_em_idx on public.conclusoes_report (concluido_em desc);
alter table public.conclusoes_report enable row level security;
revoke all on public.conclusoes_report from public, anon, authenticated;

-- Reenviar é seguro: o mesmo report só muda com uma conclusão MAIS NOVA.
create or replace function public.registrar_conclusoes(p_codigo text, p_gcid text, p_nome text, p_itens jsonb)
returns jsonb
language plpgsql security definer set search_path = public, extensions as $$
declare
    v_erro text;
    v_r jsonb;
begin
    if not public._autenticar(p_codigo) then return jsonb_build_object('ok', false, 'erro', 'acesso_negado'); end if;
    v_erro := public._erro_identidade(p_gcid, p_nome);
    if v_erro is not null then return jsonb_build_object('ok', false, 'erro', v_erro); end if;
    if not public._limite('conclusoes:' || p_gcid, 600, 3600)
       or not public._limite('conclusoes:total', 3000, 3600) then
        return jsonb_build_object('ok', false, 'erro', 'limite_excedido');
    end if;
    if coalesce(jsonb_typeof(p_itens), '') <> 'array' or jsonb_array_length(p_itens) > 200 then
        return jsonb_build_object('ok', false, 'erro', 'lote_invalido');
    end if;
    for v_r in select * from jsonb_array_elements(p_itens) loop
        if (v_r ->> 'concluido_em')::timestamptz > now() + interval '10 minutes' then
            return jsonb_build_object('ok', false, 'erro', 'concluido_em_invalido');
        end if;
        insert into public.conclusoes_report as x
               (report_id, resultado, punicao, concluido_em, concluido_por, concluido_por_nome)
        values (v_r ->> 'report_id', v_r ->> 'resultado', coalesce(v_r ->> 'punicao', ''),
                (v_r ->> 'concluido_em')::timestamptz, p_gcid, btrim(p_nome))
        on conflict (report_id) do update
            set resultado = excluded.resultado, punicao = excluded.punicao, concluido_em = excluded.concluido_em,
                concluido_por = excluded.concluido_por, concluido_por_nome = excluded.concluido_por_nome,
                recebido_em = now()
          where excluded.concluido_em > x.concluido_em;
    end loop;
    return jsonb_build_object('ok', true);
exception when invalid_text_representation or datetime_field_overflow or invalid_datetime_format
          or not_null_violation or check_violation then
    return jsonb_build_object('ok', false, 'erro', 'formato_invalido');
end $$;

create or replace function public.ler_conclusoes(p_codigo text, p_dias integer)
returns jsonb
language plpgsql security definer set search_path = public, extensions as $$
declare v_linhas jsonb;
begin
    if not public._autenticar(p_codigo) then return jsonb_build_object('ok', false, 'erro', 'acesso_negado'); end if;
    if not public._limite('leitura_conclusoes:' || public._chave_leitura(), 3000, 3600) then
        return jsonb_build_object('ok', false, 'erro', 'limite_excedido');
    end if;
    select coalesce(jsonb_agg(jsonb_build_object('report_id', t.report_id, 'resultado', t.resultado,
               'punicao', t.punicao, 'por', t.concluido_por_nome,
               'quando', floor(extract(epoch from t.concluido_em)))), '[]'::jsonb)
      into v_linhas
      from (select * from public.conclusoes_report
             where concluido_em >= now() - make_interval(days => least(greatest(coalesce(p_dias, 0), 1), 120))
             order by concluido_em desc
             limit 5000) t;
    return jsonb_build_object('ok', true, 'linhas', v_linhas);
end $$;

revoke all on function public.registrar_conclusoes(text, text, text, jsonb), public.ler_conclusoes(text, integer)
    from public;
grant execute on function public.registrar_conclusoes(text, text, text, jsonb), public.ler_conclusoes(text, integer)
    to anon, authenticated;
