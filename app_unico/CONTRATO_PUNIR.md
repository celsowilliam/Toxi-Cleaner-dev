# Contrato: tela Punir (Garga e Painel de Smurf), itens D1 e D2

Rotas `POST /api/punir/<rota>`, token `ler`. A ação real usa `/api/acao/preparar` e `/api/acao/confirmar`.
**Hoje a ação responde `501 acao_real_desligada`** (`garga.punir` e `smurf.punir` ainda não estão ligados: faltam a
revisão do Cyber e a ordem do Celso). A tela já pode montar o formulário e mostrar o rascunho como simulação.

## `catalogo` (corpo `{}`)

```json
{"modalidades": [{"id": "smurf", "nome": "...", "explicacao": "...", "tipo": "smurf.punir",
                  "campos": ["principal", "smurfs", "..."], "campos_do_par": ["marca", "..."]}],
 "niveis": [{"valor": "1", "rotulo": "1 (3 dias)"}], "nivel_ban": "ban", "nivel_padrao": "2",
 "motivos": [{"valor": "23", "rotulo": "Mau uso do chat (voice)"}],
 "alertas": [{"chave": "padrao", "nome": "...", "assunto": "...", "texto": "..."}],
 "admin_id": "123", "max_contas": 12}
```

Os "tipos" Chat, Chat voice etc. são os `motivos`. Níveis C1 a C5 = `niveis`; Ban = `nivel_ban`.
`nivel_padrao` só pré-seleciona na tela: o corpo sempre manda o nível escolhido.

## `rascunho`

Corpo comum: `modalidade`, `admin_id` (só dígitos, obrigatório), `invisivel` (bool, opcional). Campos a mais = 400.
Contas: ID da GC, Steam64 ou URL (perfil da GC ou painel). Listas de contas: texto separado por espaço, vírgula ou linha.

| modalidade | campos | observações |
|---|---|---|
| `smurf` | `principal`, `smurfs`, `obs_principal`, `obs_smurfs`, `nivel`, `principal_inativa` | inativa = alerta: cartão 1 sem tirar reputação |
| `smurf_sem_punicao` | `principal`, `smurfs`, `obs_principal`, `obs_smurfs` | principal só recebe observação |
| `inversao` | `conta_atual`, `contas_novas`, `observacao`, `nivel`, `principal_inativa` | |
| `compartilhamento` | `contas`, `observacao`, `nivel` | |
| `toxicidade` | `reportante`, `partida` (opcional), `motivo_id`, `descricao`, `prova`, `jogadores: [{conta, nivel}]` | nível por jogador, aceita `ban` |
| `alerta` | `alerta`, `assunto`, `texto`, `contas` | `assunto` e `texto` vazios = padrão; editar exige os dois |

**Do par aberto no Smurf** (`origem: "par"`, modalidades `smurf` e `smurf_sem_punicao`): `marca` (vem de
`/api/smurf/par_estado`), `principal` (letra), `smurfs` (letras), `nivel`, `principal_inativa`, `so_observacao`.
Nenhum Steam vai no corpo. `so_observacao` = smurf banida e principal só com observação (a resposta volta como
`smurf_sem_punicao`). "Não punir" (marcar "Não" no EMAC) é outra ação, ainda não existe.

Resposta:

```json
{"caso": "c_...", "tipo": "smurf.punir", "modalidade": "smurf", "decisao": "aplicar", "letras": ["A", "B"],
 "contas": [{"letra": "A", "papel": "smurf", "entrada": "100002", "acao": "Banir (permaban automático)"},
            {"letra": "B", "papel": "principal", "entrada": "100001", "acao": "Cartão 2 (10 dias)"}],
 "textos": {"obs_principal": "", "obs_smurfs": ""}, "avisos": [], "validade_s": 1800}
```

As letras seguem a ordem em que o robô grava. Erros 400: `modalidade_invalida`, `origem_invalida`, `campos_invalidos`,
`campo_invalido`, `admin_invalido`, `conta_invalida`, `conta_repetida`, `contas_vazias`, `contas_demais`,
`principal_vazia`, `principal_invalida`, `smurf_vazia`, `principal_e_smurf`, `conta_atual_invalida`,
`conta_nova_vazia`, `nivel_invalido`, `motivo_invalido`, `descricao_vazia`, `prova_vazia`, `reportante_invalido`,
`partida_invalida`, `jogadores_invalidos`, `alerta_invalido`, `mensagem_incompleta`.
Erros 409 (do par): `par_mudou`, `leitura_em_andamento`, `leitura_velha`, `conta_nao_lida`, `admin_nao_lido`,
`smurf_ja_banida`, `principal_invalida`, `smurf_invalida`, `nivel_invalido`, `modalidade_nao_confere`,
`pedido_invalido`.

