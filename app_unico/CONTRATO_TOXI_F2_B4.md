# Contrato Toxi para o Front: F2 (Configurações) e B4 (Limpar/Analisar: resolver report)

Escrito pelo Toxi em 30/11/2026. Só documento: este arquivo não cria rota. O que está marcado **existe** já tem código;
o que está marcado **plano** ainda não tem código e não pode ser usado pela tela antes de ser implementado e testado.

## F2: Configurações (Quantidade máxima e Limite de pontos por jogador)

### Quantidade máxima de reports (plano)
- No Clássico é um campo do **lote**, não uma preferência: não é salvo em `preferencias_user.json`. O novo segue igual.
- Vai no pedido de **Limpar** (ainda não existe, ver B4): `quantidade_maxima`, inteiro de 1 a 1000, ou **ausente/vazio = todos**.
- Valor fora disso: `400 quantidade_invalida`. Nunca vira "todos" em silêncio.

### Limite de pontos por jogador (plano, com dados do Clássico)
- No Clássico: chave `rp_limite` em `preferencias_user.json`. Padrão **100**. Teto absoluto **10000**
  (`modulos/toxi/bot/rp.py`: `LIMITE_PADRAO`, `LIMITE_MAXIMO_ABSOLUTO`).
- No Clássico, valor inválido cai no padrão (`normalizar_limite`). **No novo não será assim**: valor inválido ou fora de
  1..10000 responde `400 limite_invalido`, para a tela avisar em vez de trocar o número sem dizer.
- Rotas planejadas, seção `config_toxi` (ainda não criada):
  - `POST /api/config_toxi/ler` `{}` -> `{"rp_limite": 100, "padrao": 100, "teto": 10000}`. Só leitura.
  - `POST /api/config_toxi/salvar` `{"rp_limite": 100}`: grava só em `preferencias_user.json` deste PC. Não é ação na GC.
    Token `acao` (ação local, por segurança) e **desligado até ser implementado**.

## B4: Limpar / Analisar: resolver cada report

### O que já existe (usar)
- `POST /api/caso_aberto/casos` `{}` -> lista de casos em Revisão manual (`caso`, `numero`, `estado`, `letras`).
- `POST /api/caso_aberto/caso` `{"caso": "c_..."}` -> letras e as opções da decisão (`decisoes`), sempre com `quem_decide`.
- `POST /api/caso_aberto/simular` `{"caso", "decisao", "letras"}` -> o que **aconteceria**, sem executar (`executada: false`).
- `POST /api/toxicidade_dia/dia` `{"data": "dd/mm/aaaa"}` -> cards do dia (B3). `POST /api/toxicidade_dia/ultimo` (B1).
- Ação real já existente, por **`POST /api/acao/preparar`** e **`POST /api/acao/confirmar`**: contrato completo em
  `app_unico/CONTRATO_8C.md`. Tipo `toxi.punir`. Hoje responde **501** (`acao_real_desligada`) até a chave do PC.

### Como a tela resolve um report (plano, via `toxi.punir`)
- Cada report é resolvido sozinho: `caso` (o `c_...` opaco, nunca o número), `decisao` e `letras`, com o corpo completo de
  `CONTRATO_8C.md`. O `caso` é o do report da fila; o alvo sai do Python, não da tela.
- Decisões por letra (`"A": "2"`) ou para todas (`"ban"`). Só o resultado do report: `"invalido"` ou `"insuficiente"`
  (grava o Resultado, sem punir). `"nada"` não entra em decisão: a letra que fica de fora não vai em `letras`.
- Válido e "Sem decisão" **não geram ação**: a tela só mostra o estado. (Confirmar com o Garga antes de ligar.)
- Motivo, prova, descrição, staff e alerta vêm de `dados` (oito campos de texto, com `motivo_ban`; ver CONTRATO_8C). `staff` é obrigatório: sem ele nada sai.
- **Limpar em lote**: um report por confirmação (`preparar` + `confirmar` por report). O lote para no **primeiro erro ou
  dúvida** e a tela mostra qual report parou. Nada de confirmar vários de uma vez.
- Motivos e tipos vêm do catálogo do motor: `POST /api/punir/catalogo` (níveis 1..5 e `ban`, tipos da lista fechada
  `core.MOTIVOS_PUNICAO`, alertas de `alertas.ALERTAS`). A tela não inventa valor fora dessa lista.

### Estados que a tela precisa mostrar
- `501 acao_real_desligada`: a ação está desligada neste PC. Mostrar como indisponível, sem tentar de novo.
- `409` (`ficha_velha`, `ficha_mudou`) e `401 pedido_vencido`: preparar de novo. `409 caso_nao_consegui_ler`: não simula.
- `bloqueado: true` no `preparar`: mostrar o `resumo` e não deixar confirmar (é a conferência, não erro).

### O que NÃO está pronto (não usar ainda)
- Nada de Analisar/Limpar **ligado à GC**: a leitura do report ao vivo (página do site) e o clique em Notificar/Salvar
  para o lote estão no caminho do Garga e passam pelo Cyber antes do commit. Até lá, tudo acima responde 501 ou é simulação.
