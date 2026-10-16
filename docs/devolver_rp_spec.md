# Devolver RP: especificação da página de admin da GC

Levantamento feito em 2026-10-16, **somente leitura** (navegação GET + leitura do DOM). Nada foi enviado, clicado nem
alterado na GC. Conta de teste usada: jogador **2512789** (a única). Os arquivos brutos (HTML, JS, capturas) ficam
fora do repositório, em `C:\ToxiAnalise_RP`, porque contêm IDs de terceiros. Este documento não traz tokens, cookies nem
dados de outras pessoas.

Painel: `https://gamersclub.com.br/admins/skill-level/...` (mesmo login do painel de admin; a sessão do perfil do
ToxiBot já vale, inclusive em modo fantasma). Não há token CSRF nos formulários nem em `<meta>`.

## Duas telas, um mesmo efeito: adicionar "rating points" (RP)

| | Por partida | Por jogador |
|---|---|---|
| Busca | `GET /admins/skill-level/partida` (campo `gameId`, botão "Buscar partida") | `GET /admins/skill-level/jogador` (campo `playerID`, botão "Buscar jogador") |
| Página do alvo | `GET /admins/skill-level/partida/<ID_PARTIDA>` | `GET /admins/skill-level/jogador/<ID_GC>` |
| Envio | **AJAX** `POST /admins/skill-level/partida/salvar` | **POST de formulário** (multipart) para a própria URL do jogador |

Como o endereço do alvo é previsível, o robô **navega direto** para `.../partida/<id>` ou `.../jogador/<id>` (GET) e não
precisa enviar o formulário de busca.

## Fluxo por partida

1. Abrir `.../partida/<ID>`. O título é `Jogadores da partida #<ID>`.
2. A página lista dois blocos, `Time A:` e `Time B:`, com 5 jogadores cada (10 linhas). Cada linha tem:
   - `input hidden name="playerId"` com o ID GC do jogador (também exibido em texto);
   - `input readonly` "Pontos ganhos na partida": inteiro **com sinal**. Negativo = o jogador **perdeu** pontos naquela
     partida; positivo = ganhou. Esse é o dado "quantos pontos cada um perdeu";
   - `input name="ratingPoints" type="number"` "Rating points a serem adicionado" (vazio por padrão).
3. Abaixo, `select name="reason"` (**Motivo**) e o botão **Adicionar rating points** (`type=submit`).
   Opções do motivo nesta página (valor → rótulo):
   `""` → Não definido (sem notificação) · `service_instability` → Instabilidade de Serviço ·
   `server_instability` → Instabilidade de Servidor · `cheater` → Cheater · `toxicity` → Toxicidade · `others` → Outros.
   (Não existe "Premiação de campeonatos" nesta tela.)
4. Ao enviar, o JavaScript da página (`form[name=saveRatingPointsWithMultiplePlayers]`) faz `preventDefault`, monta
   `players = [{playerId, ratingPoints}]` **com as 10 linhas, nesta ordem**, e usa `'0'` quando o campo está vazio.
   Envia por `$.ajax` (`application/x-www-form-urlencoded`, jQuery) para `POST /admins/skill-level/partida/salvar` com:
   `players[i][playerId]`, `players[i][ratingPoints]`, `reason` e `gameId` (o ID da partida, embutido no script).
5. Resposta: sucesso mostra `alert(data.message)`; erro mostra `alert(responseText)`. O texto exato das mensagens **não foi
   observado** (não executei o envio). A página não recarrega nem atualiza os campos depois do envio.

Partida inexistente: a página abre com `Jogadores da partida #<ID> Jogo não encontrado!.`, **sem jogadores**, mas o
formulário (motivo + botão) continua visível. O robô deve tratar isso como "partida não encontrada" e nunca enviar.
ID não numérico na URL: página `404 - Pagina não encontrada`.

## Fluxo por jogador

1. Abrir `.../jogador/<ID_GC>`. Título `Jogador #<ID>`.
2. Campos somente leitura: **Partidas restantes de calibragem**, **Rating** (atual), **Level**.
3. Formulário "adicionar" (`POST`, `multipart/form-data`, sem `action`, ou seja, para a mesma URL):
   - `rating_points` (`type=number`, sem `min`/`max`/`step`): quantidade a adicionar;
   - `reason`: as mesmas opções de cima **mais** `tournament` → Premiação de campeonatos (7 opções no total);
   - `tournament_id` (`type=number`): aparece só quando `reason = tournament` (rótulo "Id do campeonato");
   - `match_id` (`type=number`): aparece só quando `reason = cheater` (rótulo "Id da partida");
   - botão **Adicionar rating points** (`.btn-rating-points`).
4. O clique desabilita o botão e dispara o submit do formulário uma vez (a ativação nativa de um botão desabilitado
   não envia de novo, então é **uma** requisição). Depois o script limpa `tournament_id` e `match_id` na tela.
   A página recarrega; existe um `<h5>` vermelho vazio ao lado do título (provável local da mensagem de retorno; o texto
   não foi observado).
5. **Desafio RP e Freeze RP** (também fazem parte da página e ficam fora do formulário acima):
   - `double_rating_points_matches_remaining` (`number`, valor atual) + botão **Alterar Desafio RP restante**;
   - `freeze_rating_points_matches_remaining` (`number`, valor atual) + botão **Alterar Freeze RP restante**.
   Cada botão abre um `swal` de entrada: o usuário precisa **digitar `confirmar`** (qualquer outra coisa cancela). Então
   `POST /admins/skill-level/challenge_rp` com `player_id` e `double_rating_points_matches_remaining`, ou
   `POST /admins/skill-level/freeze_rp` com `player_id` e `freeze_rating_points_matches_remaining`. Sucesso: `swal`
   "Desafio RP alterado!"/"Freeze RP alterado!" e `location.reload()`. Falha: "Não foi possível alterar a quantidade de ...".