## Ação (quando ligada)

`preparar`: `{"tipo": <tipo do rascunho>, "caso": <caso>, "decisao": "aplicar", "letras": <letras do rascunho>}`.
`confirmar`: o mesmo + `"confirmacao": "Entendo que não pode ser desfeita"`. Mesmas respostas e erros do
`CONTRATO_8C.md`. O `resumo` do preparar traz, por letra, o nick e o ID **lidos ao vivo**, a ação e a modalidade;
estes dois tipos nunca respondem `bloqueado` (o que não bate vira erro). `409 mesma_steam`: duas contas do pedido têm a mesma Steam (parar). Formato exato no fim deste arquivo.

## `andamento` (corpo `{}`)

Enquanto o `confirmar` não responde, a tela consulta:

```json
{"estado": "executando", "caso": "c_...", "mensagem": "",
 "alvos": [{"letra": "A", "estado": "concluido", "detalhe": "Feito"}], "alertas": []}
```

No Alerta, cada conta enviada ganha `"print": "<link>"` no alvo e uma linha em `alertas` (formato no fim).
`estado`: `parado`, `executando`, `feito`, `erro`. Por letra: `pendente`, `executando`, `concluido`, `ignorado`,
`falhou`, `interrompido`.

# Garga > Registros (F1/F7) e Configurações do Garga (F8)

## `registros` (corpo `{}`), só leitura dos arquivos deste PC

```json
{"admin_id": "123", "placar": {"smurfs": 3, "principais": 1, "corrigido": false},
 "planilhas": ["Celso", "..."], "planilha": "Celso", "lido_em": "14:05",
 "smurf": {"total_links": 40, "links": [LINHA], "sessao": [LINHA]},
 "toxicidade": {"total_links": 12, "links": [LINHA], "sessao": [LINHA],
                "resumo": {"punidos": 2, "banidos": 1, "alertas": 4,
                           "por_nivel": {"1": 1, "2": 1, "3": 0, "4": 0, "5": 0, "ban": 1, "sem": 0}}}}
```

`LINHA`: `{"id", "tipo", "status", "data": "dd/mm/aaaa hh:mm:ss", "nivel": "3 (30 dias)" | "Banido" | "",
"prova": "https://..." | "", "perfil": "https://beta.gamersclub.com.br/player/<id>"}`. Mais novo primeiro; `links` traz
no máximo 500. `sessao` = desde que o app abriu. `placar: null` = sem ID Admin salvo. Erro `503 nao_consegui_ler`:
mostrar o erro, nunca zero.

`incertas`: punições sem report sem resultado confirmado, de qualquer dia, a mais nova primeiro:
`{"id", "tipo", "modalidade": "smurf", "dia": "30/11/2026", "letras": ["A", "B"], "desde": "30/11 14:05"}`. A tela
mostra com o aviso "confira no site" (não há botão de resolver). `null` = não consegui ler o registro.

Tela antiga: Smurf tem as abas Nuvem (placar, atualizar, Corrigir número, planilha e Enviar), Sessão e Links;
Toxicidade tem Resumo, Sessão e Links.

## `log` (corpo `{}` ou `{"linhas": 1 a 500}`)

`{"texto": "...", "existe": true}`: fim do `garga_system.log`, com os segredos mascarados.

## Ainda não existem (a tela mostra desligado)

"Atualizar" com a nuvem é a ação `nuvem` abaixo (desligada). Modo fantasma salvo, planilha escolhida, pasta dos logs e
código da equipe são as rotas `config_garga` (ligadas: valem só neste PC).

# Corrigir número, Atualizar com a nuvem, Enviar e Marcar no EMAC (hoje `501` na ação: mostrar como simulação)

`POST /api/punir/rascunho_escrita` (só valida e lê):

| corpo | `foto` na resposta |
|---|---|
| `{"acao": "placar", "admin_id": "123", "smurfs": 5}` | `{"atual": 7, "novo": 5}` |
| `{"acao": "nuvem", "admin_id": "123"}` | `{"smurfs": 7, "principais": 1}` (o número deste PC agora) |
| `{"acao": "planilha", "admin_id": "123", "planilha": "Celso"}` | `{"planilha", "total", "ja_enviado": int ou null}` |
| `{"acao": "emac", "marca": "<de /api/smurf/par_estado>", "resposta": "sim" ou "nao", "invisivel": false}` | `{"steam_a", "steam_b", "resposta", "rotulo"}` |

