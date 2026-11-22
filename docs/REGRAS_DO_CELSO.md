# Regras do Celso (ToxiBot + Replay GC)

Escrito pelo Atlas em 20/11/2026, Fase 0 do app único; respostas do Celso incluídas em 22/11/2026. Só texto: nada aqui muda código. **A decisão é do Celso.** Cada regra tem uma linha e a origem. `[A CONFIRMAR]` = o Atlas não tem certeza e o Celso precisa dizer se vale.

Sem nicks nem dados de jogador: só números de caso.

## 1. Decisão de punição

1. Antijogo (ex.: TK) em ranked Rise (só joga quem é nível 15+): vai direto para CARTÃO 1, sem alerta. Origem: Celso, 22/11/2026.
2. Fora da Rise: se o jogador não tem nenhuma observação nem punição no perfil, ALERTA; se tem QUALQUER observação ou punição, de qualquer época (sem prazo: uma vez na história basta), CARTÃO 1, seja Rise ou não. Origem: Celso, 22/11/2026.
3. O software NÃO decide alerta ou C1 sozinho: mostra punição ativa e observações no cartão do jogador e o Celso escolhe. Origem: conversa com o Celso e entrega do pedido D.
4. Antijogo com alerta ou punição: oferecer devolver os pontos da partida, sem devolver ao infrator. Origem: conversa com o Celso (pedido A); `aplicar_punicoes.partida_para_devolver_rp`.
5. Quem foi punido na partida nunca recebe devolução sugerida e fica marcado "Punido" na tela do Devolver RP. Origem: conversa com o Celso (pedido B); `rp_visoes.py`.
6. Aviso ao denunciante: opção no rodapé da Análise para enviar o alerta "Denúncia bem-sucedida". Só vale com alguém punido ou alertado no report, nunca se o denunciante é um dos reportados, e nunca duas vezes para o mesmo report. Origem: conversa com o Celso (pedido A); `aplicar_punicoes.reportante_a_avisar`.
7. Se a opção do denunciante estiver marcada e o ID dele for inválido, o robô para com erro, em vez de ignorar o aviso. Origem: `aplicar_punicoes.montar_configs`.
8. Ban de smurf pelo Painel conta no placar como na tela Smurf (`_registrar`, `update_local_score`, `calcular_delta_planilha`). Origem: INVENTARIO_ANTES_DE_COMECAR.md item 6.
9. Principal e smurf que resolvem para a mesma conta: abortar sem aplicar nada. Origem: INVENTARIO item 12.

## 2. Devolução de RP

10. Antes de devolver, conferir no perfil de cada jogador (atividades: "Rating Points alterados na partida ... Anterior ... Atual ...") se a partida já foi devolvida; devolver só a quem ainda não recebeu. Origem: conversa com o Celso (pedido C); `rp_worker._enviar_partida`.
11. Se o perfil não puder ser conferido, o jogador é pulado, nunca devolvido "no escuro". Origem: Lei do CLAUDE.md do ToxiBot (dúvida = parar sem gravar); `rp_worker`.
12. Confirmar a devolução só pelo mesmo ID de jogador, nunca só pelo rating. Origem: INVENTARIO item 22.
13. A mesma operação (partida, valores, motivo) não é reenviada na mesma sessão. Origem: `RegistroSessao`; INVENTARIO item 22.
14. A devolução vinda da Análise vem preenchida (quem não foi punido) e o Celso só confere e clica. Origem: conversa com o Celso (pedido B).
15. Cada jogador na tela de devolução tem contorno verde (devolvendo), vermelho (retirando) ou cinza apagado (zerado). Origem: conversa com o Celso.
16. Ao terminar, aparece sempre um relatório grande e limpo (quem recebeu, quem foi pulado, quem deu erro, rating antes e depois). Origem: conversa com o Celso.

## 3. Regras de análise

17. Gíria leve não é punível. Só contam ameaça, racismo, xenofobia, machismo, homofobia e xingamento pesado. Origem: CLAUDE.md do Replay GC.
18. Analisar primeiro toda a voz e todo o chat do reportado, incluindo palavras com número no lugar de letra (ex.: `m4c4c0`). Origem: CLAUDE.md do Replay GC.
19. O foco é sempre o reportado; os outros jogadores servem de contexto, mas também podem ser punidos se falarem ou fizerem algo errado. Origem: Celso, 22/11/2026.
20. A demo vence em 7 dias; passado disso o programa avisa "Passou dos 7 dias". Origem: CLAUDE.md do Replay GC (Smurf).
21. Validar ID × demo (mapa, jogadores e data) e avisar "Conferir ID e demo" se não bater. Origem: CLAUDE.md do Replay GC.
22. Sinais de smurf, do mais forte ao mais fraco: HWID igual (o mais forte); e-mail igual; nomes iguais; nome da conta; já jogaram juntos alguma vez nos últimos 4 meses. Se as duas contas jogaram no MESMO horário em partidas diferentes, isso aponta para COMPARTILHAMENTO DE CONTA (punição, não banimento), não smurf. Origem: Celso, 22/11/2026. `[A DEFINIR COM O GARGA]` os pesos de cada sinal e o fluxo (quando sugerir smurf, quando sugerir compartilhamento), quando a estrutura estiver pronta.

