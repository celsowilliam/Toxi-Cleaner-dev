# Projeto: login com a conta do trabalho e permissões por pessoa

Pedido do Celso (07/12/2026). **Só projeto: nada foi implementado, nenhuma migration criada e nada mudou no Supabase.**

## 1. Hoje

- Um código único da equipe abre tudo o que está no Supabase. Tabelas fechadas (RLS ligada, sem policy) e funções
  `SECURITY DEFINER` que conferem o código. GCID e nome são autodeclarados: rotulam, não dão permissão.
- Não há como saber quem é a pessoa, nem desligar uma só sem trocar o código de todos.
- Antes de implementar: conferir quais migrations de `docs/core/migrations` estão aplicadas no projeto real.

## 2. Login

- Supabase Auth com provedor Google, fluxo PKCE, no **navegador do sistema**, com retorno em `127.0.0.1` (o Google recusa
  OAuth dentro de janela embutida). O app nunca vê nem digita senha ou código.
- No retorno: exigir `state` e PKCE, aceitar uma resposta só, com prazo, e fixar a URL de retorno no Supabase.
- Desligar os outros provedores e o cadastro anônimo. O provedor é conferido por dado do servidor, nunca por
  `user_metadata`.
- No primeiro login grava-se o `user_id`; depois, outro `user_id` com o mesmo e-mail é recusado.
- Só `@gamersclub.com.br`, conferido **no servidor**: um Auth Hook recusa criar usuário de outro domínio e as funções
  conferem e-mail verificado, provedor Google e domínio. O parâmetro `hd` do Google é só dica de tela.
- Entrar não basta: o e-mail precisa estar na lista de membros, ativo.
- O token fica cifrado neste PC (DPAPI, como o cofre atual). Nunca em log.

## 3. Modelo de dados (rascunho)

| Tabela | Colunas | Quem escreve |
|---|---|---|
| `membros` | email (chave), user_id, papel (`dono`/`membro`), ativo, convidado_em, ultimo_login | só o dono, por função |
| `permissoes` | email, funcao, ligada | só o dono |
| `auditoria` | quando, quem, o que mudou, de quem | só as funções |

Todas com RLS ligada e sem acesso direto. Funções: `meu_acesso()`, `membros_listar()`, `membro_adicionar()`,
`membro_remover()` (desativa, não apaga), `permissao_definir()`; e `exigir(funcao)`, interna, chamada por toda função de
dados. O papel e o autor de cada gravação vêm de `auth.uid()`, nunca do GCID ou nome enviados pelo app.

- Sem linha em `permissoes` = negado.
- Toda função `SECURITY DEFINER` fixa o `search_path`, tem o `EXECUTE` retirado de `PUBLIC` e `anon`; `exigir` não é
  exposta ao app.
- Permissão exigida por dado: histórico e reports limpos de toxicidade = `limpar_toxi`; histórico e placar de punições =
  `punir`; quadro do Replay = `replay_gc`; presença = qualquer membro ativo. Revisar função por função na implementação.

- O primeiro dono é gravado à mão pelo Celso no SQL Editor. O último dono não pode ser removido, rebaixado nem desativado, inclusive em chamadas simultâneas (trava na transação).
- "Quem logou e quem falta": `ultimo_login` vazio = falta.
- Funções ligáveis por pessoa: `limpar_toxi`, `punir`, `devolver_rp`, `replay_gc`, `report_jogo`, `emac`. `replay_gc` e
  `report_jogo` nascem **desligadas**; o dono liga para as 3 pessoas.
- No servidor, remover ou desligar vale na chamada seguinte, porque a regra lê a tabela, não o token.
- No PC isso só vale se **toda ação real consultar `meu_acesso()` na hora** (punir, gravar report, devolver RP, planilha,
  Drive, apagar). Essas são as ações sensíveis.

## 4. O que o servidor consegue e o que não consegue

O RLS protege **o que passa pelo Supabase** (histórico, placar, presença, reports limpos, a própria lista de membros).

Ele **não impede** o que roda só no PC: o Replay GC (`localhost`), a leitura do `.report`, as punições no site (valem pelo
login do staff na GC) e a escrita na planilha e no Drive (valem pela conta Google). Esconder o botão no app é conveniência,
não segurança: um app alterado ou o programa antigo passa por cima.

Para a trava ser real nessas partes:
- planilha e Drive: restringir o compartilhamento no Google às pessoas certas (é servidor de verdade e independe do app);
- punições: continuam dependendo da permissão da conta na GC;
- Replay GC e `.report`: precisam de **pacote separado, em canal fechado**, só para as 3 pessoas. No mesmo pacote do app
  isso não se cumpre (as releases são públicas), e quem for removido continua com a cópia que já tem. Se o material passar
  a vir de um servidor, a permissão passa a valer lá.

## 5. Sem internet

Ação sensível desliga (falha fechada). Para o resto (leitura), a última resposta de `meu_acesso()` vale por até 12 h,
guardada cifrada, presa ao usuário e descartada se o relógio do PC voltar.

## 6. Transição

1. Projeto Supabase **de teste**: migration nova, domínio, hook e testes com contas de teste.
2. Projeto real, com ok do Celso: tabelas e funções novas, ao lado das atuais.
3. App com login; o código da equipe continua valendo por um prazo curto.
4. Todos logados: **revogar as funções que aceitam só o código**. Enquanto elas existirem, o código contorna tudo,
   inclusive a remoção de uma pessoa. Depois da revogação o programa **Clássico deixa de gravar na equipe**.

## 7. Testes que precisam existir antes de ligar

Outro domínio recusado; e-mail fora da lista recusado; membro removido recusado na chamada seguinte; membro não chama
função de dono; chamada direta com a chave anônima não lê nem escreve; nenhuma função aceita só o
código; último dono protegido; sem rede, função sensível
desligada; outro `user_id` com o mesmo e-mail recusado; sem linha em `permissoes` negado.

## 8. Decisões do Celso

1. Todos têm conta Google `@gamersclub.com.br`? É Google Workspace?
2. Quem pode criar o cliente OAuth no Google e ligar o provedor no Supabase?
3. Quais são as 3 pessoas do Replay GC e do `.report` (informar só no painel, não em arquivo)?
4. Prazo para desligar o código da equipe.
5. Haverá um segundo dono, para o caso de o Celso ficar sem acesso?