Resposta: `{"caso", "tipo": "garga.placar" | "garga.planilha" | "emac.marcar", "decisao": "aplicar", "letras": ["A"],
"foto"}`. Depois, o mesmo `preparar` e `confirmar`; o `andamento` traz a mensagem final. Erros: `acao_invalida`,
`campos_invalidos`, `admin_invalido`, `numero_invalido`, `planilha_invalida`, `resposta_invalida` (400);
`nada_para_enviar`, `par_mudou`, `sem_par_do_emac`, `par_ja_decidido`, `placar_corrigido` (409: o número de hoje foi
corrigido à mão e a nuvem não é consultada). A ação `nuvem` usa o tipo `garga.placar`; depois dela, releia
`punir/registros`. Estas escritas não entram na trava de 30 min por conta (só na de 15 s).

"Não punir" do Painel = ação `emac` com `"nao"`. No antigo, depois de punir um par com todas as smurfs concluídas, o
app marca "Sim" sozinho; no app novo ainda não (o staff pede a marcação).

# Configurações do Garga (F7/F8): seção `config_garga` (ligada, só neste PC; token `ler`)

| rota | corpo | resposta |
|---|---|---|
| `ler` | `{}` | `{"invisivel": true, "admin_id": "123", "planilha": "Celso", "planilhas": [...], "equipe": {"conectada": true, "gcid": "12345", "nome": "..."}}` |
| `salvar` | um ou mais de `invisivel` (bool), `admin_id` (dígitos, sem zero à esquerda), `planilha` (da lista) | o mesmo de `ler`, sem `equipe` |
| `abrir_logs` | `{}` | `{"aberta": true}` |
| `equipe_conectar` | `{"codigo": "", "gcid": "12345", "nome": "..."}`; `codigo` = código ou string `TG1.`; vazio mantém o atual | `{"equipe": {...}}` |
| `equipe_desconectar` | `{"confirmar": true}` | `{"equipe": {...}}` |

`invisivel` é o Modo Fantasma salvo (padrão ligado, como no antigo): a tela usa esse valor no campo `invisivel` do
rascunho. O campo do código é senha e a tela o limpa depois de enviar; ele nunca volta na resposta.
Erros: 400 `campos_invalidos`, `campo_invalido`, `admin_invalido`, `planilha_invalida`, `identidade_invalida`,
`codigo_invalido`, `codigo_vazio`, `confirmacao_ausente`; 409 `servidor_nao_configurado`, `codigo_recusado`;
503 `nao_consegui_ler`, `nao_consegui_gravar`, `nao_consegui_abrir`, `sem_internet`, `nao_consegui_conectar`.

# B4: report ao vivo (`report_vivo`) e Resultado (`toxi.resultado`), ligados (decisão 19)

| rota | corpo | resposta |
|---|---|---|
| `report_vivo/pendentes` | `{"data": "dd/mm/aaaa"}` | `{"data", "reports": [{"numero", "caso", "grupo": "aprovados" ou "revisao"}]}` (não abre navegador) |
| `report_vivo/ler` | `{"caso": "c_..."}` | `{"caso", "numero", "situacao": "pendente" / "resolvido" / "duvida", "jogadores": [{"letra", "id", "nick"}], "reportante": {"id", "nick"}, "tipo", "modo_jogo", "partida", "descricao", "provas", "links": [], "lido_em"}` |

`ler` **abre o navegador** (pode esperar o login do staff por até 10 min): chamar só quando o staff pede aquele report,
um por vez, nunca em lote automático nem ao abrir a tela. Só com `situacao: "pendente"` a tela oferece resolver.
Erros: 400 `campos_invalidos`, `data_invalida`, `caso_invalido`; 404 `caso_nao_encontrado`; 409 `report_nao_confere`,
`caso_nao_consegui_ler`; 503 `leitura_indisponivel`, `dados_ilegiveis`.

**Resolver só o Resultado**: `preparar` com `{"tipo": "toxi.resultado", "caso", "decisao": "invalido" ou
"insuficiente", "letras": <todas as da leitura>, "dados": {"staff": "...", "obs": ""}}`; `confirmar` igual, mais
`confirmacao`. `resumo`: `{"numero", "resultado", "comentario", "letras": [{"letra", "id", "nick"}], "dados"}`;
`bloqueado: true` se os jogadores da página diferem dos salvos. Erros: 409 `staff_vazio`, `report_resolvido`,
`report_em_duvida`, `report_nao_confere`, `resultado_recusado`, mais os do fluxo. Não clica em "Notificar report
inválido". **Punir** a partir daqui é o `toxi.punir` (`CONTRATO_8C.md`), com o mesmo `caso`: vale para `aprovados` e
`revisao`. As letras são a posição do jogador na ficha salva (a mesma ordem da página; diferente = `bloqueado`).
Ficha sem jogadores salvos: 409 `caso_nao_consegui_ler`; jogador sem ID: 409 `jogador_sem_id`.

