-- Migration 0001: tabela compartilhada de historico (Garga Intel + ToxiCleaner)
--
-- NAO APLICADA. Revisar e aplicar manualmente no Supabase (SQL editor) quando
-- o Celso aprovar. Nao contem credenciais.
--
-- Cada linha corresponde a toxigarga_core.history.Registro.para_linha_nuvem():
-- id, modulo, tipo, admin_id, alvo, payload, criado_em, app_versao.
-- O campo "enviado" existe so no armazenamento local e nao vai para a nuvem.

create table if not exists public.historico (
    id          uuid primary key,
    modulo      text        not null check (modulo in ('garga', 'toxi')),
    tipo        text        not null check (char_length(tipo) between 1 and 80),
    admin_id    text        not null default '' check (char_length(admin_id) <= 40),
    alvo        text        not null default '' check (char_length(alvo) <= 200),
    payload     jsonb       not null default '{}'::jsonb
                            check (octet_length(payload::text) <= 20000),
    criado_em   timestamptz not null,
    app_versao  text        not null default '' check (char_length(app_versao) <= 40),
    recebido_em timestamptz not null default now()
);

create index if not exists historico_criado_em_idx on public.historico (criado_em desc);
create index if not exists historico_modulo_tipo_idx on public.historico (modulo, tipo, criado_em desc);
create index if not exists historico_admin_idx on public.historico (admin_id, criado_em desc);

-- RLS ligada: sem politica explicita, ninguem (nem anon) le ou grava.
alter table public.historico enable row level security;

-- Privilegios minimos para a chave anon: so inserir e ler. Sem UPDATE/DELETE.
revoke all on public.historico from anon, authenticated;
grant select, insert on public.historico to anon, authenticated;

-- Politica explicita de INSERT (o cliente envia com on_conflict=id e
-- ignore-duplicates, que so exige INSERT; reenviar o mesmo id e seguro).
drop policy if exists historico_insert_anon on public.historico;
create policy historico_insert_anon on public.historico
    for insert to anon, authenticated
    with check (modulo in ('garga', 'toxi'));

-- Politica explicita de SELECT. ATENCAO: com a chave anon embutida no cliente,
-- qualquer instalacao le o historico do setor inteiro (necessario para o
-- dashboard). Se o Supabase Auth for adotado (decisao D3), troque por uma
-- politica "to authenticated" e/ou filtrada por admin_id/perfil.
drop policy if exists historico_select_anon on public.historico;
create policy historico_select_anon on public.historico
    for select to anon, authenticated
    using (true);

-- Reversao (nao executar junto):
--   drop table public.historico;