- `toxi.resultado` (gravar Resultado sem punição, do Clássico) ainda não tem caminho no app: o Garga cria e passa pelo Cyber.
  Por ora, o Resultado sai só pelo `decisao` `"invalido"`/`"insuficiente"` do `toxi.punir`.

## Estado em 30/11/2026 (retomada: o que o código tem agora)

- **F2 (existe, sem rota):** `lote_limpar.validar_quantidade(valor)`. Ausente/vazio = todos (`None`). Inteiro 1..1000.
  Qualquer outro valor (inclusive `0`, `true`, texto `"5"`, `1.5`) levanta `400 quantidade_invalida`.
  Quando a rota de Limpar existir, o pedido terá `quantidade_maxima` e ela passa por esta função.
- **B4 (existe, sem rota e sem ação):** `lote_limpar.rodar_lote(casos, quantidade, resolver)`. Resolve um report por vez,
  na ordem da fila, e para no **primeiro** resultado com `ok` falso, `duvida` verdadeira, resposta fora do formato ou exceção.
  Devolve `{"feitos", "parou_em", "motivo"}`. Exceção vira só `erro:<tipo>`. Cada report é chamado uma vez.
  O `resolver(caso)` ainda não existe: ele é o preparar+confirmar de `toxi.punir` (CONTRATO_8C.md) mais a leitura ao vivo.
- **Não existe ainda (não usar na tela):** rota de Limpar/lote, `config_toxi/*`, leitura ao vivo do report (do Garga) e
  `toxi.resultado` (do Garga). Nenhum deles está ligado nem chamado.
- Testes: `tests/app_unico/test_lote_limpar.py` (F2 e B4, cada um falha sem a proteção).

## Limpar em lote (rota criada em 30/11, DESLIGADA)

Seção `limpar_lote` (`secoes/limpar_lote/api.py`). Todas `POST` JSON em `/api/limpar_lote/<rota>`, com o token `ler`
(planejar) ou `acao` (rodar), como as demais rotas.

### `planejar` (ler, só leitura) — ATIVA
- Corpo: `{"quantidade_maxima": null}` ou `{"quantidade_maxima": 1..1000}`. Campo a mais ou a menos = 400 `campos_invalidos`.
- `null`, vazio ou ausente = todos. Qualquer outro valor (0, 1001, texto, `true`, decimal) = 400 `quantidade_invalida`.
- Resposta 200:
  `{"quantidade_maxima": null|n, "total": n, "nao_consegui_ler": n, "fila": [{"caso": "c_...", "numero": "186184", "letras": ["A","B"]}]}`
  - `fila` está na ordem da lista de casos em revisão e já cortada pela quantidade.
  - `total` conta só os casos lidos; `nao_consegui_ler` conta os que não têm jogadores de 1 a 6. Esses ficam fora da fila.
  - Sem nick, ID de jogador, Steam ou link.
- Não age, não grava, não lê o site ao vivo.

### `rodar` (ação) — DESLIGADA (501)
- Corpo: `{"quantidade_maxima": ...}` (mesma validação do `planejar`; a validação vem antes do 501).
- Sempre `501 acao_real_desligada` enquanto o Cyber não liberar e a chave por PC não estiver ligada. A função não age.
- Mesmo com a chave, o lote **não** é executado pelo servidor. Motivo: cada report tem a sua confirmação do staff.

### Como a tela percorre o lote (quando liberado)
1. `planejar` com a quantidade escolhida. Mostrar a `fila`.
2. Para cada `caso` da fila, na ordem: `POST /api/acao/preparar` (toxi.punir, CONTRATO_8C.md), mostrar o resumo e pedir
   a confirmação do staff; depois `POST /api/acao/confirmar` com o texto exato.
3. Parar no **primeiro** erro ou dúvida: qualquer `4xx`/`5xx` (exceto `pedido_vencido`/`ficha_velha`/`ficha_mudou`,
   que pedem preparar de novo para esse mesmo report), `bloqueado: true`, `502 resultado_incerto`, `501`, ou o staff
   cancelar. Os reports seguintes **não** são chamados. Mostrar qual `caso` parou e o motivo.
4. Nunca reaproveitar um `ok` de um report em outro. Cada report tem o seu `preparar` e o seu `confirmar`.

### Erros desta seção
| Status | Código | Quando |
|---|---|---|
| 400 | `campos_invalidos` | campo a mais, a menos ou corpo que não é objeto |
| 400 | `quantidade_invalida` | fora de null ou 1..1000 |
| 501 | `acao_real_desligada` | `rodar` (sempre, por enquanto) |
| 503 | `nao_consegui_ler` | leitura dos reports falhou (vem de `caso_aberto`) |

### Testes
`tests/app_unico/test_limpar_lote_rota.py` (planejar, quantidade, campos, `rodar` 501 sem agir) e
`tests/app_unico/test_lote_limpar.py` (validação e parada do lote). Ambos com fontes falsas, sem navegador nem GC.
