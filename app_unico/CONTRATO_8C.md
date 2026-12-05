# Contrato do passo 8c (ação real de toxi.punir) para o Front

**Estado: LIGADO no código (29/11/2026, ordem do Celso), só para `toxi.punir`.** Cada PC ainda precisa da chave no
registro: o padrão é o app novo (30/11/2026). Com a volta de emergência ao Clássico, `preparar` e `confirmar` respondem
`501 acao_real_desligada` e a tela manda usar o Clássico. Voltar: `voltar_punir_ao_classico.bat`.

## Rotas

Todas `POST` JSON em `/api/acao/...`, com o token que o servidor já exige:

| Rota | Token | Corpo |
|---|---|---|
| `/api/acao/preparar` | `ler` | pedido (abaixo, sem `confirmacao`) |
| `/api/acao/confirmar` | `acao` (uso único, vem da resposta de `preparar`) | pedido + `"confirmacao"` |

Nenhum campo a mais é aceito. Campo desconhecido (ex.: `report`, `steam`, `alvo`, `nick`, `id`) é `400 campos_invalidos`.

## Corpo do pedido

```json
{
  "tipo": "toxi.punir",
  "caso": "c_...",
  "decisao": "2",
  "letras": ["A", "B"],
  "dados": {"motivo_id": "4", "prova": "https://...", "descricao": "...", "staff": "Celso", "alerta": ""}
}
```

- `caso`: o id opaco do Caso aberto (`c_` + 22 caracteres). Nunca o número do report.
- `decisao`: uma das duas formas.
  - **Por letra**: `{"A": "2", "B": "ban"}`. As chaves são exatamente as de `letras`.
  - **Para todas as letras**: uma string (ex.: `"ban"`).
  - **Só o resultado do report**: `"invalido"` ou `"insuficiente"`. Grava o Resultado (Inválido/Insuficiente) e nada mais.
  - Valores de punição: `"alerta"`, `"1"` a `"5"` (C1 a C5), `"ban"`. **`"nada"` não entra em decisão**: a letra que fica
    de fora simplesmente não vai em `letras`.
- `letras`: lista sem repetição, só letras do caso (`A` a `F`).
- `dados`: obrigatório, exatamente estes oito campos, todos texto (até 2000 caracteres):
  - `motivo_id`: motivo da punição (id do site). Obrigatório para cartão ou alerta; o ban não usa.
  - `prova`: um ou mais links `http(s)://` separados por espaço. Obrigatório para punição; não é usado no Inválido.
  - `descricao`: texto da punição. Pode ir vazio (vira "Toxicidade").
  - `staff`: nome de quem decide. **Obrigatório**: sem ele o Resultado não sai e nada é aplicado.
  - `alerta`: tipo da mensagem de alerta (chave de `alertas.ALERTAS`). Só para letra em `alerta`. Vazio = o padrão do motivo.
  - `motivo_ban` (sétimo campo, sempre presente): com `"ban"` na decisão, um valor de `motivos_ban` do
    `punir/catalogo` (padrão da tela: `Comportamento Tóxico`); sem ban, `""`. Erros 400: `motivo_ban_obrigatorio`,
    `motivo_ban_invalido`, `motivo_ban_sem_ban`. Detalhe no fim do `CONTRATO_PUNIR.md`.
  - `avisar_denunciante`: `"sim"` ou `""` (vazio = não avisar). Com `"sim"`, o denunciante entra como conta extra `R`
    (ver "Alerta ao denunciante" abaixo). Qualquer outro valor é `400 dados_invalidos`.

## Alerta ao denunciante (`avisar_denunciante` = "sim")

- Entra como conta **`R`** do pedido, além das letras do caso. Nunca aparece em `letras` nem em `decisao`.
- O denunciante é o `reportante` salvo no registro do report (só o ID; o arquivo não guarda o nick). A página ao vivo é
  lida pelo "Perfil do Reportante" (ID e nick, se a página mostrar).
