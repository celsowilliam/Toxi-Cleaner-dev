# Amostras reais anonimizadas do admin da GC (Fase 0, tarefa 2)

Capturadas em **20/11/2026** (nas amostras essa data aparece como 26/11/2026, ver o deslocamento abaixo), só leitura, com uma **cópia** do perfil do Garga (o perfil real não foi aberto). Nada foi
clicado além das 3 abas de leitura do admin (Observações, Punições, Partidas lobby). Nenhum login foi digitado: a sessão
já estava válida. Os brutos ficaram fora do repositório e foram apagados.

Estas são as páginas **como a GC entrega**, só com os dados pessoais trocados. Servem para testar leitores contra o HTML
de verdade (as fixtures de `tests/garga/dados/` são trechos feitos à mão).

## O que foi anonimizado (em todos os arquivos)

| Dado real | Valor falso |
|---|---|
| nick, nome, cidade do jogador | `JogadorTeste`, `Fulano de Tal`, `Cidade Teste` |
| nome do staff logado (cabeçalho do admin e do CX) | `StaffTeste` |
| ID da GC do jogador | `9000000` (outros IDs, em links e células: `9000001` em diante) |
| Steam64, SteamID32, SteamID texto | `76561198000000001`, `1000001`, `STEAM_1:0:1000001` |
| e-mails | `jogadorNN@exemplo.test` |
| IPs | `203.0.113.x` (faixa de documentação) |
| UUIDs (conta, GCID), códigos de validação | `00000000-0000-4000-8000-NNNNNNNNNNNN`, `GC-000…01` |
| foto, avatar, capa | `foto-teste.png` / `foto-teste` |
| capitães e nomes de time nas partidas (terceiros) | `CapitaoATeste`, `CapitaoBTeste`, `Time A Teste`, `Time B Teste` (IDs `9100001/9100002`) |
| IDs de partida, sala, time | `5000001` em diante |
| **datas e horas** (cadastro, conta Steam, logins, partidas, reports, dia da captura) | todas deslocadas pelo **mesmo** valor: **+6 dias e 7h41min** (formato, ordem e intervalos preservados; meses das partidas mantidos) |
| números dos reports do CX | `3000074` a `3000093` (falsos, na mesma ordem) |
| `cs_playtime` | `173` |

Também foram removidos nos HTML: todos os `<script>`, `<iframe>`, `<noscript>`, comentários, `<meta>` de token/usuário,
valor de campos `<input>` e endereços de imagem.

**Ficou como estava (não é dado pessoal):** mapas, placares, status, rótulos de
colunas, menus e a estrutura do HTML. Dados de HWID e nome de PC não aparecem nas páginas do admin (campos `hw*` vêm
nulos); eles são do EMAC.

Conferência feita por script: nenhum e-mail, IP, Steam64, UUID, hash ou número de 5+ dígitos real aparece nos arquivos
(sobram só cores de CSS e o hash de um arquivo de estilo). O texto visível foi lido uma vez à mão em busca de nomes.

## Arquivos

| Arquivo | Página / endereço | Leitor que usa |
|---|---|---|
| `admin_membro_inicial.html` | `GET admins/membros/view/<id da GC>` (como carrega) | `painel_smurf/contas.py` (`resolver_steam`, `_steam_do_admin`, `ler_conta`/`JS_ADMIN_CONTA`), `core._consultar_admin_gc`, `toxi/leitor_membro.py` |
| `admin_membro_abas_abertas.html` | a mesma, depois de abrir `#historicoOBS`, `#historicoPunicoes`, `#historicoPartidasLobby` | `contas.py` (abas de leitura), `toxi/antecedentes.py` |
| `admin_membros_api.json` | `GET admins/membros_api/view/<id>` (a própria página chama; traz os campos do cadastro) | nenhum leitor atual; documenta o cadastro (inclui `logins` com IP, já trocado) |
| `admin_aba_partidas_lobby.html` | trecho da aba "Partidas (lobby)" do admin | `contas.py` (`#historicoPartidasLobby`) |
| `admin_lobby_results_3_meses.json` | `GET admins/players/lobby-results/<id>/<AAAA-MM>`, os 3 meses com partida (2026-10 com 20, 2026-09, 2025-10), numa chave por mês | `painel_smurf/partidas.py` (`ler_partidas`) |
| `admin_lobby_results_mes_vazio.json` | a mesma, mês atual sem partidas (`filters` com `qtd`) | `partidas.py` |
| `admin_lobby_live_vazio.json` | `GET admins/players/lobby-live-match/<id>` com o jogador fora de partida | `partidas.em_partida` |
| `admin_membro_ban_e_cartao.html` (+ `_inicial.html`, `_api.json`) | membro **banido por toxicidade e com 2 punições** (nível 5 e 3), abas Observações/Punições/Partidas abertas | `contas.py` (`ban_do_admin`, `punicoes_das_linhas`, `observacoes_das_linhas`) |
| `admin_membro_so_ban.html` (+ `_inicial.html`, `_api.json`) | membro **só banido por toxicidade** (tabela de punições vazia) | idem |
| `admin_membro_so_punido.html` (+ `_inicial.html`, `_api.json`) | membro **só punido** (antijogo), sem ban | idem |
| `cx_pendentes_lista.html` | `cx.gamersclub.com.br/admin/toxicidade/pendente` (20 reports) | `toxi/bot/scraper.py` (`ir_para_pendentes`, extração dos IDs da tabela) |

