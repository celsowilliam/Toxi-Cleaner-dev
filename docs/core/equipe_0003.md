# Equipe: código único + admin (GCID e nome) — migration 0003

Substitui o desenho da 0002 (código pessoal e `DISPOSITIVO_ID`). **A 0002 nunca foi aplicada: não aplique.**
Arquivo: `docs/core/migrations/0003_equipe_codigo_unico.sql`. **Não aplicada em nenhum Supabase.**

## Como funciona

| Item | Regra |
|---|---|
| Código | UM por equipe, legível: 4 blocos de 5 caracteres sem 0/O/1/I (100 bits). Nasce na máquina do dono (`tools/gerar_codigo_equipe.py`). No banco fica só `sha256(salt || código)` + o salt; o código nunca é guardado nem gerado pelo banco. |
| Quem muda o código | Só o dono, colando no SQL Editor do Supabase (conta dele, com 2FA) o SQL da ferramenta: `select public.equipe_definir_codigo(salt, hash)`. A função não tem permissão para `anon`/`authenticated`/código da equipe e não existe rotação no app. Ao rotacionar, o código antigo para de valer na hora. Passo a passo: `docs/ROTACAO_CODIGO.md`. |
| Quem fez cada coisa | O **admin** (GCID de 4 a 8 dígitos + nome), informado uma vez no app. É só um **rótulo autodeclarado**: nunca concede permissão. O servidor valida o formato e grava ESSE admin; o `admin_id` que vier dentro de um evento é ignorado. |
| PC / dispositivo | Não é registrado em lugar nenhum (nem coluna, nem parâmetro). |
| Tabelas | Todas fechadas (RLS ligada, sem policy, sem GRANT). Só as RPCs (`SECURITY DEFINER`) acessam, e todas exigem o código. `historico` perde o SELECT para `anon`. |
| Tentativas erradas | 30/h por IP (`cf-connecting-ip`, senão o último `x-forwarded-for`) e 300/h no projeto inteiro (constantes no topo de `_autenticar`). |
| Leitura do histórico | `ler_historico(código, limite, módulo, desde)` (até 1000 linhas). É o que a tela Histórico > Equipe usa. |

RPCs: `equipe_validar`, `registrar_eventos`, `registrar_execucoes`, `ler_historico`, `resumo_limpezas`, `dia_limpo`,
`placar_registrar`, `placar_importar`, `placar_ler`.

## No app (o que o staff faz)

1. Instala o `.exe`.
2. Na primeira abertura aparece "Conectar à equipe": cola a string de pareamento (a mesma para todos), informa o GCID e o
   nome. Se clicar em "Agora não", faz depois em **Configurações > Equipe**.
3. Só isso. O código vai para o cofre DPAPI do PC (depois de o servidor validar); não fica no `.exe`, no repositório,
   em log ou em mensagem de erro. Se o dono rotacionar o código, o app mostra "o servidor não aceitou o código da equipe"
   e o admin cola a string nova (os registros pendentes ficam na fila local e seguem depois).

Sem conexão o app funciona como antes (fila local; envio antigo pelo `.env` só se existir).

## Limitações assumidas

- Código compartilhado = quem o tem pode se passar por outro admin (o GCID/nome vêm do app). Para revogar alguém, o dono
  rotaciona o código e redistribui a string.
- Placar: uma linha por (dia, admin); se o mesmo admin limpar em dois PCs no mesmo dia vale o MAIOR total (não soma).
- Se um invasor errar o código muito (300/h no projeto), as conexões legítimas ficam bloqueadas até a hora virar. O custo
  é aceito porque o código tem 160 bits (adivinhar é inviável); os limites são constantes ajustáveis.

## Roteiro de teste num projeto de TESTE do Supabase

1. Criar um projeto novo (descartável). Rodar `0001_historico.sql` e depois `0003_equipe_codigo_unico.sql` no SQL Editor.
2. Gerar o código: `python tools/gerar_codigo_equipe.py --url <URL de teste> --chave <anon key de teste>`; anote o código e a string; cole o SQL impresso no SQL Editor e rode (devolve 1).
3. Conferir que as tabelas estão fechadas:
   `select c.relname, c.relrowsecurity from pg_class c join pg_namespace n on n.oid=c.relnamespace where n.nspname='public' and c.relkind='r';`
   (todas `true`). Pelo cliente REST com a anon key, `GET /rest/v1/historico` deve dar 401/403.
4. Cole a string impressa no passo 2 em um app de teste: Configurações > Equipe, GCID `1234567`, nome `Teste`. Deve dizer
   "Conectado como Teste (GCID 1234567)".
5. Fazer uma ação no Garga (qualquer ban em modo teste) e uma limpeza no Toxi. No SQL Editor:
   `select admin_id, admin_nome, tipo, alvo from historico order by criado_em desc limit 5;`
   `select iniciada_por, iniciada_por_nome, concluida_por, status from execucoes_limpeza order by iniciada_em desc;`
   `select * from placar_dia order by dia desc;`
6. Abrir Histórico > Equipe: os registros aparecem (leitura via `ler_historico`).
7. Rotacionar: rode a ferramenta de novo e cole o SQL novo (devolve 2). O app antigo deve passar a mostrar "o servidor não aceitou o
   código da equipe". Colar a string nova em Configurações > Equipe e confirmar que volta a funcionar.
8. GCID inválido (`abc`) e código errado devem ser recusados com mensagem clara e nada deve ser gravado no cofre.
   Pela anon key, `POST /rest/v1/rpc/equipe_definir_codigo` e `GET /rest/v1/equipe_codigo` devem ser negados.
9. Só depois de todos os PCs atualizados: bloco D do SQL (fecha a escrita direta antiga em `historico`/`ban_stats`).

Os mesmos casos (código certo/errado/rotacionado, admin gravado, leitura por RPC, tabelas fechadas, limite de falhas)
estão automatizados em `tests/sql/test_equipe_sql.py` (PostgreSQL real local; `pip install pixeltable-pgserver psycopg2-binary`)
e, sem banco, em `tests/core/test_equipe.py`, `test_pareamento.py`, `test_conexao_equipe.py` e `tests/toxi/test_equipe_ui.py`.
