# Como criar ou trocar o código da equipe (só o dono)

Este passo a passo não tem nenhum segredo. Pode ficar no GitHub.

## A regra

- **Só o dono do projeto Supabase (o Celso) cria ou troca o código.** Quem prova que é ele é a **conta do Supabase dele**
  (login + 2FA), não o app.
- O app **não tem** botão, tela nem comando para criar, trocar ou ver o código. O código da equipe só serve para o
  staff **ler e gravar** o histórico, o placar e as limpezas.
- GCID e nome que cada admin digita no app são só **etiquetas** ("quem fez"). Não dão permissão para nada. Qualquer
  pessoa pode digitar o GCID de outra: por isso nunca servem como senha.
- No banco fica só o **hash salgado** do código (uma "impressão digital" que não volta ao código). Ninguém, nem o
  Celso, consegue "ver" o código depois que ele é criado: por isso ele é anotado na hora.

## Criar o primeiro código (ou trocar por um novo)

Você precisa de: o computador do Celso, o Python do projeto e o acesso ao Supabase com a conta dele.

1. No terminal, dentro da pasta do projeto:

   ```
   python tools/gerar_codigo_equipe.py --url https://SEU-PROJETO.supabase.co --chave SUA_ANON_KEY
   ```

   (A `anon key` está em *Project Settings > API*. Ela é pública por desenho, não é o segredo.)

2. A tela mostra **uma única vez**:
   - o **CÓDIGO DA EQUIPE** (ex.: `K7QXM-4TZ9B-HN2WC-R8VDP`);
   - o **SQL** (só hash e salt; o código não está nele);
   - a **string de pareamento** (`TG1.…`), que é o que os admins colam no app.

3. **Anote o código e a string num gerenciador de senhas agora.** Não ficam salvos em arquivo nem em log. Se perder, é só
   repetir o passo 1 (gera outro código).

4. Abra o **SQL Editor do Supabase** (logado na conta do Celso), cole o SQL da tela (uma linha que começa com
   `select public.equipe_definir_codigo(...)`) e clique em **Run**. Deve devolver um número (a versão do código:
   1 na criação, 2, 3… a cada troca).

5. **O código antigo para de valer na hora** (na troca). Os PCs com o código antigo passam a mostrar "o servidor não
   aceitou o código da equipe".

6. Envie a **string de pareamento nova** aos admins por canal privado (não em grupo público). Cada admin abre o app,
   vai em **Configurações > Equipe**, cola a string nova e clica em **Salvar** (o GCID e o nome já estão preenchidos).
   Os registros que ficaram esperando na fila do PC são enviados depois que a conexão volta.

## Configurar o app (URL e anon key do servidor)

O staff digita só o **código** (`XXXXX-XXXXX-XXXXX-XXXXX`, em maiúsculas ou minúsculas, com ou sem hífens). Para isso o app precisa
saber o endereço do servidor. A URL e a anon key são públicas por desenho, mas a anon key de TESTE não vai para o
repositório. O app procura, nesta ordem:

1. variáveis de ambiente `TOXI_EQUIPE_URL` e `TOXI_EQUIPE_CHAVE`;
2. o arquivo `equipe_servidor.json` ao lado do `.exe` (ou na raiz do projeto), **ignorado pelo git**:
   `{"url": "https://SEU-PROJETO.supabase.co", "chave": "SUA_ANON_KEY"}`;
3. as constantes `SERVIDOR_URL`/`SERVIDOR_CHAVE` em `toxigarga_core/cofre/servidor_equipe.py` (o dono preenche no build
   de PRODUÇÃO; vazias no repositório).

O `config.json` não é usado para isso de propósito (ele é atualizado a partir do GitHub). A string `TG1.…` continua
valendo: em "Tenho uma string de pareamento" ela traz o servidor e o código juntos.

## Se o código vazar ou alguém sair da equipe

Faça os passos acima de novo. O código vazado deixa de funcionar assim que o SQL roda.

## Conferir o histórico das trocas

No SQL Editor: `select * from public.auditoria_equipe order by id desc;` mostra data e número da versão de cada
criação/troca (nunca o código).

## O que NÃO fazer

- Não coloque o código em arquivo do projeto, em mensagem de commit, em issue, em chat público ou no `.exe`.
- Não use a `service_role key` no app ou no repositório. Ela só serve no painel do Supabase.
- Não rode o SQL de outra pessoa: use sempre o que a ferramenta gerou na sua máquina.

## Por que isto é seguro (resumo para a revisão)

- A função que grava o hash (`equipe_definir_codigo`) **não tem permissão** para `anon`, `authenticated` nem para quem
  usa o código da equipe. Só o dono do banco executa (SQL Editor logado, ou `service_role`).
- Nenhuma outra função pública cria, troca, revoga, lista ou devolve o código, o salt ou o hash. Há teste automatizado
  (`tests/sql/test_equipe_sql.py::test_so_o_dono_rotaciona…`) que tenta tudo isso como `anon` e como autenticado com o
  código da equipe e confirma que é negado.
- O hash é `sha256(salt || código)`, com salt aleatório por troca. O código tem 100 bits de aleatoriedade (20
  caracteres de um alfabeto de 32 símbolos), então não dá para adivinhar; além disso há limite de tentativas erradas
  por IP e no total.