## 4. Travas do site e de alvo

23. Depois de Salvar, a GC volta ao histórico: conferir o cabeçalho "ANALISANDO REPORT ID n" e o número pedido antes de gravar. Na dúvida, parar sem gravar. Origem: caso 186184 (também 186196); CLAUDE.md do ToxiBot.
24. A prova de alvo por URL vale só pelo caminho, com o ID inteiro. Origem: INVENTARIO item 8.
25. O Steam64 do membro vem só do campo de dados do admin, nunca do primeiro link da página. Origem: INVENTARIO item 12; `painel_smurf/contas.py`.
26. Relogin não repete ação já feita (ban, cartão, alerta). Origem: INVENTARIO item 19.
27. Marcar "Sim"/"Não" no EMAC só com linha e botão exatos e resposta ok; na dúvida, não marca. Origem: INVENTARIO item 17.
28. Punição pelo Painel de Smurf: token de uso único, trava contra clique duplo, não punir o mesmo par de novo por 30 min e reconferir a ficha antes de confirmar. Origem: INVENTARIO item 21 (reprovação da 1.8).
29. Antes de qualquer mudança de código, analisar o impacto (quem chama, o que o passo garantia, o que pode quebrar) e cobrir cada risco com teste. Origem: CLAUDE.md do ToxiBot (Lei, caso 186184).

## 5. Planilha e placar

30. A planilha nunca passa do total do dia: o que já foi lançado à mão conta como parte dos bans do software e só a diferença sobe. Origem: conversa com o Celso (caso do 19); `core.GargaSheetAPIWorker`.
31. O placar da nuvem só sobe; corrigir um número errado é manual, pelo botão "Corrigir número", e na equipe depende da migration 0005. Origem: conversa com o Celso; `corrigir_placar`. Conferido pelo Atlas em 22/11/2026 (só leitura, sem escrever): a função `placar_corrigir` NÃO existe no Supabase (erro 404 PGRST202; a `placar_registrar`, usada de controle, responde). **A migration 0005 ainda não foi rodada**: o botão corrige só o placar local até alguém rodar `docs/core/migrations/0005_placar_corrigir.sql` no SQL Editor.
32. Sem login do Google a planilha abre só para ver; exigir planilha editável. Origem: INVENTARIO item 27.

## 6. Regras de trabalho

33. A decisão de punição é sempre do Celso; o app só aponta fatos e sugere. Origem: CLAUDE.md do Replay GC; INVENTARIO item 1.
34. Sem commit, push, exclusão ou publicação sem o ok do Celso. Origem: CLAUDE.md do Replay GC; conversa com o Celso (commit só depois da revisão do Cyber).
35. Corrigir bugs sem perguntar; mudanças grandes e envio ao GitHub precisam de ok. Origem: CLAUDE.md do Replay GC.
36. Dados só no PC do Celso; na nuvem fica só o placar da equipe no Supabase. Origem: CLAUDE.md do Replay GC; Celso, 22/11/2026 ("pensar mais para frente": por ora nada além do placar). `[A DEFINIR DEPOIS]` o que mais pode subir.
37. Nunca salvar nem repetir IPs ou senhas; arquivos de senha não são lidos. Origem: CLAUDE.md do Replay GC; INVENTARIO item 4.
38. Menos confirmações: envio direto e relatório depois. Os dois passos ficam só onde uma regra exige (Painel de Smurf, por regra do Cyber). Origem: conversa com o Celso (pedido B); INVENTARIO item 5.
39. Telas limpas, pouca cor, nada além do que foi pedido. Origem: memória do projeto (UI enxuta).
40. Antes de reabrir o app depois de uma atualização, conferir se há algo em andamento; fechar só o que é nosso, abrir e conferir. Origem: conversa com o Celso.
41. Respostas e textos de aprovação em português do Brasil, curtos e diretos. Origem: CLAUDE.md do Replay GC; conversa com o Celso.
42. `painel_time.py` nunca entra no repositório, e o código de `Toxi-Cleaner-dev` fica privado: o repositório público tem só README, `versao.json` e releases. Origem: CLAUDE.md do Replay GC; memória do projeto (canal de atualização). Conferido pelo Atlas em 22/11/2026 (só leitura): a conta `celsowilliam` voltou ao normal; `Toxi-Cleaner-dev` é privado; o público `Toxi-Cleaner` tem só `README.md` e `versao.json` e a release 1.7 como a última. Atenção: o `gh` está com a conta `Milkzzx` ativa; para o ToxiBot, trocar para `celsowilliam` antes de qualquer push (nenhum push foi feito).