- `resumo.letras` ganha a linha `{"letra": "R", "salvo": {"id", "nick"}, "pagina": {"id", "nick"}, "bate": ...}`.
  - `bate` da letra R é `true` só se o ID salvo e o ID da página são iguais e não vazios. **O nick não entra** (o salvo
    não tem nick): ele aparece só para conferência do staff.
  - Denunciante salvo vazio, página sem denunciante ou ID diferente = `bate: false` = `bloqueado: true` (nunca avisar na dúvida).
- Recusa (409, sem token, sem alerta e sem punição):
  - `denunciante_sem_punicao`: decisão `"invalido"` ou `"insuficiente"` com `"sim"`.
  - `denunciante_reportado`: o denunciante também é um dos reportados (ID salvo ou da página).
  - `denunciante_ja_avisado`: o denunciante já foi avisado neste report.
- O alerta do denunciante usa a mesma mensagem da Análise ("Denúncia bem-sucedida"). O `payload` do motor é o da
  Análise: `alertar_reportante` true e `reportante_id` = ID do R. Sem `"sim"`, `reportante_id` vai vazio.
- Ler a conta R na página (`ler_alvo`, `ler_conta`) é conferido e gravado como as letras; falha antes do clique = nada gravado.

## Passo 1: `preparar`

Lê o site AO VIVO (só leitura) e compara com a ficha salva. Resposta **200**:

```json
{"token": "...", "expira_em": 1234567890, "resumo": { ... }}
```

Ou, se qualquer diferença apareceu, **sem token**:

```json
{"bloqueado": true, "resumo": { ... }}
```

O `resumo` (é o que a tela mostra e o que o staff confere antes de confirmar):

```json
{
  "numero": "186184",
  "numero_na_pagina": "186184",
  "letras": [
    {"letra": "A", "salvo": {"id": "123", "nick": "fulano"}, "pagina": {"id": "123", "nick": "fulano"}, "bate": true},
    {"letra": "B", "salvo": {"id": "456", "nick": "beltrano"}, "pagina": {"id": "", "nick": ""}, "bate": false}
  ],
  "dados": { "motivo_id": "4", "prova": "...", "descricao": "...", "staff": "Celso", "alerta": "" }
}
```

- `bate`: `true` só se o ID **e** o nick batem. `false` em qualquer diferença (ou se a página não mostrou a letra).
- `numero_na_pagina`: o número que a página mostra agora. Se for diferente de `numero`, o bloqueio é certo.
- `bloqueado: true` significa: há diferença, a tela mostra o `resumo` e **não há o que confirmar**. Não é erro.
- Nick e ID aparecem aqui porque é a tela de conferência do staff. Eles não vão para log nem para o `resumo` de outro caso.

## Passo 2: `confirmar`

Corpo igual ao do preparar + `"confirmacao": "Entendo que não pode ser desfeita"` (texto exato). O token `acao` é de uso
único e vale 120 s. Resposta **200**:

```json
{"executada": true, "estado": "feito"}
```

Se a mesma ação já estava reservada ou feita (outra aba, outro clique): `{"executada": false, "estado": "...", "hora": "HH:MM"}`.

## Códigos de erro

Todos com corpo `{"erro": "<codigo>"}`. Nenhum traz nick, ID, Steam, report ou prova.