## O que faltou e por quê

- **Tela "ANALISANDO REPORT ID n"** (`cx…/admin/toxicidade/analisar/<id>`): **não abri**. O próprio código trata a página
  como "em análise por outro staff"; abrir um report pendente pode reservá-lo para quem abre. Para não alterar o estado real,
  só a lista foi capturada. Opção segura: o Celso abrir um report que ele mesmo já está analisando, ou usar o texto
  completo guardado em `reports_arquivo.jsonl` (texto, não HTML).
- **Punições e Observações com linhas / jogador banido**: cobertos pelas 3 amostras `admin_membro_*` (ban+punições, só ban, só punição), capturadas em 22/11/2026 do mesmo jeito (cópia do perfil, só leitura, só as 3 abas). A amostra do primeiro jogador segue sem linhas.
- **`lobby-live-match` com jogador em partida**: só a lista vazia foi vista. O formato com partida segue sem verificação.
- **Aba "Atividades" do perfil**: não é lida por nenhum leitor do Garga e fica fora da lista de abas liberadas; não abri.
- **"Partida do admin"**: nenhum leitor do Garga lê esta página. O leitor do Devolver RP (Toxi, `bot/rp.py`,
  `admins/skill-level`) já tem fixtures em `tests/toxi/fixtures_rp/`.
- **Páginas do EMAC**: fora do escopo (ficam com o Front).

## Se a GC mudar o campo de dados do membro

O admin só confirma o dono da conta pelo Steam64 do campo `p.form-control-static` (`JS_STEAMS_DO_MEMBRO` / `steams`). Sem esse
campo o leitor **não** usa o primeiro link da página (poderia ser de outra conta): o bloco admin falha com `steam_nao_confere` e
`resolver_steam` falha com `steam_nao_encontrado`, e o staff cola o Steam64. Se isso aparecer em massa, a GC mudou o HTML:
recapturar `admin_membro_inicial.html` e ajustar o seletor.

## Amostras de ban e punição (22/11/2026): o que mudou na anonimização

Mesma regra de antes (datas e horas deslocadas **+6 dias e 7h41min**, IDs `9000xxx`/`5000xxx`, etc.), mais:

- **IDs de quem aplicou** a punição, o ban e a observação → `9000100` em diante; **nome do staff** que aplicou → `StaffTeste`.
- **ID da punição** (célula, `punishment_detail_N` e botões da linha) → `9000500` em diante, igual nos três lugares.
- **Textos livres** (observação e "Detalhes" da punição, que podiam citar nick ou link de report) foram **trocados** por
  "Texto livre removido na anonimização." e por um link falso `https://exemplo.test/caso/…`. O motivo da punição (ex.: "Antijogo") e
  as datas/níveis ficaram como a GC entrega.
- **Times e capitães das partidas** na aba Partidas (lobby) → `Time A Teste` / `Time B Teste`; IDs de partida → `5000001` em diante.
- **Telefone** do cadastro → `900000000`; **periféricos** (mouse, mousepad, fone, teclado, monitor; no `_api.json` e no HTML) → `Mouse Teste`, `Mousepad Teste`, `Fone Teste`, `Teclado Teste`, `Monitor Teste`.
- O **ban só aparece no alerta do topo** ("… está BANIDO: motivo por <staff> em … até …"), não numa tabela. Não há texto "cartão"
  na página; o que o Celso chama de cartão são as punições da tabela.
- Não coletadas de propósito: `lobby-results`, `lobby-live-match` e o CX nestas três capturas.

### Correção após a revisão do Cyber (22/11/2026)

- **Links de partida** `/lobby/match/<id>` (94 com ID real) → o mesmo ID falso `5000xxx` que a célula da tabela mostra (os sem célula
  ganharam `5000300` em diante); nenhum `28xxxxxx` sobrou.
- **Impressão digital numérica:** `cs_playtime` e as horas de CS no HTML trocados por valores falsos (612 e 1980); as contagens
  "N partidas jogadas" por mês das 3 amostras novas somaram +3. As contagens de `admin_membro_abas_abertas.html` (primeira amostra)
  **não** foram mexidas: o teste do `qtd` do lobby depende delas (20 em 2026-10).
- **Checagem automática** (`tests/garga/test_inventario_garga.py::test_amostras_reais_sem_dado_pessoal_nem_id_real`): roda em
  **todos** os `.html` e `.json` desta pasta e reprova número de 7+ dígitos fora de `9000xxx/9100xxx/5000xxx/3000xxx`, link de
  partida/jogador/Steam com ID real, e-mail fora de `@exemplo.test`, IP fora de `203.0.113.x` e marca de periférico. Um segundo teste
  prova que a checagem pega o sujo. **Toda amostra nova passa por ela antes de entrar.**
