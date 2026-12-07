-- Migration 0008: login com a conta Google da GC, dono e permissões por pessoa.
--
-- NÃO APLICADA. Aplicar primeiro em um projeto de TESTE (passo a passo em docs/core/login_0008.md).
-- Não bloqueia nada: o código da equipe continua valendo. O bloqueio é a 0009, só quando o release sair.
-- Nenhum e-mail neste arquivo: o do dono e os dos membros entram só no banco.

create table if not exists public.membros (
    email        text        primary key check (email = lower(email) and email like '%@gamersclub.com.br'),
    user_id      uuid        unique,                      -- gravado no 1º login; outro uid com o mesmo e-mail é recusado
    principal    boolean     not null default false,      -- o dono (um só): só ele liga e desliga o poder de dono
    dono         boolean     not null default false,
    ativo        boolean     not null default true,
    convidado_em timestamptz not null default now(),
    ultimo_login timestamptz,                             -- vazio = ainda não entrou
    check (not principal or (dono and ativo))             -- o principal nunca é desativado nem perde o poder
);
create unique index if not exists membros_um_principal on public.membros (principal) where principal;

create table if not exists public.permissoes (
    email  text not null references public.membros (email),
    funcao text not null check (funcao in ('limpar_toxi', 'punir', 'devolver_rp', 'replay_gc', 'report_jogo', 'emac')),
    primary key (email, funcao)                           -- sem linha = negado
);

create table if not exists public.auditoria_acesso (
    id     bigint generated always as identity primary key,
    quando timestamptz not null default now(),
    quem   text not null,
    acao   text not null,
    alvo   text not null
);

alter table public.membros enable row level security;
alter table public.permissoes enable row level security;
alter table public.auditoria_acesso enable row level security;
revoke all on public.membros, public.permissoes, public.auditoria_acesso from public, anon, authenticated;

-- E-mail de quem está chamando, conferido no servidor (nunca por user_metadata). NULL = não vale.
create or replace function public._email_do_login()
returns text
language sql stable security definer set search_path = public as $$
    select lower(u.email) from auth.users u
     where u.id = auth.uid()
       and u.email_confirmed_at is not null
       and u.raw_app_meta_data ->> 'provider' = 'google'
       and lower(u.email) like '%@gamersclub.com.br'
$$;

-- O membro ativo que está chamando (e-mail E user_id batem).
create or replace function public._membro()
returns public.membros
language sql stable security definer set search_path = public as $$
    select m.* from public.membros m
     where m.ativo and m.email = public._email_do_login() and m.user_id = auth.uid()
$$;

create or replace function public._tem(p_funcao text)
returns boolean
language sql stable security definer set search_path = public as $$
    select exists (select 1 from public.permissoes p where p.email = (public._membro()).email and p.funcao = p_funcao)
$$;

-- Recusa antes de criar o usuário quem não é do domínio (ligar em Authentication > Hooks > Before User Created).
create or replace function public.hook_antes_de_criar_usuario(event jsonb)
returns jsonb
language plpgsql security definer set search_path = public as $$
begin
    if lower(coalesce(event -> 'user' ->> 'email', '')) like '%@gamersclub.com.br'
       and event -> 'user' -> 'app_metadata' ->> 'provider' = 'google' then
        return '{}'::jsonb;
    end if;
    return jsonb_build_object('error', jsonb_build_object('http_code', 403, 'message', 'Use a conta Google da GC.'));
end $$;

create or replace function public.meu_acesso()
returns jsonb
language plpgsql security definer set search_path = public as $$
declare v_email text := public._email_do_login(); v public.membros;
begin
    if v_email is null then return jsonb_build_object('ok', false, 'erro', 'acesso_negado'); end if;
    select * into v from public.membros where email = v_email for update;
    if not found or not v.ativo or (v.user_id is not null and v.user_id <> auth.uid()) then
        return jsonb_build_object('ok', false, 'erro', 'acesso_negado');
    end if;
    update public.membros set user_id = auth.uid(), ultimo_login = now() where email = v_email;
    return jsonb_build_object('ok', true, 'email', v_email, 'dono', v.dono, 'principal', v.principal,
        'funcoes', coalesce((select jsonb_agg(funcao order by funcao) from public.permissoes where email = v_email), '[]'::jsonb));
end $$;

create or replace function public.membros_listar()
returns jsonb
language plpgsql security definer set search_path = public as $$
begin
    if not coalesce((public._membro()).dono, false) then return jsonb_build_object('ok', false, 'erro', 'so_o_dono'); end if;
    return jsonb_build_object('ok', true, 'membros', coalesce((
        select jsonb_agg(jsonb_build_object('email', m.email, 'dono', m.dono, 'principal', m.principal, 'ativo', m.ativo,
                   'entrou', m.ultimo_login is not null, 'ultimo_login', m.ultimo_login,
                   'funcoes', coalesce((select jsonb_agg(p.funcao order by p.funcao) from public.permissoes p where p.email = m.email), '[]'::jsonb))
                 order by m.email)
          from public.membros m), '[]'::jsonb));
end $$;

