# Passo a passo: login com a conta da GC (0008) e bloqueio (0009)

Nada disto foi executado. Faça primeiro num **projeto Supabase de teste**.

## A. Google Cloud (uma vez)
1. APIs e serviços > Tela de consentimento: tipo **Interno** (só o Workspace da GC).
2. Credenciais > Criar ID do cliente OAuth > **Aplicativo da Web**.
3. URI de redirecionamento autorizado: `https://SEU-PROJETO.supabase.co/auth/v1/callback`. Guarde o ID e o segredo (nunca no git).

## B. Supabase
1. Conferir que as migrations 0003 a 0007 estão aplicadas.
2. Authentication > Providers: ligar **Google** com o ID e o segredo. **Desligar** Email, Phone, anônimo e os demais.
3. Authentication > URL Configuration > Redirect URLs: `http://127.0.0.1:8774/volta/**`.
4. SQL Editor: rodar `migrations/0008_contas_e_permissoes.sql`.
5. Authentication > Hooks > **Before User Created**: função `public.hook_antes_de_criar_usuario`.
6. SQL Editor, cadastrar o dono (digite o seu e-mail; não salve este comando em arquivo):
   `insert into public.membros (email, principal, dono) values ('SEU_EMAIL@gamersclub.com.br', true, true);`

## C. No app
1. Configurações > Minha conta > **Entrar com Google**. A senha é digitada só no navegador.
2. Configurações > **Acessos**: adicionar cada pessoa, ligar as funções e, nas 3 pessoas, Replay GC e `.report`.
3. A coluna "Entrou" mostra quem falta.

## D. Testar no projeto de teste
- Conta de fora do domínio é recusada; conta da GC fora da lista é recusada.
- Pessoa removida é recusada na chamada seguinte.
- Quem não é dono não lista nem muda acessos; dono delegado não mexe em outro dono nem dá poder de dono.
- A 4ª pessoa em Replay GC é recusada.
- Rodar a 0009 **no teste** e repetir: sem login nada lê nem grava; cada função pede a permissão certa
  (a 0009 usa `request.path`: confira que não nega tudo).

## E. Ligar de verdade (só depois do release)
1. Publicar o release com `BLOQUEIO_POR_PESSOA_LIGADO = True` (`app_unico/config.py`).
2. Esperar todos entrarem (coluna "Entrou").
3. Rodar `migrations/0009_bloqueio_por_pessoa.sql` no projeto real. A partir daí o programa antigo não grava mais na equipe.

## Limites
O bloqueio protege os dados no Supabase e as ações feitas **por este app**. Não impede o programa antigo de punir no site,
nem o Replay GC aberto direto no PC. Planilha e Drive: restrinja o compartilhamento no Google. Replay GC e `.report` só
ficam restritos de verdade num pacote separado, em canal fechado.
