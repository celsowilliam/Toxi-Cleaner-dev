-- Migration 0009: LIGA O BLOQUEIO. NÃO APLICAR antes de o release com login estar publicado e todos terem entrado.
--
-- NÃO APLICADA. Depois dela, só o código da equipe não abre mais nada: os programas antigos deixam de ler e gravar.
-- Todas as funções de dados (0003 a 0007) passam por _autenticar: a regra muda num lugar só.
-- Volta: reaplicar o `create or replace function public._autenticar` da 0003 e o GRANT para anon.

create or replace function public._autenticar(p_codigo text)
returns boolean
language plpgsql security definer set search_path = public, extensions as $$
declare
    c_max_ip      constant integer := 30;      -- os mesmos limites de tentativa errada da 0003
    c_max_total   constant integer := 300;
    v_hdr  json := coalesce(nullif(current_setting('request.headers', true), '')::json, '{}'::json);
    v_ip   text := coalesce(nullif(v_hdr ->> 'cf-connecting-ip', ''),
                            nullif(trim(regexp_replace(coalesce(v_hdr ->> 'x-forwarded-for', ''), '^.*,', '')), ''),
                            'desconhecido');
    v_funcao text := regexp_replace(coalesce(current_setting('request.path', true), ''), '^.*/', '');
    v_precisa text;
begin
    -- o código continua sendo exigido (segunda chave); quem decide é a pessoa logada
    if not public._limite('falha:ip:' || v_ip, c_max_ip, 3600, false)
       or not public._limite('falha:total', c_max_total, 3600, false) then
        return false;
    end if;
    if not exists (select 1 from public.equipe_codigo e
                    where e.codigo_hash = digest(e.salt || convert_to(coalesce(p_codigo, ''), 'UTF8'), 'sha256')) then
        perform public._limite('falha:ip:' || v_ip, c_max_ip, 3600, true);
        perform public._limite('falha:total', c_max_total, 3600, true);
        return false;
    end if;
    if (public._membro()).email is null then
        return false;
    end if;
    v_precisa := case
        when v_funcao in ('equipe_validar', 'presenca_bater', 'presenca_sair') then ''
        when v_funcao in ('registrar_execucoes', 'dia_limpo', 'ultimo_dia_limpo', 'resumo_limpezas', 'registrar_reports', 'ler_reports') then 'limpar_toxi'
        when v_funcao in ('placar_registrar', 'placar_importar', 'placar_ler', 'placar_corrigir') then 'punir'
        when v_funcao in ('registrar_eventos', 'ler_historico', 'registrar_conclusoes', 'ler_conclusoes') then 'limpar_toxi|punir'
        else null                                   -- função desconhecida: negado
    end;
    if v_precisa is null then return false; end if;
    return v_precisa = '' or exists (select 1 from unnest(string_to_array(v_precisa, '|')) f where public._tem(f));
end $$;
revoke all on function public._autenticar(text) from public, anon, authenticated;

-- ninguém sem login chama função de dados
revoke execute on function public.equipe_validar(text, text, text), public.registrar_execucoes(text, text, text, jsonb),
    public.registrar_eventos(text, text, text, jsonb), public.ler_historico(text, integer, text, timestamptz),
    public.resumo_limpezas(text, date, date, text), public.dia_limpo(text, date),
    public.placar_registrar(text, text, text, date, integer, integer), public.placar_importar(text, text, text, jsonb),
    public.placar_ler(text, date, date, text), public.registrar_reports(text, text, text, jsonb),
    public.ler_reports(text, date, date), public.placar_corrigir(text, text, text, date, integer, integer),
    public.presenca_bater(text, text, text, text), public.presenca_sair(text, text, text, text),
    public.ultimo_dia_limpo(text)
    from anon;
do $$
begin
    if to_regprocedure('public.ler_conclusoes(text, integer)') is not null then          -- 0010
        revoke execute on function public.registrar_conclusoes(text, text, text, jsonb),
            public.ler_conclusoes(text, integer) from anon;
    end if;
    if to_regclass('public.conclusoes_report') is not null then
        revoke all on public.conclusoes_report from public, anon, authenticated;
    end if;
end $$;

-- o INSERT direto antigo (sem código) também fecha
revoke insert on public.historico from public, anon, authenticated;

-- Autor de verdade: o e-mail de quem está logado, gravado pelo banco em cada linha (o app não escolhe). GCID e nome
-- enviados pelo app continuam só como rótulo.
create or replace function public._marcar_autor()
returns trigger
language plpgsql security definer set search_path = public as $$
begin
    new.autor_email := (public._membro()).email;
    return new;
end $$;
revoke all on function public._marcar_autor() from public, anon, authenticated;

do $$
declare t text;
begin
    foreach t in array array['historico', 'execucoes_limpeza', 'placar_dia', 'auditoria_equipe', 'reports_limpos', 'presenca_report'] loop
        execute format('alter table public.%I add column if not exists autor_email text', t);
        execute format('drop trigger if exists marcar_autor on public.%I', t);
        execute format('create trigger marcar_autor before insert or update on public.%I for each row execute function public._marcar_autor()', t);
    end loop;
end $$;
