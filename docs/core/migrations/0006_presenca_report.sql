-- Migration 0006: presença por report ("outro admin está neste report agora")
--
-- Depende da 0003 (já aplicada). Só ACRESCENTA: uma tabela fechada e duas funções que exigem o código da equipe.
-- Não altera nem apaga nada que já existe. Sem credenciais neste arquivo.
-- Aplicar colando no SQL Editor do Supabase (logado na conta do dono, com 2FA), como a 0003.
--
-- É só um AVISO na tela: não trava, não autoriza e não prova que o report está livre. Guarda o mínimo: número do report,
-- admin informado no app (GCID e nome) e a hora DO SERVIDOR da última batida. Nada de Steam, nick de jogador ou IP.
-- Sem batida por 150 s, a presença vence. O mesmo modelo da 0003: tabela com RLS e sem GRANT.

create table if not exists public.presenca_report (
    report_id   text        not null check (report_id ~ '^[0-9]{1,12}$'),
    gcid        text        not null check (gcid ~ '^[0-9]{4,8}$'),
    nome        text        not null check (char_length(nome) between 1 and 80),
    visto_em    timestamptz not null default now(),
    primary key (report_id, gcid)
);
create index if not exists presenca_report_visto_idx on public.presenca_report (visto_em);
alter table public.presenca_report enable row level security;
revoke all on public.presenca_report from public, anon, authenticated;

-- Marca "estou neste report" e devolve quem MAIS está. Uma chamada só, para dois PCs que abrem juntos se verem na
-- batida seguinte. A hora é sempre a do servidor: o app não manda horário.
create or replace function public.presenca_bater(p_codigo text, p_gcid text, p_nome text, p_report text)
returns jsonb
language plpgsql security definer set search_path = public, extensions as $$
declare
    c_validade  constant interval := interval '150 seconds';
    c_max_admin constant integer := 5;          -- reports abertos ao mesmo tempo por admin
    v_erro text;
    v_outros jsonb;
begin
    if not public._autenticar(p_codigo) then return jsonb_build_object('ok', false, 'erro', 'acesso_negado'); end if;
    v_erro := public._erro_identidade(p_gcid, p_nome);
    if v_erro is not null then return jsonb_build_object('ok', false, 'erro', v_erro); end if;
    if p_report is null or p_report !~ '^[0-9]{1,12}$' then
        return jsonb_build_object('ok', false, 'erro', 'report_invalido');
    end if;
    if not public._limite('presenca:' || p_gcid, 900, 3600)
       or not public._limite('presenca:total', 9000, 3600) then      -- o GCID é informado: limite da equipe toda
        return jsonb_build_object('ok', false, 'erro', 'limite_excedido');
    end if;

    delete from public.presenca_report where visto_em < now() - c_validade;
    insert into public.presenca_report as p (report_id, gcid, nome, visto_em)
    values (p_report, p_gcid, btrim(p_nome), now())
    on conflict (report_id, gcid) do update set nome = excluded.nome, visto_em = now();
    delete from public.presenca_report
     where gcid = p_gcid
       and report_id not in (select r.report_id from public.presenca_report r
                              where r.gcid = p_gcid
                              order by (r.report_id = p_report) desc, r.visto_em desc, r.report_id
                              limit c_max_admin);

    select coalesce(jsonb_agg(jsonb_build_object('nome', t.nome, 'ha_segundos', t.ha) order by t.ha, t.nome), '[]'::jsonb)
      into v_outros
      from (select r.nome, greatest(0, floor(extract(epoch from now() - r.visto_em)))::integer as ha
              from public.presenca_report r
             where r.report_id = p_report and r.gcid <> p_gcid and r.visto_em >= now() - c_validade
             limit 20) t;
    return jsonb_build_object('ok', true, 'outros', v_outros);
end $$;

-- Fechou o report: apaga só a própria presença. Se a chamada não chegar, a validade limpa.
create or replace function public.presenca_sair(p_codigo text, p_gcid text, p_nome text, p_report text)
returns jsonb
language plpgsql security definer set search_path = public, extensions as $$
declare v_erro text;
begin
    if not public._autenticar(p_codigo) then return jsonb_build_object('ok', false, 'erro', 'acesso_negado'); end if;
    v_erro := public._erro_identidade(p_gcid, p_nome);
    if v_erro is not null then return jsonb_build_object('ok', false, 'erro', v_erro); end if;
    if not public._limite('presenca_sair:' || p_gcid, 900, 3600) then
        return jsonb_build_object('ok', false, 'erro', 'limite_excedido');
    end if;
    delete from public.presenca_report where report_id = p_report and gcid = p_gcid;
    return jsonb_build_object('ok', true);
end $$;

revoke all on function public.presenca_bater(text, text, text, text), public.presenca_sair(text, text, text, text)
    from public;
grant execute on function public.presenca_bater(text, text, text, text), public.presenca_sair(text, text, text, text)
    to anon, authenticated;
