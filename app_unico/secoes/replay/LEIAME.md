# Seção `replay` (contrato para o Front)

O app pede ao **Replay GC aberto neste PC** (127.0.0.1:8771). `POST /api/replay/<rota>`, token `ler`. Campo a mais = 400.
Escrita responde `{"ok": true}` (mais o indicado). Erros: `{"erro": codigo}`.

- 503 `replay_fechado`: mostrar "O Replay ainda está abrindo. Aguarde alguns segundos e tente de novo." (o app sobe o Replay sozinho)
- 502 `motor_sem_resposta` (não dá para saber se fez: reler `estado`), `nao_e_o_replay`, `replay_falhou`.
- 409 `replay_recusou`. 400 `campo_nao_aceito`, `campo_faltando`, `<campo>_invalido`.

## Leitura
`estado {}` -> `{ok, versao, pausada, atual|null, fila:[{id,tipo}], feitas:[andamento], prontas:{id:{com_falas, sem_log}}, limpas:[id], disco:{replays,demos}}`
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

## Abrir sem segunda etapa
`preparar_tudo {partida, o_que?: ["chat","voz"], de_novo?: bool}` -> `{chat?: "lido|lendo|erro", voz?: "pronta|na_fila|gerando|erro|parada|limpa"}`.
Chamar UMA vez quando a pessoa abre a partida (não em laço: um item tirado da fila voltaria). Depois acompanhar:
- chat: `chat_partida {partida}` a cada 2 s enquanto `estado` for `nada` ou `lendo` (`msg` traz "Faça o login..." ou a espera
  pelo navegador); `lido` ou `erro` encerram.
- voz: `estado {}` a cada 2 s enquanto a partida estiver em `atual`/`fila`; depois `voz_partida {partida}`.
- `erro` e `parada`: mostrar "Tentar de novo" (`de_novo: true`). `limpa`: a demo foi limpa; só `gerar` por pedido da pessoa.
Aba Voz: `o_que: ["voz"]`; aba Chat: `["chat"]`; Partida: os dois. Vozes do Smurf já é um passo só (`smurf_nova` e depois
`smurf_estado`). Semana: abrir só lê; "Baixar as demos" e "Extrair" continuam pedidos pela pessoa.

Login: a janela do navegador do Replay fica fora da tela; se faltar login ela vem sozinha para a frente e sai quando entra
(Replay GC com a branch `replay-trava`). O app não manda nada para isso. O robô não digita senha nem código.

## Vozes do Smurf (C3)
Não use `smurf_voz/*` aqui: ele lê outra pasta. Letras A a D = ordem dos perfis.

| leitura | corpo -> resposta |
|---|---|
| `smurf_estado` | `{}` -> `{comparacoes:[c], validade_s, max_jogadores}`; `{comparacao}` -> `{comparacao: c}` |
| `smurf_audio` | `{comparacao, letra, nome: "perfil" ou ID da partida}` -> `{url}` |

`c` = `{id, quando, rodando, perfis:[{letra, nick, estado, msg, tem_audio, partidas:[{partida, data, mapa, estado, msg, segundos, jogo|null}]}]}`;
`jogo` = `{mira, kit, faca, ping, kills, mortes, hs, adr, precisao, arma, awp, rounds}` (a comparação e as coincidências são
calculadas na tela, como no `replay_modelo/smurf.html`).

| escrita | corpo |
|---|---|
| `smurf_nova` | `{perfis:[{perfil:"ID ou URL", partidas?:"IDs ou URLs"}]}` (2 a 4) -> `{comparacao}` |
| `smurf_mais` | `{comparacao, letra?}` ; `smurf_reler` `{comparacao, letra}` |
| `smurf_refazer` | `{comparacao, letra, partida}` ; `smurf_parar`, `smurf_pasta` `{comparacao}` |

## Voz e Chat
O jogador de partida ou demo é um `ref` opaco. Frase e mensagem se marcam por `i` mais o valor que a tela viu (`ini` da frase,
`hora` da mensagem); se mudou: 409 `tela_desatualizada` (reler). A prova fica **só neste PC** (sem Drive).

| leitura | corpo -> resposta |
|---|---|
| `vozes` | `{}` -> `{vozes:[{item, nome, partida, quando, demo, pronta, quantos}]}` |
| `voz_item` | `{item}` -> `{nome, demo, frases|null:[{i,ini,fim,texto}], jogadores|null:[{ref,nome,segundos}]}` |
| `voz_partida` | `{partida}` -> `{jogadores:[{ref,nome,id_gc,tem_audio,frases}]}`; 404 `nao_existe` = gerar a partida antes |
| `voz_audio` | `{item}` ou `{partida, ref}` -> `{url}` |
| `chat_partida` | `{partida}` -> `{estado:"nada"|"lendo"|"erro", msg}` ou `{estado:"lido", quando, mensagens:[{i,hora,nome,texto,time,reportado,comando}], times, log:[{hora,round,tipo,nome,texto,alerta}]}` |

