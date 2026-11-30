# Caso aberto (passo 8b): só leitura e simulação

Seção `app_unico/secoes/caso_aberto/`. Contrato geral: `app_unico/LEIAME.md`.

**Nada aqui age sobre jogador ou report.** Não pune, não grava, não devolve RP (a presença, abaixo, é o único envio) e não chama o registro de ações nem o fluxo do 8a.
`ROTAS_AGIR = {}`. A ação real é o passo 8c, em `app_unico/acoes_fluxo.py`, só depois da revisão do Cyber.

## O que é um caso aberto

Um report salvo no grupo **Revisão manual** (aguarda a decisão do staff). Os jogadores viram **letras A a F**, na ordem
do registro, no máximo 6. Caso sem jogadores lidos, ou com mais de 6, sai `estado: "nao_consegui_ler"`: nada é inventado.

Fonte: só leitura de dados locais já salvos (`reports_arquivo.jsonl` e o CSV de histórico, na pasta de logs do ToxiBot).
Se o CSV não existir, a seção NÃO o cria (o `storage` criaria). Sem config: 503 `config_indisponivel`.

## Rotas (todas `ROTAS_LER`, POST, token `ler`)

| Rota | Corpo | Resposta |
|---|---|---|
| `POST /api/caso_aberto/casos` | `{}` | `{"casos": [ {caso, numero, estado, letras}, ... ]}` |
| `POST /api/caso_aberto/caso` | `{"caso": "c_..."}` | `{caso, numero, estado, letras, decisoes, quem_decide}` |
| `POST /api/caso_aberto/simular` | `{"caso": "c_...", "decisao": "...", "letras": ["A", ...]}` | `{caso, numero, executada: false, decisao, itens, aviso, quem_decide}` |

- `caso`: id opaco `c_` + 22 caracteres, criado no Python com um segredo do processo. Muda a cada abertura do app e
  não revela o número do report. **O número do report nunca é aceito como `caso`** (400 `caso_invalido`).
- `numero`: o número do caso (report), para a tela mostrar. Só isso identifica o caso na tela.
- `estado`: `"ok"` ou `"nao_consegui_ler"`.
- `letras`: `["A", "B"]` etc. Nada além disso identifica o jogador.
- `decisoes`: `[{valor, texto}]`: `nada`, `alerta`, `1`..`5` (C1..C5), `ban`, `sem_decisao`.
- `decisao` (na simulação): um dos `valor` acima. `letras`: lista sem repetição, só letras do caso.

### Presença (só aviso)

| Rota | Corpo | Resposta |
|---|---|---|
| `POST /api/caso_aberto/presenca` | `{"caso": "c_..."}` | `{caso, aviso}` |
| `POST /api/caso_aberto/presenca_sair` | `{"caso": "c_..."}` | `{caso}` |

Marca/tira a presença deste admin no report (`toxigarga_core/history/presenca.py`). O servidor tira o número do caso; sem
número de report não chama. `aviso` vazio só quando a nuvem respondeu que não há mais ninguém; falha é "não deu para
saber". Nunca libera nem bloqueia nada. O nome do outro admin só vai para a tela, nunca em log. A tela bate ao abrir o
caso e a cada 45 s, e sai ao trocar de caso ou tela; ao parar, o servidor tira o que sobrou (até 3 s). Melhor esforço: no
que falhar, a presença vence em 150 s.

### Itens da simulação

Cada letra escolhida vira um item:

```json
{"letra": "A", "decidir": "C2", "punir": "aplicaria C2", "devolver_rp": "Punido", "recebe_devolucao": false}
```

- `punir`: `"não pune"` (nada), `"aplicaria <texto>"` (alerta, cartão, ban), `"não aplica nada (ainda sem decisão)"` (sem decisão).
- `devolver_rp`: `Reportado` (nada: recebe a devolução), `Punido` (alerta, cartão ou ban: nunca recebe) ou
  `Sem decisão` (sem devolução sugerida). A regra é `modulos/toxi/decisao.py`, a mesma da Análise.
- `recebe_devolucao`: `true` só para `Reportado`.

### Aviso

`aviso` diz que nada foi punido nem gravado, e que o 8c reconfere no site o cabeçalho `ANALISANDO REPORT ID` antes de qualquer
ação real. `quem_decide` é sempre `"Quem decide é o staff."`. Não há sugestão de IA nesta seção: a tela mostra só texto.

## Erros previstos (todos com corpo `{"erro": "<codigo>"}`)

| Status | Código | Quando |
|---|---|---|
| 400 | `campos_invalidos` | campo a mais **ou** a menos (ex.: `numero`, `steam`, `alvo`, `report`). Nunca é ignorado |
| 400 | `caso_invalido` | `caso` que não é um id `c_...` (inclui número de report) |
| 400 | `decisao_invalida` | decisão fora da lista |
| 400 | `letras_invalidas` | lista vazia, não-lista, repetida ou com não-texto |
| 400 | `letra_invalida` | letra que o caso não tem |
| 404 | `caso_nao_encontrado` | id que não está na lista atual (o report saiu de revisão, ou o app reabriu) |
| 409 | `caso_nao_consegui_ler` | simulação de caso sem letras |
| 503 | `config_indisponivel` | `config.json` ausente ou inválido |
| 503 | `dados_ilegiveis` | falha ao ler o histórico (só o tipo da exceção vai ao log) |

## Logs

Só a simulação loga, em INFO: `caso=<id opaco> letras=<AB...> decisao=<valor>`. Nunca nick, ID de jogador, Steam, IP ou número
de report. Erro de leitura loga só o tipo da exceção.