| Status | Código | Quando | O que a tela faz |
|---|---|---|---|
| 400 | `campos_invalidos` | campo a mais ou a menos | corrigir o corpo |
| 400 | `caso_invalido` | `caso` que não é `c_...` | recarregar a lista de casos |
| 400 | `letras_invalidas` | lista vazia, repetida ou com não-letra | corrigir |
| 400 | `letra_invalida` | letra que o caso não tem | corrigir |
| 400 | `decisao_invalida` | decisão fora da lista, ou `nada` por letra | corrigir |
| 400 | `dados_invalidos` | `dados` com campo faltando/sobrando, ou texto grande | corrigir |
| 400 | `confirmacao_ausente` | texto de confirmação diferente | pedir o texto certo |
| 401 | `pedido_vencido` | passou de 120 s | preparar de novo |
| 403 | `pedido_diferente` | corpo do confirmar difere do preparado | preparar de novo |
| 404 | `caso_nao_encontrado` | caso saiu de revisão | voltar à lista |
| 409 | `aguarde_15s` | outra ação foi aceita há menos de 15 s | aguardar |
| 409 | `outra_acao_em_andamento` | há uma execução agora | aguardar |
| 409 | `conta_punida_ha_pouco` | conta já aceita há menos de 30 min | não repetir |
| 409 | `conta_ja_punida_neste_report` | conta já punida neste report | não repetir |
| 409 | `ficha_velha` | leitura do site com mais de 5 min | preparar de novo |
| 409 | `ficha_mudou` | o site ou a ficha mudou entre preparar e confirmar | preparar de novo e reconferir |
| 409 | `alvo_nao_conferido` | a página não bate com o alvo na hora de executar | reconferir no site |
| 409 | `nada_aplicado` | nada foi gravado (ex.: sem staff, perfil em uso antes do 1º clique) | pode tentar de novo |
| 409 | `denunciante_sem_punicao` | `avisar_denunciante` = sim com Inválido/Insuficiente | desmarcar o aviso |
| 409 | `denunciante_reportado` | o denunciante também é reportado | desmarcar o aviso e conferir o report |
| 409 | `denunciante_ja_avisado` | o denunciante já foi avisado neste report | desmarcar o aviso |
| 409 | `sem_ficha` / `sem_report` / `conta_sem_identificador` | ficha incompleta ou inválida | não tem ação; ver o caso |
| 502 | `resultado_incerto` | algo pode ter sido gravado | **não repetir**: conferir no site; o registro guarda como incerto |
| 503 | `leitura_indisponivel` | não foi possível ler a página (navegador, login, perfil em uso) | tentar mais tarde |
| 503 | `registro_indisponivel` | registro de ações não lido | tentar mais tarde |
| 501 | `acao_real_desligada` | PC sem a chave, ou outro tipo de ação | mostrar só a simulação |

## Regras para a tela

- **Incerto é do staff.** `resultado_incerto` (502) e a ação marcada como incerta **não se repetem sozinhos**. A tela
  mostra o aviso e manda conferir no site. A resolução (`registro.resolver`) é outro fluxo, ainda desligado.
- `bloqueado: true` não é erro: é a divergência entre o site e a ficha. A tela mostra o `resumo` com as linhas `bate: false`.
- O Resultado do report sai no fim, uma vez. Se uma punição falhou antes, o Resultado **não** sai (o staff conclui à mão).
- Um pedido por vez no servidor: uma segunda confirmação enquanto outra roda recebe `outra_acao_em_andamento`.

## Ainda não é verdade (não testado)

- Nada rodou na GC real. Seletores, a página do report com vários jogadores, o nick na página do jogador e o login pelo
  navegador do app só foram simulados (`tests/app_unico/test_caminho_novo.py`, com motor e página falsos).
- A leitura ao vivo abre o perfil do app (mesma trava do motor). Se o staff não estiver logado, a leitura espera o login
  até 10 min e depois responde `leitura_indisponivel`.
- O alerta com tipo escolhido segue como está no motor. O alerta ao denunciante (`avisar_denunciante`) só foi simulado
  (testes com motor falso); a página real do denunciante e o nick dele ainda não foram lidos na GC.

## Report aprovado (30/11, decisão 19)

`caso` pode ser de um report **aprovado** ou em Revisão manual (`report_vivo/pendentes`). Todas as conferências são as
mesmas: ficha salva x página ao vivo, cabeçalho e letras na hora, e o motor só grava com o report pendente no site.
