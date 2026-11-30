-- Migration 0007: último dia limpo da equipe (Limpar Toxi, pedido B1 de 30/11/2026).
--
-- Depende da 0003 (execucoes_limpeza, _autenticar, _limite e _chave_leitura já existem). Só ACRESCENTA uma função de
-- leitura. Não cria tabela, não altera nem apaga nada. Sem credenciais neste arquivo.
-- Aplicar colando no SQL Editor do Supabase (logado na conta do dono, com 2FA), como as anteriores.
--
-- O "último dia limpo" é o dia mais recente com uma limpeza COMPLETA em qualquer PC da equipe. Devolve só o dia, quem
-- concluiu (nome do admin) e a hora da conclusão. Nada de report, jogador, número ou texto de página.

create or replace function public.ultimo_dia_limpo(p_codigo text)
returns jsonb
language plpgsql security definer set search_path = public, extensions as $$
declare v_r record;
begin
    if not public._autenticar(p_codigo) then return jsonb_build_object('ok', false, 'erro', 'acesso_negado'); end if;
    if not public._limite('leitura:' || public._chave_leitura(), 600, 3600) then
        return jsonb_build_object('ok', false, 'erro', 'limite_excedido');
    end if;
    select x.dia, x.concluida_por_nome, x.finalizada_em
      into v_r
      from public.execucoes_limpeza x
     where x.status = 'completo'
     order by x.dia desc, coalesce(x.finalizada_em, x.iniciada_em) desc
     limit 1;
    if not found then return jsonb_build_object('ok', true, 'limpo', false); end if;
    return jsonb_build_object('ok', true, 'limpo', true, 'dia', v_r.dia,
        'por', v_r.concluida_por_nome, 'quando', v_r.finalizada_em);
end $$;

revoke all on function public.ultimo_dia_limpo(text) from public;
grant execute on function public.ultimo_dia_limpo(text) to anon, authenticated;
