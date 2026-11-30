# Seção `replay` (contrato para o Front)

O app pede ao **Replay GC aberto neste PC** (127.0.0.1:8771). `POST /api/replay/<rota>`, token `ler`. Campo a mais = 400.
Escrita responde `{"ok": true}` (mais o indicado). Erros: `{"erro": codigo}`.

- 503 `replay_fechado`: mostrar "O Replay GC está fechado. Abra pelo atalho do Replay GC e tente de novo."
- 502 `motor_sem_resposta` (não dá para saber se fez: reler `estado`), `nao_e_o_replay`, `replay_falhou`.
- 409 `replay_recusou`. 400 `campo_nao_aceito`, `campo_faltando`, `<campo>_invalido`.

## Leitura
`estado {}` -> `{ok, versao, pausada, atual|null, fila:[{id,tipo}], feitas:[andamento], prontas:{id:{com_falas}}, limpas:[id], disco:{replays,demos}}`
- `andamento` = `{id, tipo, etapa, pct, pronto, fim, erro|null, aviso|null}`; `tipo`: `partida`, `extrair`, `planilha`, `voz`.
- Consultar a cada 2 s enquanto houver `atual` ou `fila`.

## Escrita só neste PC
| rota | corpo |
|---|---|
| `gerar` | `{partidas:["123456"], alvo?: "idgc", transcrever?: bool}` (partida avulsa; não abre janela) |
| `preparar` | `{semana, partidas?: [..], modo?: "inteira" ou "trecho"}` -> `{novas, buscar_links}` (baixa demos e gera) |
| `extrair` | `{semana, dias?: 1-60, limite?: 1-50}` |
| `veredito` | `{semana, jogador, partida, decisao, texto?, prova?: "https://..."}`; `decisao:""` remove |
| `final` | `{semana, jogador, decisao, partidas?, texto?, obs?}`; `decisao:""` reabre |
| `parar` | `{alcance: "atual" ou "fila"}` (confirmar na tela: apaga o replay pela metade; demo nunca) |
| `cancelar`, `abrir_replay`, `mostrar_demo` | `{partida}` |
| `pausa` | `{pausar: bool}` ; `frente` `{partidas}` -> `{movidas}` |
| `smurf_nova` | `{perfis:[{perfil:"ID ou URL", partidas?:"IDs ou URLs"}]}` (2 a 4) -> `{comparacao}` |
| `smurf_mais` | `{comparacao, letra?, da_ficha?}` ; `smurf_reler` `{comparacao, letra, da_ficha?}` |
| `smurf_refazer` | `{comparacao, letra, partida, da_ficha?}` ; `smurf_parar`, `smurf_pasta` `{comparacao}` |

Estado e áudio da comparação seguem em `smurf_voz/estado` e `smurf_voz/audio` (letras A a D). As rotas "agir" de `smurf_voz`
continuam 501: a tela usa estas.

**`veredito` NÃO fica só neste PC:** como no Replay clássico, a decisão e o texto (até 6000 caracteres) são publicados no
quadro do time. A tela avisa isso ANTES de gravar. `final` só grava neste PC (e a cópia de segurança, numa pasta daqui).

Na tela: `parar` com `alcance: "fila"` esvazia a fila e corta o replay em andamento pela metade: pedir confirmação.
`extrair` e `preparar` fazem o Replay abrir o navegador dele e ler a GC ou o report com o login da pessoa: dizer isso.

**Não existe aqui** (ação real, virá por `acoes_fluxo`, desligada): gravar na planilha, enviar ao Drive, excluir demos ou
comparações, punir.