| escrita | corpo -> resposta |
|---|---|
| `voz_extrair` | `{partida, jogador: "ID GC"}` ou `{partida, ref}` (entra na fila) |
| `voz_transcrever` | `{item}` ; `voz_da_demo` `{item, ref}` -> `{item}` novo |
| `voz_prova` | `{partida, ref, frases:[{i,ini}]}` ou `{item, frases}` -> `{titulo, texto, faltando, erro}` |
| `chat_ler` | `{partida}` (abre o navegador do Replay no admin; consultar `chat_partida` até `lido`) |
| `chat_prova` | `{partida, mensagens:[{i,hora}]}` -> `{jogadores:[{nome,titulo,erro}]}` (abre o admin para o print) |
| `voz_abrir_prova` | `{tipo:"partida"|"avulsa"|"chat", ref: partida ou item, titulo}` (abre no Explorer) |

Ainda não vêm pelo app: sugestão da IA e a chave dela, excluir áudio.

`sem_log: true` em `estado.prontas` = mostrar "Sem log do admin".

## Links (abrem no navegador padrão deste PC)
`abrir_perfil {jogador: "ID GC"}` e `abrir_planilha {}`. Erro 502 `navegador_nao_abriu`, `planilha_desconhecida`.

## Partida pela demo e áudio do PC (E2)
| rota | corpo -> resposta |
|---|---|
| `arquivos` (leitura) | `{}` -> `{arquivos:[{ref, nome, pasta:"Downloads" ou "Demos_GC", demo, bytes, quando}]}` (100 mais novos) |
| `arquivo_enviar` | `{ref, nome?: nick até 32, partida?: ID}` -> `{item}`; depois acompanhar `estado` e abrir `voz_item {item}` |

Demo: o Replay separa a voz de cada jogador (`voz_item.jogadores`; `voz_da_demo` cria o áudio de um). Áudio: transcreve.
A tela não escolhe caminho: se o arquivo não está na lista, a pessoa põe em Downloads. Pode demorar: 502 `motor_sem_resposta`
= reler `vozes`. Partida só pelo ID: `gerar`.

**`veredito` NÃO fica só neste PC:** como no Replay clássico, a decisão e o texto (até 6000 caracteres) são publicados no
quadro do time. A tela avisa isso ANTES de gravar. `final` só grava neste PC (e a cópia de segurança, numa pasta daqui).

Na tela: `parar` com `alcance: "fila"` esvazia a fila e corta o replay em andamento pela metade: pedir confirmação.
`extrair` e `preparar` fazem o Replay abrir o navegador dele e ler a GC ou o report com o login da pessoa: dizer isso.

**Não existe aqui** (ação real, virá por `acoes_fluxo`, desligada): gravar na planilha, enviar ao Drive, excluir demos ou
comparações, punir.

## Planilha, Drive e excluir (dois passos, DESLIGADOS: `/api/acao/preparar` responde 501)
Rotas e ações novas de E1/E6 (`quadro`, `prova_partida`, `prova_momentos`, `abrir_drive`, `nome`, `drive_prova_pronta`):
`CONTRATO_E1_E6.md`. Todo rascunho exige o Replay GC com a trava (`estado.trava == 1`); o app manda a `reserva` (a chave do
registro) e o Replay só age se ela estiver em andamento para aquele alvo (`escritas.alvo` = `trava_app.alvo`).
1. `rascunho` (leitura) `{acao, ...}` -> `{caso, tipo, decisao:"executar", letras:["A"], foto}`
2. `/api/acao/preparar` e `/api/acao/confirmar` com `{tipo, caso, decisao, letras}` (igual à punição)
3. `andamento` (leitura) `{caso}` -> `{estado:"nada|executando|feito|erro", mensagem, link}`. A planilha leva minutos: o confirmar só volta no fim.

| `acao` | outros campos | tipo | `foto` (mostrar na confirmação) |
|---|---|---|---|
| `planilha` | `semana` | `replay.planilha` | `semana, jogadores` |
| `drive_prova` | `partida, ref` (de `voz_partida`) | `replay.drive` | `partida, nome, pasta` |
| `drive_smurf` | `comparacao` | `replay.drive` | `comparacao, perfis, audios, pasta` |
| `apagar_semana` | `semana, jogador?, com_sem_veredito?, com_soltas?` (soltas não vale com jogador) | `replay.apagar` | `semana, jogador, partidas:[{id, decidida, demo_mb, replay_mb}], soltas, mb, com_sem_veredito, com_soltas` |
| `apagar_voz` | `item` | `replay.apagar` | `item, nome, quando, demo` |
| `apagar_smurf` | `comparacao` | `replay.apagar` | `comparacao, quando, perfis, audios` |

Erros do rascunho: `semana_ja_gravada`, `semana_nao_extraida`, `semana_na_fila`, `semana_vazia`, `drive_fechado`, `sem_voz_pronta`,
`comparacao_rodando`, `item_na_fila`, `nada_para_apagar`, `replay_desatualizado` (atualizar o Replay GC), `replay_fechado`. `drive_prova` vale para a prova já gerada neste PC.
O rascunho vence em 15 min. A tela pode mostrar a prévia (o passo 1) mesmo desligado.

