# Toxicidade do dia (passo B, ToxiCleaner): SÓ LEITURA

Seção `app_unico/secoes/toxicidade_dia/`. Contrato geral: `app_unico/LEIAME.md`.

**Nada aqui age.** Não cria arquivo, não grava, não abre navegador, não fala com a GC nem com o EMAC. `ROTAS_AGIR = {}`.
Lê só o que o robô já salvou: o CSV de histórico e `reports_arquivo.jsonl`, na pasta de dados do ToxiBot.

Se não conseguir ler (config ausente, CSV ausente, arquivo ilegível), responde **503 `nao_consegui_ler`**. Nunca mostra zero no lugar de dado que não leu.

Todas as rotas são `POST`, token `ler`, corpo JSON. Campo a mais ou a menos é **400 `campos_invalidos`**.

## Rotas

| Rota | Corpo | Resposta |
|---|---|---|
| `POST /api/toxicidade_dia/dias` | `{}` | `{"dias": [{"data": "dd/mm/aaaa", "quantidade": 12}, ...]}`. Até 14 dias, do mais recente para o mais antigo (igual ao "Limpezas por dia" antigo). |
| `POST /api/toxicidade_dia/dia` | `{"data": "dd/mm/aaaa"}` | `{"data": "...", "contagens": {...}, "reports": [...]}` |
| `POST /api/toxicidade_dia/fila` | `{}` | `{"casos": [{"caso", "numero", "data", "estado", "letras", "etiqueta"}, ...]}`: casos em **Revisão manual** por julgamento (falha do robô fica de fora), do mais recente. A tela os mostra como Válidos em Reports por semana. |
| `POST /api/toxicidade_dia/ultimo` | `{}` | `{"limpo": true, "dia": "dd/mm/aaaa", "por": "nome do admin", "quando": "dd/mm/aaaa hh:mm"}` ou `{"limpo": false, "dia": null, "por": "", "quando": null}`. É o **último dia com limpeza completa da equipe**, lido da nuvem (migration 0007). Sem conexão com a equipe: **409 `equipe_nao_conectada`**. Falha de leitura: **503 `nao_consegui_ler`** (ou `limite_de_leituras`). Nunca "não limpo" no lugar de falha. |

A seção lê a nuvem só para esta rota. Nada é gravado, e o módulo dos reports continua sem carregar a nuvem.

### `dia`

`contagens`:
- `total`: reports do dia.
- `revisao`: quantos estão em Revisão manual.
- `por_categoria`: `{categoria: quantidade}` (ver `categoria` abaixo). Categoria sem report não aparece.

Cada item de `reports` (ordenado pelo número do report):

| Campo | Significado |
|---|---|
| `numero` | número do report (texto). Pode aparecer. |
| `resultado` | texto gravado no resultado do report |
| `grupo` | `aprovados`, `smurf`, `sem_prova`, `hack`, `link`, `duplicado`, `revisao` ou `outros` |
| `categoria` | `valido`, `invalido`, `hack`, `smurf`, `hacksmurf`, `revisao`, `erro` ou `analisar` (a regra do Limpar Toxi) |
| `situacao` | o texto do card antigo, por exemplo `Revisão Manual ⚠️`, `válido ✅`, `Inválido - Smurf ❌` |
| `motivo` | motivo gravado (a linha de baixo do card) |
| `hora` | `HH:MM` da última vez que o robô tratou o report; `""` se o dado não tem hora |
| `em_revisao` | `true` se `grupo` é `revisao` (mesma regra do Caso aberto) |
| `caso` | `c_...` do Caso aberto **só** quando `em_revisao` é `true`; senão `null` |

Para abrir o caso: o `caso` é o mesmo id da rota `caso_aberto/caso`. Não é o número do report.

## Não sai daqui

Nick, ID de jogador, Steam, IP, e-mail, link de prova, staff e reportante. Os jogadores não entram na resposta: a seção
só lê o número de jogadores para as letras do caso (via `caso_aberto`). `resultado` e `motivo` passam por uma limpeza:
link vira `[link]`, Steam64 vira `[steam]`, IP vira `[ip]`, e-mail vira `[email]`. Nick no texto do motivo **não é
detectado** (o motivo gravado pelo robô não traz nick hoje; se trouxer, isso precisa de decisão).

## Erros previstos

| Status | Código | Quando |
|---|---|---|
| 400 | `campos_invalidos` | campo a mais ou a menos, ou corpo que não é objeto |
| 400 | `data_invalida` | `data` que não é `dd/mm/aaaa` ou não existe no calendário |
| 503 | `nao_consegui_ler` | qualquer falha de leitura (config, CSV, arquivo de reports). Só o tipo do erro vai ao log |

## Dependências (quem mexe aqui quebra o quê)

- `modulos/toxi/bot/estatisticas.py` (`unificar`, `normalizar_grupo`, `GRUPOS`): regra de agrupamento do CSV.
- `modulos/toxi/bot/arquivo_reports.py` (`carregar`, `combinar`, `NOME_ARQUIVO`): reports arquivados.
- `modulos/toxi/resumo.py` (`categoria_do_status`): categoria do card.
- `modulos/toxi/limpezas_por_dia.py`: a regra do card antiga. **Não é importada aqui**, de propósito: esse módulo puxa
  flet e o Selenium (`toxi_flet` → `bot.scraper`). A cópia de `status_do_item`, `dias` e `do_dia` tem teste que compara com o
  original (`tests/app_unico/test_toxicidade_dia.py`). Mudou o original, muda aqui e o teste acusa.
- `app_unico/secoes/caso_aberto/api.py` (`_visao`, `_caso_id`): id `c_...` e letras. Usa nomes privados da seção; o
  teste de igualdade com `caso_aberto/casos` pega a mudança.
- Front: a tela "Toxicidade do dia" (aba do ToxiCleaner) consome estas três rotas. Mudar formato = avisar o Front.
