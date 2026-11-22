-- 0005: correção manual do placar do dia pelo próprio admin (o placar_registrar só sobe, por causa do GREATEST).
-- Rodar no SQL Editor do Supabase. Mexe só na linha do dia DO PRÓPRIO admin (GCID + nome), só hoje e ontem.
-- Toda correção fica em public.auditoria_equipe (acao 'placar_corrigir': gcid, nome, dia, de, para, diminuiu; o 'quando' é da tabela).
-- Nunca grava o código da equipe.

create or replace function public.placar_corrigir(p_codigo text, p_gcid text, p_nome text, p_dia date, p_smurfs integer, p_principais integer)
returns jsonb
language plpgsql security definer set search_path = public, extensions as $$
declare
    v_erro text;
    v_hoje date := (now() at time zone 'America/Sao_Paulo')::date;
    v_s integer; v_p integer;
    v_s0 integer; v_p0 integer; v_existia boolean;
begin
    if not public._autenticar(p_codigo) then return jsonb_build_object('ok', false, 'erro', 'acesso_negado'); end if;
    v_erro := public._erro_identidade(p_gcid, p_nome);
    if v_erro is not null then return jsonb_build_object('ok', false, 'erro', v_erro); end if;
    if not public._limite('placar:' || p_gcid, 1200, 3600) then
        return jsonb_build_object('ok', false, 'erro', 'limite_excedido');
    end if;
    if p_dia is null or p_dia < v_hoje - 1 or p_dia > v_hoje
       or p_smurfs is null or p_principais is null or p_smurfs < 0 or p_principais < 0 then
        return jsonb_build_object('ok', false, 'erro', 'formato_invalido');
    end if;
    select pd.smurfs, pd.principais into v_s0, v_p0 from public.placar_dia pd where pd.dia = p_dia and pd.admin_id = p_gcid for update;
    v_existia := found;
    insert into public.placar_dia as pd (dia, admin_id, admin_nome, smurfs, principais)
    values (p_dia, p_gcid, btrim(p_nome), p_smurfs, p_principais)
    on conflict (dia, admin_id) do update
        set smurfs = excluded.smurfs,
            principais = excluded.principais,
            admin_nome = excluded.admin_nome,
            atualizado_em = now()
    returning pd.smurfs, pd.principais into v_s, v_p;
    insert into public.auditoria_equipe (acao, detalhes)
    values ('placar_corrigir', jsonb_build_object(
        'gcid', p_gcid, 'nome', btrim(p_nome), 'dia', p_dia,
        'de', case when v_existia then jsonb_build_object('smurfs', v_s0, 'principais', v_p0) else null end,
        'para', jsonb_build_object('smurfs', v_s, 'principais', v_p),
        'diminuiu', v_existia and (v_s < v_s0 or v_p < v_p0)));
    return jsonb_build_object('ok', true, 'smurfs', v_s, 'principais', v_p);
exception when check_violation or numeric_value_out_of_range then
    return jsonb_build_object('ok', false, 'erro', 'formato_invalido');
end $$;

revoke all on function public.placar_corrigir(text, text, text, date, integer, integer) from public;
grant execute on function public.placar_corrigir(text, text, text, date, integer, integer) to anon, authenticated;
