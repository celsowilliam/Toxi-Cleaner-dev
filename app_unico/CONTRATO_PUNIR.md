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

`estado`: `parado`, `executando`, `feito`, `erro`. Por letra: `pendente`, `executando`, `concluido`, `ignorado`,
`falhou`, `interrompido`.
