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
`bloqueado: true` quando algo não bate. O formato final do `resumo` entra neste arquivo junto com o caminho de ação.

## `andamento` (corpo `{}`)

Enquanto o `confirmar` não responde, a tela consulta:

```json
{"estado": "executando", "caso": "c_...", "mensagem": "",
 "alvos": [{"letra": "A", "estado": "concluido", "detalhe": "Feito"}]}
```

No Alerta, cada conta enviada ganha `"print": "<link>"` (o resumo "Alertas enviados").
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

Todas escrevem e passam pela revisão do Cyber antes: "Atualizar" com a nuvem, modo fantasma salvo, abrir a pasta dos logs e salvar o código da equipe. No antigo, o
modo fantasma vale ligado ao abrir; a tela de punição já manda `invisivel` no rascunho.

# Corrigir número, Enviar e Marcar no EMAC (hoje `501` na ação: mostrar como simulação)

`POST /api/punir/rascunho_escrita` (só valida e lê):

| corpo | `foto` na resposta |
|---|---|
| `{"acao": "placar", "admin_id": "123", "smurfs": 5}` | `{"atual": 7, "novo": 5}` |
| `{"acao": "planilha", "admin_id": "123", "planilha": "Celso"}` | `{"planilha", "total", "ja_enviado": int ou null}` |
| `{"acao": "emac", "marca": "<de /api/smurf/par_estado>", "resposta": "sim" ou "nao", "invisivel": false}` | `{"steam_a", "steam_b", "resposta", "rotulo"}` |

Resposta: `{"caso", "tipo": "garga.placar" | "garga.planilha" | "emac.marcar", "decisao": "aplicar", "letras": ["A"],
"foto"}`. Depois, o mesmo `preparar` e `confirmar`; o `andamento` traz a mensagem final. Erros: `acao_invalida`,
`campos_invalidos`, `admin_invalido`, `numero_invalido`, `planilha_invalida`, `resposta_invalida` (400);
`nada_para_enviar`, `par_mudou`, `sem_par_do_emac`, `par_ja_decidido` (409).

"Não punir" do Painel = ação `emac` com `"nao"`. No antigo, depois de punir um par com todas as smurfs concluídas, o
app marca "Sim" sozinho; no app novo ainda não (o staff pede a marcação).
