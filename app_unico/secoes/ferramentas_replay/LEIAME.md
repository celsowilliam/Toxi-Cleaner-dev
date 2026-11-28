# ferramentas_replay (passo 4): JSON para o Front

Rotas `POST /api/ferramentas_replay/<rota>` (corpo JSON). Erros: `{"erro": "<codigo>"}` com o status abaixo. Nenhuma resposta traz caminho de
arquivo, nick, Steam nem texto de página. **Apagar só roda com token `acao` (uso único) e, até o passo 8, o servidor responde 501.**

## Fluxo de quem apaga (as duas telas)
1. Chamar a **prévia** e mostrar a lista (ela devolve `previa_id`).
2. Pedir confirmação ao staff e chamar a **ação** mandando o MESMO `previa_id` (e as mesmas opções). Se algo mudou entre a tela e o clique:
   `409 previa_mudou`: reabrir a prévia. A tela nunca manda caminho; o servidor recalcula tudo.

## Leitura (token `ler`)
- `estado {}` → `{ok, replay_classico: "fechado"|"aberto"|"ilegivel", ocupadas: ["id", ...]}` (partidas na fila ou gerando no Replay clássico: nunca entram em limpeza).
- `antigos_previa {}` → `{ok, replay_classico, previa_id, total_mb, demos: [{id, nome, mb, motivo}], partidas: [{id, mb, motivo}], bloqueadas_sem_resumo: [id]}`
  (`motivo`: "analisada há N dias" / "sem análise há N dias" / "há N dias"; `partidas` são replays com mais de 60 dias).
- `semana_previa {semana: "Semana 98", com_sem_veredito?: bool, com_soltas?: bool}` → `{ok, replay_classico, semana, previa_id, mb_total, partidas: [{id, decidida, ocupada, demo_mb, replay_mb, apagara}], bloqueadas_sem_resumo: [id], sem_veredito, ocupadas, mb_decididas, mb_sem_veredito, soltas, mb_soltas, com_sem_veredito, com_soltas}`
  (`apagara` = vai sair com as opções pedidas; `soltas` = demos sem partida na planilha, com mais de 3 h e fora de comparação do Smurf; só saem com `com_soltas: true`).
  Erros: 400 `semana_invalida`, `campo_invalido` (as opções têm de ser booleanas); 404 `semana_nao_encontrada`; 503 `replay_ausente`.
- `diagnostico {partida: "9000001"}` → `{ok, partida, texto, linhas: [...]}`: o resumo do `diagnostico_partida` (jogadores como J1, J2, sem nick nem Steam). 400 `partida_invalida`; 422 `partida_ilegivel`.

## Apaga (token `acao`)
- `antigos_apagar {demos: [id], partidas: [id], previa_id}` → `{ok, demos, partidas, mb, sem_resumo: [id]}`. Os ids têm de estar na prévia (409 `item_fora_da_previa`).
  Tira só o pesado (demo, áudio, cache, `data.js`, `index.html`...) depois de guardar `resumo.json`; **a pasta da partida, as provas e o `info.json` ficam**
  (o `apagar` do Replay clássico apagaria a pasta inteira; aqui não). 400 `nada_selecionado`, `previa_obrigatoria`, `ids_invalidos`; 409 `previa_mudou`.
- `semana_limpar {semana, com_sem_veredito, com_soltas, previa_id}` → `{ok, partidas, mb, sem_resumo: [id], soltas}`. 409 `previa_mudou`.
- Os dois: 503 `replay_classico_ilegivel` se a porta do Replay clássico responde algo que não dá para entender (por segurança nada é apagado).

## Travas (testadas com pasta falsa)
Nunca apaga partida sem `resumo.json` nem sem `data.js` (aparece em `bloqueadas_sem_resumo`); se o resumo não puder ser gravado, a partida fica como está
(`sem_resumo`). Nunca toca `provas/`, `info.json`, vereditos, rascunhos, finais nem a planilha. Não lê notas externas (as decisões vêm só dos vereditos do Replay).
Demo de comparação do Smurf aberta nunca é "solta"; sem saber quais são, nenhuma solta sai.