Jogador inexistente (ou que nunca jogou): `Jogador não encontrado: provavelmente o mesmo não jogou nenhuma partida ainda.`,
sem formulário de RP.

## Sinal negativo (devolver x retirar)

Nenhuma das duas telas limita o sinal: `min`, `max` e `step` não existem nos campos e os scripts repassam o texto
digitado sem validar. Portanto `-10` **chega ao servidor como -10**. Se o servidor soma o valor assinado ao rating
(o mais provável, pelo nome "rating points a ser adicionado"), negativo **retira** pontos. **Isso não foi confirmado**: só
dá para provar com um envio real, que fica a cargo do Celso na conta 2512789.
Na tela por partida, o valor "Pontos ganhos na partida" negativo significa pontos perdidos. Devolver = informar o
**oposto** (ex.: perdeu `-12` → adicionar `+12`).

## Validações que a página faz (e as que não faz)

- Cliente: nenhuma de faixa. `type=number` do navegador aceita inteiros e decimais (o `step` padrão é 1, então o botão
  pode bloquear decimais no envio nativo). Na partida o script troca campo vazio por `'0'`.
- Servidor: desconhecidas. Não sei se há teto por operação, nem como trata `0`, decimais ou texto.
- Confirmação: a página **não pede confirmação** para adicionar RP (só para Desafio/Freeze). Por isso o app precisa
  do próprio diálogo de confirmação.

## Como o app confirma o resultado

- **Por partida:** instrumentar a requisição da própria página antes do clique (registrar `status` e corpo do
  `$.ajax`, e capturar o `alert`), sem alterar o que é enviado.
- **Por jogador:** ler o **Rating** antes e depois (campo somente leitura) e o `<h5>` vermelho; o delta esperado é a
  quantidade informada. Também vale para conferir cada jogador depois de um envio por partida (leitura `GET` do perfil).

## Riscos

1. **Sem desfazer.** A página não tem "desfazer"; corrigir erro exige outro lançamento (sinal oposto).
2. **Duplicidade.** Reenviar a mesma partida soma de novo. Não há trava visível na página.
3. **Partida envia 10 linhas.** Linhas em branco vão como `0`; não se sabe se o servidor registra esses zeros.
4. **Motivo notifica o jogador.** Qualquer motivo diferente de "Não definido" envia notificação ao jogador.
5. **Campos opcionais** (`tournament_id`, `match_id`) são aceitos vazios pela página; o servidor pode exigi-los.
6. **Formulário "Custom Login"** (`/admins/login`, campo `playerId`) existe em todas as páginas do painel. **Nunca**
   tocar nele (é o login-como-jogador do painel).
7. **Sessão:** sem login, a GC redireciona; o robô precisa pedir login e retomar como no restante do app.
8. **Dados pessoais:** a tela por partida expõe IDs de terceiros; logs e histórico guardam só ID, quantidade, motivo.

## Perguntas para o Celso

1. Qual é o texto de sucesso quando se adiciona RP (por partida e por jogador)? Só um envio real mostra.
2. O valor negativo realmente retira pontos? (Teste sugerido: conta 2512789, +1 e depois -1, conferindo o Rating.)
3. Existe limite por operação no servidor? Sugiro limite configurável no app (padrão ±100 por jogador).
4. O motivo deve vir por padrão em "Não definido (sem notificação)"? É o padrão da página; proponho manter.
5. Na tela por partida, enviar só as linhas preenchidas ou todas as 10 (como a página faz, com `0` nas vazias)?
   Proponho **como a página**, para ser idêntico ao uso manual.

## Como o app implementa (ETAPA 2)

- **Menu:** "Devolver RP" é um item com duas sub-opções, `toxi.rp_partida` (Por partida) e `toxi.rp_jogador`
  (Por jogador). Passar o mouse abre um flyout ao lado; clicar no item expande as opções logo abaixo (toque/teclado).
- **Robô:** `modulos/toxi/bot/rp.py` (validação, parser das páginas, operações) e `modulos/toxi/rp_worker.py` (thread,
  login, histórico). O robô **navega direto** para `.../partida/<id>` e `.../jogador/<id>`, relê a página antes de enviar
  (alvo existe, IDs presentes, motivo oferecido), preenche os campos da **própria página** e clica no botão dela; depois
  confere o resultado (alert/HTTP na partida; rating antes/depois nos jogadores).
- **Segurança:** nada é enviado sem o diálogo de confirmação (jogadores, IDs, quantidade com sinal, motivo, ação
  devolver/retirar, aviso de notificação); valores vazios, não numéricos, zero ou acima do limite (padrão ±100 por jogador,
  configurável em Configurações) são bloqueados antes; repetição na sessão exige marcar "enviar de novo"; Desafio/Freeze
  exigem digitar `confirmar`. O robô e o navegador usam o perfil do ToxiBot e não rodam junto com a triagem.
- **Histórico:** cada jogador de cada operação vira um registro `rp_devolver` ou `rp_retirar` (alvo = ID, payload =
  quantidade, motivo, origem, estado, rating antes/depois) na fila local cifrada (`toxi_historico_nuvem.dat`) e segue para a
  nuvem quando houver `SUPABASE_URL`/`SUPABASE_KEY`. Desafio/Freeze: `rp_desafio_alterar` / `rp_freeze_alterar`.
- **Testes:** `tests/toxi/` (driver e página falsos, HTML anonimizado). Nenhum teste envia algo à GC.
- **Pendente de validação real (Celso):** textos de sucesso da GC, efeito do sinal negativo e teto do servidor.