-- Quem pode mexer em `p_alvo`: um dono; se o alvo é dono, só o principal.
create or replace function public._pode_mexer(p_alvo text)
returns text
language plpgsql security definer set search_path = public as $$
declare v_eu public.membros := public._membro(); v_dono boolean;
begin
    if not coalesce(v_eu.dono, false) then return 'so_o_dono'; end if;
    select dono into v_dono from public.membros where email = p_alvo;
    if coalesce(v_dono, false) and not v_eu.principal then return 'so_o_principal'; end if;
    return null;
end $$;

create or replace function public.membro_definir(p_email text, p_ativo boolean)
returns jsonb
language plpgsql security definer set search_path = public as $$
declare v_email text := lower(btrim(coalesce(p_email, ''))); v_erro text;
begin
    perform pg_advisory_xact_lock(hashtext('membros'));
    v_erro := public._pode_mexer(v_email);
    if v_erro is not null then return jsonb_build_object('ok', false, 'erro', v_erro); end if;
    if v_email !~ '^[a-z0-9._%+-]+@gamersclub\.com\.br$' then return jsonb_build_object('ok', false, 'erro', 'email_invalido'); end if;
    if not p_ativo and exists (select 1 from public.membros where email = v_email and principal) then
        return jsonb_build_object('ok', false, 'erro', 'principal_protegido');
    end if;
    insert into public.membros (email, ativo) values (v_email, p_ativo)
    on conflict (email) do update set ativo = excluded.ativo;
    if not p_ativo then                       -- desativar tira permissões e poder; não apaga a pessoa nem a auditoria
        delete from public.permissoes where email = v_email;
        update public.membros set dono = false where email = v_email;
    end if;
    insert into public.auditoria_acesso (quem, acao, alvo)
    values ((public._membro()).email, case when p_ativo then 'ativar' else 'remover' end, v_email);
    return jsonb_build_object('ok', true);
end $$;

create or replace function public.permissao_definir(p_email text, p_funcao text, p_ligada boolean)
returns jsonb
language plpgsql security definer set search_path = public as $$
declare v_email text := lower(btrim(coalesce(p_email, ''))); v_erro text;
begin
    perform pg_advisory_xact_lock(hashtext('membros'));      -- o limite de 3 vale mesmo com cliques simultâneos
    v_erro := public._pode_mexer(v_email);
    if v_erro is not null then return jsonb_build_object('ok', false, 'erro', v_erro); end if;
    if not exists (select 1 from public.membros where email = v_email and ativo) then
        return jsonb_build_object('ok', false, 'erro', 'membro_inexistente');
    end if;
    if p_funcao not in ('limpar_toxi', 'punir', 'devolver_rp', 'replay_gc', 'report_jogo', 'emac') then
        return jsonb_build_object('ok', false, 'erro', 'funcao_invalida');
    end if;
    if p_ligada then
        if p_funcao in ('replay_gc', 'report_jogo')
           and (select count(*) from public.permissoes where funcao = p_funcao and email <> v_email) >= 3 then
            return jsonb_build_object('ok', false, 'erro', 'limite_de_tres');
        end if;
        insert into public.permissoes (email, funcao) values (v_email, p_funcao) on conflict do nothing;
    else
        delete from public.permissoes where email = v_email and funcao = p_funcao;
    end if;
    insert into public.auditoria_acesso (quem, acao, alvo)
    values ((public._membro()).email, case when p_ligada then 'ligar ' else 'desligar ' end || p_funcao, v_email);
    return jsonb_build_object('ok', true);
end $$;

create or replace function public.dono_definir(p_email text, p_ligado boolean)
returns jsonb
language plpgsql security definer set search_path = public as $$
declare v_email text := lower(btrim(coalesce(p_email, '')));
begin
    perform pg_advisory_xact_lock(hashtext('membros'));
    if not coalesce((public._membro()).principal, false) then return jsonb_build_object('ok', false, 'erro', 'so_o_principal'); end if;
    if exists (select 1 from public.membros where email = v_email and principal) then
        return jsonb_build_object('ok', false, 'erro', 'principal_protegido');
    end if;
    update public.membros set dono = p_ligado where email = v_email and ativo;
    if not found then return jsonb_build_object('ok', false, 'erro', 'membro_inexistente'); end if;
    insert into public.auditoria_acesso (quem, acao, alvo)
    values ((public._membro()).email, case when p_ligado then 'dar poder de dono' else 'tirar poder de dono' end, v_email);
    return jsonb_build_object('ok', true);
end $$;

revoke all on function public._email_do_login(), public._membro(), public._tem(text), public._pode_mexer(text),
    public.hook_antes_de_criar_usuario(jsonb), public.meu_acesso(), public.membros_listar(),
    public.membro_definir(text, boolean), public.permissao_definir(text, text, boolean), public.dono_definir(text, boolean)
    from public, anon, authenticated;
grant execute on function public.meu_acesso(), public.membros_listar(), public.membro_definir(text, boolean),
    public.permissao_definir(text, text, boolean), public.dono_definir(text, boolean) to authenticated;
grant execute on function public.hook_antes_de_criar_usuario(jsonb) to supabase_auth_admin;
