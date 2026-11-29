# partida_dados (passo 5, sem tela)

Importa os dados do Replay GC para `<pasta de dados do app>\partida_dados.db` (SQLite, WAL; `config.pasta_dados()` = `%LOCALAPPDATA%\ToxiGarga`, o mesmo nome do resto do app). A origem
(`%USERPROFILE%\ReplayGC`) só é lida.

Rodar (de dentro do worktree, com o venv do ToxiBot): `python -m app_unico.secoes.partida_dados`. Imprime o
relatório (contagens e códigos, sem ID nem texto).

| Origem | Tabela |
|---|---|
| `dados/vereditos_report.json` (`semana\|jogador\|partida`) | `vereditos` |
| `dados/rascunhos_report.json` (`partida\|jogador`) | `rascunhos` |
| `dados/finais_report.json` (`semana\|jogador`) | `finais` |
| `dados/status_report.json` | `banidos` |
| `dados/partidas_report_toxi.csv` (`;`, BOM) | `reports` |
| `dados/replay_<id>/info.json` | `partidas` |
| `registro/itens/*.json` (e, se informada, a pasta "Replay GC Time" do Drive) | `quadro` |
| `perfil.json` | `meta` (`staff_nome`, `staff_nick`) |

## Não importado (de propósito)
- `chat_*.json`, `chats/`, `*.voz.json`, `replay_*/data.js|audio|cache|resumo.json` e as demos: grandes ou de voz.
  A tela da Partida os lê da origem por ID opaco (regra B). `partidas.tem_resumo` só marca se existe `resumo.json`.
- Volume por jogador, frases marcadas e provas do replay: ficam no `localStorage` do navegador do Replay, fora do
  disco do programa; não há o que importar. A tela nova guarda no banco do app.
- `report_dados.decisoes()` lê o vault do Obsidian: fora (regra I1).
- `copias/*.gcbak`: só contadas, não lidas.

## Como ler a cópia cifrada (não feito agora)
Cada `.gcbak` é um ZIP protegido por DPAPI do usuário do Windows (`copia.proteger`). Para ler, no mesmo usuário do
Windows: `CryptUnprotectData` (no Replay, `copia.abrir(bytes)`) devolve o ZIP com `vereditos_report.json`,
`rascunhos_report.json`, `finais_report.json`, `status_report.json` e `partidas_report_toxi.csv`, nos mesmos
formatos acima. Só serve para restaurar se o arquivo em `dados/` se perder.

## Regras
Idempotente (hash por linha: novo, atualizado, igual); só apaga do banco nos casos de "Apagada no Replay e retenção"; banco recusado
sob OneDrive, dentro do repositório ou da origem; erro em um arquivo pula só ele e vai ao relatório com o código
(`json_invalido`, `formato`, `arquivo_grande`...).

## Rotas
`ROTAS_LER`: `contagens`, `partida`, `lista`, `importacao` (banco ausente = vazio). `ROTAS_AGIR`: `importar` (escreve no banco;
token `acao`, 501 até o passo 8).

`api.importar_ao_abrir()` importa em segundo plano, uma vez por processo; quem chama é o `__main__` do app quando
`config.IMPORTAR_REPLAY_AO_ABRIR` é `True` (padrão desde 28/11/2026, decisão do Celso; `False` desliga).

## Apagada no Replay e retenção (decisões do Celso, 28/11/2026)
Só saem linhas de `partidas` e `rascunhos`. **O histórico fica inteiro** (`vereditos`, `finais`, `reports`, `banidos`,
`quadro`, com nick, ID e texto): o `historico_replay` lê dele. A partida fora aparece em `controle` (número, data, `apagada`
ou `expirada`), some de `lista` e `partida` devolve vazio com `fora`. No Histórico ela passa a `pronta: false`.

| No Replay | No app |
|---|---|
| Pasta `replay_<id>` apagada ("Parar" de partida nova; Limpeza de 60 dias) | `apagada`, se o app tinha a linha em `partidas` |
| Limpeza da semana ("Limpa": ficam `info.json` e `resumo.json`) | nada sai |
| Linha fora da planilha (semana re-extraída) ou veredito desfeito | nada sai |
| Partida que o app nunca teve com pasta | nada sai (não dá para saber se foi apagada) |

- **40 dias pela data da partida** (a mais nova entre a data no nome da demo e a `Data do report`), não pela importação.
  Com 40 fica, com 41 sai. Sem data não vence. `mtime` não conta. Relógio: `importar(relogio=...)`.
- Gerada de novo no Replay, ou com report mais novo, **volta**. Relógio errado se desfaz na rodada seguinte, enquanto a
  origem ainda tiver os arquivos.
- **A rodada não apaga nada** (`retencao.cancelado`, aviso `nada_apagado_<motivo>`): `origem_ausente`, `pasta_dados_ausente`,
  `planilha_ausente`, `arquivo_sumiu`, `leitura_pulada` (em uso, `.tmp`, ilegível), `pasta_vazia`, `teto` (mais de 5 sumidas,
  ou mais de 20% do que o app tinha). Pasta sem `info.json` e linha ruim dentro de um arquivo lido não cancelam. Sem `info.json` e sem `data.js` (nunca gerada) conta como `sem_replay`; com `data.js` é pulado `sem_info`.
- O teto não conta as já vencidas (a Limpeza de 60 dias só alcança essas) nem vale para a retenção. Se estourar, fica parado
  até as sumidas completarem 40 dias; sumida sem data mantém o bloqueio. Não há botão de confirmar.
- Uma transação (importar e apagar), `secure_delete`, `busy_timeout` 10 s, `wal_checkpoint(TRUNCATE)` no fim.

## Convivência com o Replay Clássico
Arquivo da origem aberto para leitura faz o `os.replace` do Clássico falhar no Windows. O importador só abre arquivo parado há 1 s
e sem `.tmp` recente, lê de uma vez e fecha antes de interpretar; o que não parar em 3 s é pulado (`em_uso`) e entra na próxima.
Sobra uma gravação que comece durante a própria leitura (milissegundos); só se fecha repetindo o `os.replace` no Replay.

## Dados em claro no histórico (**[CELSO DECIDE]**)
O banco guarda em claro, só neste PC: `id_gc`, `nick`, `id_reporter`, `nick_reporter`, `url_demo`, texto das frases, link de prova e nome
no quadro. A retenção de 40 dias **não** apaga essas tabelas do histórico; falta decidir se e quando esvaziar esses campos.
O banco nunca sobe para a nuvem, não é copiado para o OneDrive e não entra em backup do Drive.

## url_demo nunca guarda token
Antes de gravar, `url_demo` perde a query (`?token=`, `X-Amz-Signature`...), o fragmento e `usuario:senha@`. Nas amostras reais as 612 URLs já
vinham sem query (só `https://<host>/<arquivo>.dem`); a limpeza é a trava para o caso de a GC mudar. O relatório conta `urls_limpas`.
O campo `prova` (link do Drive digitado pelo staff) fica como veio: link do Drive compartilhável não é segredo, mas não é alterado.
