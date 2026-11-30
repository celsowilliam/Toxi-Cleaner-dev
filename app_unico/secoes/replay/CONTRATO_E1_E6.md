# Contrato para o Front: E1, E6 e andamento (F5)

Todas as rotas: `POST /api/<secao>/<rota>`, token `ler`. Campo a mais = 400. Base: `LEIAME.md` desta pasta.

## Já existe no Python (e4ae83e)
| tela | rota | corpo -> resposta |
|---|---|---|
| Semanas | `reports_semana/semanas`, `linhas`, `vereditos` (`{semana}`) | ver `reports_semana/LEIAME.md` |
| Buscar semana nova | `replay/extrair` | `{semana, dias?: 1-60, limite?: 1-50}` -> `{ok}` |
| Baixar demos e gerar | `replay/preparar` | `{semana, partidas?, modo?: "inteira"|"trecho"}` -> `{novas, buscar_links}` |
| Fila e progresso | `replay/estado` | `{}` (consultar a cada 2 s) |
| Perfil e planilha | `replay/abrir_perfil {jogador}`, `replay/abrir_planilha {}` | `{ok}` |
| Veredito e final | `replay/veredito`, `replay/final` | ver LEIAME |
| Gravar, Drive, excluir | `replay/rascunho` + `/api/acao/*` + `replay/andamento {caso}` | ver LEIAME; **501, não ligado** |
| Punir a partir da semana | nenhuma rota nova: `punir/rascunho` `modalidade:"toxicidade"` | preencher `jogadores:[{conta:id_gc,nivel}]`, `partida`, `reportante` (`reports[].id_reporter`), `prova` (`vereditos[].provas`); o staff escolhe motivo e nível |
| Andamento (F5) | `punir/andamento` | `{}` -> `{estado, caso, mensagem, alvos:[{letra, estado, detalhe, print?}]}` |

`estado` da punição: `parado|executando|...`; `alvos[].estado`: `pendente|executando|ignorado|interrompido|...` (valores finais: ver `caminho_garga.py`).

## Rotas novas (prontas no Python, sem commit)
| rota | corpo -> resposta |
|---|---|
| `replay/quadro` (leitura) | `{}` -> `{ok, nome, nick, conectado}`; `nome` vazio = pedir nome e nick |
| `replay/rascunho` `acao:"nome"` | `{acao, nome, nick}` (até 40 cada) -> tipo `replay.drive`; foto `{nome, nick}`. Publica no quadro do time |
| `replay/rascunho` `acao:"drive_prova_pronta"` | `{acao, tipo:"avulsa"|"chat", ref: item ou partida, titulo}` -> tipo `replay.drive`; foto `{tipo, ref, titulo, pasta}`. `titulo` vem de `voz_prova` / `chat_prova.jogadores[]` |
| `replay/prova_partida` (local, sem Drive) | `{partida, ref, frases:[{i,ini}], mensagens:[{i,hora}]}` (uma das listas pode ser vazia) -> `{titulo, texto, faltando, erro}`. Marcação de voz + chat do replay |
| `replay/prova_momentos` (local, sem Drive) | `{partida, momentos:[{t: segundos, refs:[ref]}]}` (até 50; corta t-15 a t+10) -> `{salvos}` |
| `replay/abrir_drive` (local) | `{caso}` (link do `andamento`) ou `{semana, jogador, partida}` (prova do veredito/rascunho) -> `{ok}`; só abre `https://drive.google.com/`; 404 `sem_link` |

Confirmação dos dois passos igual à de `LEIAME.md` ("Planilha, Drive e excluir"). Todas as ações reais continuam respondendo 501.

**Atenção:** `replay_desatualizado` agora vale para **todo** `rascunho` (inclusive a prévia) e para `prova_partida` /
`prova_momentos` enquanto o Replay GC aberto não tiver a trava (branch `replay-trava`, ainda não aplicada na pasta em uso).
A tela mostra "Atualize o Replay GC para usar isto."

Outros erros novos: `nome_invalido`, `nick_invalido`, `tipo_invalido`, `ref_invalida`, `titulo_invalido`, `item_inexistente`,
`drive_fechado` (rascunho); `selecao_invalida`, `tela_desatualizada`, `mensagem_de_outro_jogador` (409), `jogador_inexistente`
(`prova_partida`); `momentos_invalidos`; `sem_link`, `navegador_nao_abriu` (`abrir_drive`).
`prova_partida` com mensagens exige o chat já lido (`chat_ler`) e pode abrir o admin para o print (até 15 min).