# `garga.punir` e `smurf.punir`: formato exato de preparar, confirmar e andamento (`caminho_garga.py`)

Hoje os dois respondem `501 acao_real_desligada`. Tokens e cabeçalhos: como no `CONTRATO_8C.md`.

## `POST /api/acao/preparar` (token `ler`)

Corpo, sem nenhum campo a mais (não há `dados`): `{"tipo": str, "caso": str, "decisao": "aplicar", "letras": [str]}`,
com TODAS as letras do rascunho. Abre o navegador para ler as contas (pode demorar e esperar login).

Resposta 200: `{"token": str, "expira_em": número, "resumo": RESUMO}`. Não existe `bloqueado` nestes tipos.

`RESUMO`:

| chave | tipo | valor |
|---|---|---|
| `modalidade` | str | `smurf`, `smurf_sem_punicao`, `inversao` (smurf.punir); `compartilhamento`, `toxicidade`, `alerta` (garga.punir) |
| `nome` | str | nome da modalidade para mostrar |
| `rascunho` | str | o mesmo `caso` (`c_...`) |
| `admin_id` | str | dígitos |
| `avisos` | lista de str | pode vir vazia |
| `textos` | objeto de str | `smurf` e `smurf_sem_punicao`: `obs_principal`, `obs_smurfs` (do par aberto: `{}`); `inversao` e `compartilhamento`: `observacao`; `toxicidade`: `motivo`, `descricao`, `prova`, `reportante`, `partida`; `alerta`: `mensagem`, `assunto`, `texto` |
| `linhas` | lista | uma por letra, na ordem em que o robô grava |

Cada item de `linhas`:

| chave | tipo | valor |
|---|---|---|
| `letra` | str | `A` a `L` |
| `papel` | str | `smurf`, `principal`, `compartilhou` ou `jogador` |
| `entrada` | str | o que foi digitado (ID da GC ou Steam64; do par aberto é a Steam64) |
| `acao` | str | o que será feito nessa conta |
| `id` | str | ID da GC lido ao vivo |
| `nick` | str | lido ao vivo (pode ser vazio) |
| `banido` | bool | lido ao vivo |

## `POST /api/acao/confirmar` (token `acao` devolvido pelo preparar, uso único)

Corpo: o mesmo do preparar mais `"confirmacao": "Entendo que não pode ser desfeita"`. Relê as contas e só responde no fim.

- `{"executada": true, "estado": "feito"}`: aplicado.
- `{"executada": false, "estado": "feito" | "incerto" | "em_andamento", "hora": "HH:MM"}`: já havia registro destas
  contas para esta modalidade hoje; **nada foi feito agora**. Só `feito` é "já aplicado"; os outros pedem conferir no site.
- A resposta não traz andamento nem prints: ler `punir/andamento`, inclusive depois de erro.

## Erros (`{"erro": "<código>"}`)

| status | código | quando / o que a tela faz |
|---|---|---|
| 501 | `acao_real_desligada` | desligada neste PC; não repetir |
| 400 | `campos_invalidos`, `caso_invalido`, `letras_invalidas`, `decisao_invalida`, `dados_invalidos` | pedido errado |
| 400 | `confirmacao_ausente` | confirmar sem o texto exato |
| 401 | `nao_autenticado`, `pedido_vencido` | token ou pedido venceu: preparar de novo |
| 403 | `token_ja_usado`, `escopo_invalido`, `pedido_diferente` | preparar de novo |
| 404 | `rascunho_vencido` | refazer o rascunho |
| 409 | `tipo_diferente` | `tipo` não é o do rascunho |
| 409 | `conta_nao_lida`, `admin_nao_lido`, `smurf_ja_banida`, `conta_repetida`, `mesma_steam`, `conta_sem_identificador` | a leitura ao vivo recusou: mostrar e parar |
| 409 | `sem_ficha` | não deu para montar: preparar de novo |
| 409 | `ficha_mudou`, `ficha_velha`, `alvo_nao_conferido` | (confirmar) o site mudou ou não conferiu: preparar de novo |
| 409 | `aguarde_15s`, `outra_acao_em_andamento`, `conta_punida_ha_pouco` | (confirmar) esperar; a última vale 30 min por conta |
| 409 | `nada_aplicado` | parou antes do primeiro clique: pode tentar de novo |
| 502 | `resultado_incerto` | houve clique sem confirmação: **não repetir**, mostrar o andamento e conferir no site |
| 503 | `leitura_indisponivel`, `registro_indisponivel` | nada foi feito |

