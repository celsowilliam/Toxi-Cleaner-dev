# reports_semana (passo 6, backend): JSON para o Front

Reports > Semana, **só leitura**, ao vivo sobre os dados do Replay GC (não usa o banco do importador). Rotas
`POST /api/reports_semana/<rota>`, corpo JSON, token `ler`. Erros: `{"erro": "<codigo>"}`.

**Não existe rota que grave.** Extrair, Extrair o resto, preparar, gravar na planilha, veredito e finalizar continuam no Replay
clássico (`http://127.0.0.1:8771/report`); a tela mostra isso como texto/link, sem botão que simule a ação. `ROTAS_AGIR` é vazio.

## `semanas {}`
```json
{"ok": true, "somente_leitura": true, "notas_externas": false,
 "semanas": [{"nome": "Semana 98", "situacao": "extraida", "jogadores": 13, "partidas": 40, "reports": 120,
              "sem_veredito": 7, "ignorados": 3}]}
```
- Ordem da planilha: a **última** é a mais nova (o clássico abre nela).
- `situacao`: `"extraida"` (falta gravar na planilha) | `"gravada"` | `null` (veio de antes) | `"ilegivel"` (mostrar como erro).
- `ignorados`: reports de cheat e smurf, que ficam de fora.
- `semanas: []` só quando a planilha foi lida inteira e não tem linhas.

## `linhas {"semana": "Semana 98"}`
```json
{"ok": true, "semana": "Semana 98", "situacao": null, "ignorados": 3,
 "jogadores": [{"id_gc": "111", "nick": "…", "num": "1", "banido": false, "finalizado": false, "decisao_final": "",
   "total": 5, "reporters": 4, "toxi": 3, "anti": 2, "sem_veredito": 1,
   "partidas": [{"id": "9000001", "mapa": "de_mirage", "lobby": "28000000", "reporters": 2, "tem_demo_link": true,
     "demo_no_pc": false, "replay_pronto": false, "limpa": false, "sem_log": false, "mapa_replay": "", "conferencia": [],
     "info_ilegivel": false, "tem_veredito": true, "decisao": "Cartão 1",
     "reports": [{"por": "…", "id_reporter": "222", "motivo": "TOXICIDADE", "round": "4", "hora": "22/10 15:12"}]}]}]}
```
- Jogadores já vêm na ordem do `num` da planilha.
- `round` é o da GC (conta do 0): a tela mostra `round + 1` quando for número.
- `mapa` vem da planilha (pode ser `"(sem mapa)"`); se não começar com `de_`, usar `mapa_replay`.
- `limpa`: só o resumo ficou (botão "Ver resumo" → rota `resumo`). `conferencia` não vazio: aviso "Conferir ID e demo".
- `info_ilegivel`: os avisos desta partida não puderam ser lidos; mostrar como erro, não como "sem avisos".

## `vereditos {"semana": "Semana 98"}`
```json
{"ok": true, "semana": "Semana 98",
 "vereditos": [{"id_gc": "111", "partida": "9000001", "decisao": "Cartão 1", "texto": "…", "provas": ["https://…"], "quando": "26/11/2026 14:00"}],
 "rascunhos": [{"partida": "9000001", "id_gc": "333", "nome": "…", "texto": "…", "provas": []}],
 "finais": [{"id_gc": "111", "decisao": "Cartão 2", "partidas": ["9000001"], "texto": "…", "obs": "…", "quando": "…"}]}
```
- `rascunhos` traz o do reportado e os dos outros jogadores da partida ("Também nesta partida": `id_gc` diferente do reportado).
- `provas` só tem links http(s).
- "Copiar report" do veredito (mesma montagem do clássico, partes vazias fora, separadas por `" - "`):
  `provas.join(" ")`, `texto || decisao`, `Partida <id>`, `Reportado por <IDs dos reporters sem repetir, separados por ", ">`.
- Cores do cartão: Nada verde, Alerta amarelo, Cartão 1–2 laranja, Cartão 3+ laranja-avermelhado, Ban vermelho.

## `resumo {"partida": "9000001"}`
```json
{"ok": true, "partida": "9000001", "mapa": "de_mirage", "limpo_em": "20/11/2026 10:00",
 "reports": [{"por": "…", "gc_por": "222", "reportado": "…", "gc": "111", "motivo": "…", "round": "4", "data": "…"}],
 "jogadores": [{"j": "J1", "nome": "…", "id_gc": "111"}],
 "falas": [{"j": "J1", "linhas": [{"ini": 12.0, "fim": 14.5, "texto": "…"}]}],
 "chat": [{"tick": 640, "j": "J1", "nome": "…", "time": false, "texto": "…"}],
 "tks": [{"tick": 900, "autor": "J1", "vitima": "J2", "arma": "ak47"}],
 "saidas": [{"tick": 1000, "j": "J2", "motivo": "caiu (perdeu a conexão)"}]}
```
- `ini`/`fim` em segundos; `tick / 64` = segundos. `j` liga as listas a `jogadores` (Steam64 não sai); `j` vazio: usar `nome` ou "?".
- Steam64 e IP dentro de textos saem como `<steam>` e `<ip>`.

## Erros
| status | código | o que a tela diz |
|---|---|---|
| 400 | `semana_invalida`, `partida_invalida`, `pedido_invalido` | erro do pedido |
| 404 | `sem_planilha` | nenhuma planilha neste PC (extrair no clássico) |
| 404 | `semana_nao_encontrada`, `sem_resumo` | não achado |
| 503 | `planilha_ilegivel` | a planilha está sendo gravada ou está com defeito: **tentar de novo** |
| 503 | `vereditos_ilegiveis`, `rascunhos_ilegiveis`, `finais_ilegiveis`, `banidos_ilegivel`, `resumo_ilegivel`, `dados_ilegiveis`, `leitura_inesperada` | erro de leitura: tentar de novo |
| 503 | `replay_ausente` | Replay GC não encontrado |

Em qualquer erro, **não** mostrar semana vazia nem manter a lista antiga como se fosse a atual.

## O que difere do clássico
- Sem notas externas: decisão anotada só nelas não aparece e a partida conta como sem veredito (`sem_veredito`).
- Sem o quadro do time: `sem_veredito` não desconta o que outra pessoa analisou. O quadro está em `historico_replay/quadro`
  (do banco importado).
- Fila e geração em andamento: use `ferramentas_replay/estado` (`ocupadas`).

## Ler sem atrapalhar o clássico (Windows)
Um arquivo aberto para leitura faz o `os.replace` do clássico falhar (erro 5), mesmo aberto com compartilhamento
READ|WRITE|DELETE (testado). A seção só abre arquivo parado há 1 s e sem `.tmp` recente, uma vez por mudança, numa leitura
curta. Logo depois de salvar no clássico, a resposta pode demorar cerca de 1 s; se o arquivo não parar em 3 s, vem 503
(tentar de novo). Sobra um caso: uma gravação cair exatamente durante essa leitura única, de arquivo que estava parado.