## `POST /api/punir/andamento` (token `ler`, corpo `{}`)

```json
{"estado": "feito", "caso": "c_...", "mensagem": "",
 "alvos": [{"letra": "A", "estado": "concluido", "detalhe": "", "print": "https://..."}],
 "alertas": [{"letra": "A", "nome": "<texto da observação do alerta>", "print": "https://..."}]}
```

- Só vale se `caso` for o do pedido em curso: recusa antes de executar deixa o andamento anterior (ou `parado`).
- `estado`: `parado`, `executando`, `feito`, `erro`. Por letra: `pendente`, `executando`, `concluido`, `ignorado`,
  `falhou`, `interrompido`. `print` no alvo só existe em conta com alerta registrado.
- **Alertas enviados**: a lista `alertas`, na ordem de envio, vazia nas outras modalidades. ID e nick vêm de
  `resumo.linhas` pela `letra`. Entra na lista só a conta com mensagem enviada **e** observação com o print conferida:
  numa conta que parou no meio, a mensagem pode ter ido sem aparecer aqui (mostrar "confira no site").
- A lista fica na memória do app até a próxima execução.

# Motivo do banimento (`select#pMotivoBan`): Analisar (B4), Punir (F5) e Painel

**Lista** em `POST /api/punir/catalogo`: `motivos_ban: [{"valor", "rotulo"}]` (o valor é o próprio texto) e
`motivo_ban_padrao: {"smurf", "smurf_sem_punicao", "inversao", "toxicidade"}`.

1. `Comportamento Tóxico` (padrão de `toxicidade` e do ban no Analisar)
2. `Entrar em contato com a administração`
3. `Entrar em contato com a administração - Chargeback`
4. `Infração das Regras de Campeonato`
5. `Conta banida por violação dos Termos de Uso`
6. `Usuário suspenso por uso de conta secundária ou smurf na Gamers Club` (padrão de `smurf`, `smurf_sem_punicao` e
   `inversao`)

A tela pré-seleciona o padrão e **sempre manda o escolhido**: o Python não completa. Um motivo por pedido (vale para
todas as contas banidas nele).

| onde | campo | quando |
|---|---|---|
| `punir/rascunho` `smurf`, `smurf_sem_punicao`, `inversao`, inclusive `origem: "par"` | `motivo_ban` no corpo | obrigatório |
| `punir/rascunho` `toxicidade` | `motivo_ban` no corpo | obrigatório se algum jogador tem `nivel: "ban"`; sem ban, ausente ou `""` |
| `punir/rascunho` `compartilhamento`, `alerta` | não existe | mandar é `campos_invalidos` |
| `acao/preparar` e `confirmar` de `toxi.punir` (Analisar) | `dados.motivo_ban` | a chave **vai sempre** (sétimo campo de `dados`): o motivo se a decisão tem `ban`, senão `""` |

O rascunho devolve o escolhido em `textos.motivo_ban` (e o `resumo` do preparar de garga/smurf também); no `toxi.punir`
ele vem em `resumo.dados.motivo_ban`. Erros 400: `motivo_ban_obrigatorio`, `motivo_ban_invalido`,
`motivo_ban_sem_ban`; sem a chave em `dados` do `toxi.punir`: `dados_invalidos`.

# Ações incertas: resolver (TelaIncertas), ligado

Lista: `POST /api/acoes_pendentes/lista`. Resolver, uma por vez, depois de o staff conferir no site:
`/api/acao/preparar` `{"tipo": "registro.resolver", "id": número, "decisao": "aplicada" | "nao_aplicada"}` →
`{"token", "expira_em", "resumo": {"id", "decisao"}}`; `/api/acao/confirmar` (token `acao`) o mesmo corpo mais
`"confirmacao"` → `{"executada": true, "estado": "feito" | "falhou"}` (`falhou` libera nova tentativa). Nada é feito no
site. Erros: 400 `campos_invalidos`, `id_invalido`, `decisao_invalida`, `confirmacao_ausente`; 401 `pedido_vencido`;
403 `pedido_diferente`; 409 `nao_esta_incerta`, `ficha_mudou`, `outra_acao_em_andamento`; 501 `acao_real_desligada`
(ações desligadas neste PC); 503 `registro_indisponivel`. Uma ação "em andamento" há mais de 10 min vira incerta.
