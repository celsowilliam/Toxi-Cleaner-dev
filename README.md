# ToxiBot: app único da moderação da Gamers Club

Um só programa de Windows (janela PyWebView com interface React) que junta o que o setor usava em ferramentas separadas: **ToxiCleaner** (limpar reports de toxicidade), **Garga** (caça de smurf e punições), **Painel de Smurf** e **Replay GC** (análise de partidas). Roda local, no PC de cada pessoa; os dados de jogador ficam só na tela e no PC.

> Uso interno. Segredos nunca ficam no repositório nem no executável. **A decisão de punição é sempre do staff**: o app só mostra fatos e sugere, nunca pune sozinho nem diz "é smurf".

## Como instalar e abrir

1. Baixe o zip do release mais recente, extraia numa pasta e abra `ToxiUnico.exe` (o Windows pode avisar que o arquivo não é assinado).
2. No primeiro uso, a tela **Início** pede o **código da equipe**, o **GCID** e o **nome**. O código vem do dono do projeto.
3. Em **Configurações > Logins**, entre com a conta Google da GC e no admin. O app **nunca digita senha nem código de 2 etapas**: o login é sempre feito por você, na janela do navegador. O EMAC é usado na análise de smurf (Comparar contas e Pares); para punir por ID da GC ele não é necessário.

O Replay GC já vem dentro do pacote (pasta `replay_exe`, com ffmpeg) e sobe sozinho; não precisa instalar Python.

## O que o app faz (menu lateral)

### Início
- **Hoje**: painel do dia só em números (reports em revisão, pares de smurf, ações incertas). Nunca mostra nick nem ID.

### ToxiCleaner
- **Limpar Toxi**: lê os reports de toxicidade pendentes do dia e classifica cada um pela prova: sem link ou só link de partida/perfil = **inválido**; link de domínio conhecido (YouTube, Medal, Streamable...) = **válido**; domínio desconhecido = **revisão manual**. Checa duplicados, report silencioso (hack/smurf sem toxicidade), links do Drive e tags (racismo, antijogo). Você confere e confirma antes de gravar; cada report mostra análise, antecedentes e nick.
  - **Racismo sem link**: coluna à direita da lista. Reports em que o jogador descreve racismo (lista de palavras aprovada, com acento, maiúscula e número no lugar de letra) mas não anexou link. Em vez de passar como inválidos em silêncio, ficam para você checar: botão **Baixar** (baixa só o time do reportado e transcreve só a fala do reportado), **Chat** (o que o reportado escreveu) e **Checado**. O interruptor **Baixar sozinho** faz isso automático (desligado por padrão).
- **Devolver RP**: devolve ou retira RP, **por partida** ou **por jogador**, respeitando o limite de pontos.
- **Histórico**: seus registros (punições do Garga), **Meu trabalho**, **Placar**, **Limpezas por dia** e **Hoje no Garga**.

### Smurf
- **Comparar contas** (caça de smurf): cole de 1 a 6 contas, uma por linha. Aceita **Steam64, link do perfil da Steam (`/profiles/...`), ID da GC ou link da GC**. A tela mostra, nesta ordem, só fatos:
  1. **Conta na GC**: nick, level, horas no CS, membro desde, nome e e-mail.
  2. **Partidas nos últimos 3 meses**, mês a mês por conta.
  3. **Partidas no tempo** ("jogaram juntos?"): linha do tempo por dia, navegável com ◀ ▶, teclas ← → ou chips de dias. Cada partida é uma barra cheia de 42 min mais um trecho pontilhado até 55 min (a GC só informa o início). Coincidência de horário entre contas é calculada, mesmo em partidas diferentes.
  4. **Hardware (EMAC)**: uma linha por máquina (CPU, GPU, RAM, Windows, nome do PC), uma coluna por conta; a célula é o último login.
  5. **HWID**: Windows primeiro, depois TPM, UUID etc.; a célula mostra primeira vez e última vez.
  
  O seletor de período do hardware e do HWID oferece "Últimos 3 de cada conta" (padrão), "Últimos 3 meses" e "Tudo"; cada conta sempre mantém ao menos o registro mais recente. Embaixo, recolhida, fica a **comparação completa** (Windows, hardware, PC, voz, resumo para copiar e fichas). É só leitura.
- **Pares do EMAC**: pares de voz suspeitos por intervalo, com vistos e pré-leitura.
- **Vozes do Smurf**: compara as vozes de 2 a 4 jogadores (baixa as partidas e tira só a fala de cada um).

### Punir
- **Punição**: aplica Smurf, Compartilhamento, Toxicidade ou Alerta, como no Garga. Toda ação pede confirmação sua e nada é gravado na dúvida. Um jogador extra no mesmo report pode receber Toxicidade ou Alerta.
  - **Conferência em duas etapas:** depois de enviar o cartão de punição, o robô recarrega o admin da GC e só considera o jogador punido se a punição nova aparecer na lista, com o nível escolhido. Se não aparecer, ele para e avisa, sem gravar o resultado.
  - **Campo obrigatório vazio:** se o formulário do admin ficaria sem enviar, o robô diz qual campo faltou. Sem "notificar reportante", o cartão é preenchido mesmo assim.
  - **EMAC só quando precisa:** punindo por **ID ou link da GC**, só a GC é aberta. O EMAC só é aberto se a conta for informada por Steam64 (ou link do EMAC).

### Replay GC
- **Semana**: extrai os reports da semana (Metabase/Redash), prepara partidas, grava na planilha e mostra o resumo.
- **Ferramentas**: **Chat** e log de uma partida com prova das mensagens; **Voz** de uma partida, áudio ou demo (transcrição pela Groq, só do reportado); **Partida** (replay 2D, voz, chat, log, alertas, provas).
- **Demos da semana** e **Arquivos antigos**: limpeza de demos e arquivos; só apaga o que você confirmar.
- **Histórico do Replay**: quadro do time com quem extraiu, gerou e analisou.

### Configurações
**Minha conta** (ID de admin, planilha, modo fantasma, limite do RP), **Logins**, **Aparência e menu** (ordem e favoritos), **Equipe** (código), **Acessos** (quem entrou e o que pode usar; só o dono) e **Suporte** (log das punições e diagnóstico de voz).

## Regras de privacidade
- Dados de jogador (nick, ID, nome, e-mail, hardware) ficam só em memória na tela: nada vai para log, arquivo, commit ou release. Nome e e-mail aparecem apenas na tela de Comparar contas.
- Nunca se guarda IP, senha nem cofre; o robô nunca digita senha nem 2 etapas.
- O executável é verificado por `tools/verificar_exe.py`, que recusa segredos, perfis e logs no pacote.

## Para desenvolver
- Backend Python: `app_unico/` (uma pasta por seção em `app_unico/secoes/<secao>/api.py`, com rotas de leitura e de ação; HTTP local com token).
- Front: `web/app-unico` (React + Vite + TypeScript). `npm run build` gera `app_unico/estatico`; testes com `npx vitest run`.
- Testes Python: `python -m pytest tests/app_unico`.
- Build do pacote: `build_unico.bat` (variáveis `TOXI_PY` e, para incluir o Replay, `TOXI_REPLAY_PY`, `TOXI_REPLAY_DIR`, `TOXI_REPLAY_FFMPEG`). Não publica nada.

---

# App clássico (reserva)

O texto abaixo descreve o app antigo em Flet (ToxiCleaner + Garga Intel), mantido só como reserva. `Voltar ao Classico (emergencia).bat` abre o clássico.

## ToxiCleaner clássico (ToxiCleaner + Garga Intel)

App desktop único (Flet) para o setor de moderação da Gamers Club, com dois módulos na mesma janela:

- **ToxiCleaner**: robô Selenium que lê os reports de toxicidade pendentes do dia, classifica cada um e aplica o veredito no painel da GC.
- **Garga Intel**: robô Playwright com scanner, enforcement, registros de punição, toxicidade e alertas.

> Uso interno. As regras (whitelist/blacklist) e os fluxos do painel são confidenciais. Segredos nunca ficam no repositório nem no executável.

## Como rodar

Pré-requisito: Python 3.13 e o ambiente único `.venv`:

```bat
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

| Para abrir | Use |
|---|---|
| App unificado (as duas áreas) | `Iniciar ToxiCleaner.bat` ou `.venv\Scripts\python.exe app\main.py` |
| Só o ToxiCleaner (rollback) | `Iniciar ToxiCleaner (so Toxi).bat` ou `python app\main.py --toxi` |
| Só o Garga Intel (rollback) | `Iniciar Garga Intel.bat` (mesmo `.venv`, Flet 0.28.3) |
| Diagnóstico (sem janela) | `python app\main.py --diagnostico` ou `ToxiCleaner.exe --diagnostico`: confere bibliotecas e módulos e grava `diagnostico.txt` ao lado |

Funciona de qualquer diretório de trabalho. Os dados do usuário (`preferencias_user.json`, `logs/`, `resumos/`, perfis de navegador) ficam na raiz do projeto ou ao lado do `.exe`.

## Estrutura

```
app/
  main.py            Ponto de entrada (shell; --toxi abre só o ToxiCleaner)
  shell.py           Janela única: tema, título, menu lateral, fechamento seguro
  contexto.py        Contrato dos módulos: Visao e Contexto
  tema.py            Tokens de cor, nome e VERSÃO do app (fonte única da versão)
  assets/            grade_20.png (fundo com grade sutil)
modulos/
  toxi/              ToxiCleaner
    visoes.py        criar_visoes(page, ctx): Triagem, Devolver RP, Histórico GC, Configurações
    toxi_flet.py     BotWorker (thread do robô), backend e main() standalone
    caminhos.py      Pasta de dados independente do diretório de trabalho
    bot/             browser, scraper, evidence, actions, drive_check, ia_validator, storage, relatorio
  garga/             Garga Intel
toxigarga_core/      Núcleo compartilhado: events, config, cofre (segredos), history, updater
tests/               pytest (core e garga)
tools/verificar_exe.py   Confere que o .exe não contém segredos
config.json          Whitelist, blacklist e textos do painel da GC
versao.json          Metadados de versão/release
requirements.txt     Dependências travadas (ambiente único)
ToxiCleaner.spec, build.bat   Empacotamento (PyInstaller)
.env.example         Modelo das variáveis de ambiente (sem valores)
```

Cada módulo expõe `criar_visoes(page, ctx)` e só devolve controles; o shell é dono da janela. As telas ficam montadas e só alternam a visibilidade, então o robô continua rodando ao trocar de tela. Ao fechar com um robô ativo, o app avisa e, se confirmado, chama o `ao_fechar` de cada módulo.

Menu: Início | ToxiCleaner (Limpar Toxi, Devolver RP, Histórico GC) | Garga (Scanner, Enforcement, Registros, Toxicidade, Alerta) | Histórico | Configurações (modo fantasma, navegador, quantidade, interface).

## Variáveis de ambiente e segredos

Copie `.env.example` para `.env` (ignorado pelo git) e preencha localmente. Nunca versione valores reais.

| Variável | Para quê |
|---|---|
| `GEMINI_API_KEY` | Auditoria por IA do ToxiCleaner (report silencioso). Sem ela vale a regra local. |
| `SUPABASE_URL`, `SUPABASE_KEY` | Histórico compartilhado do setor (Garga Intel / núcleo). |
| `TOXIGARGA_ENV_PATH` | (Opcional) caminho de um `.env` fora da raiz do app. |

`credenciais.py` (opcional, ignorado no git) existe só por compatibilidade e é **excluído do executável**. Credenciais do Garga ficam em `~/GargaIntelData`, fora do repositório.

## Como funciona o ToxiCleaner

1. **Login.** O robô abre o navegador (Edge ou Chrome) com o perfil salvo em `browser_profile/`. Se faltar sessão, a janela abre sozinha, o robô espera o login e volta ao modo fantasma.
2. **Listagem.** Busca os reports pendentes da data informada.
3. **Classificação** ([modulos/toxi/bot/evidence.py](modulos/toxi/bot/evidence.py)), pelo campo "Provas":
   - sem link, ou só links de partida/perfil/busca (blacklist): **inválido**;
   - link de domínio conhecido (YouTube, Medal, Streamable...; whitelist): **válido**;
   - domínio desconhecido: **revisão manual**. O robô nunca decide sozinho.
4. **Checagens extras** ([scraper.py](modulos/toxi/bot/scraper.py)): duplicados, report silencioso (hack/smurf sem toxicidade) e tags de toxicidade (racismo, antijogo etc.).
5. **Veredito** ([actions.py](modulos/toxi/bot/actions.py)): seleciona "Inválido", preenche a observação interna `Bot - {inicial} - {motivo}` e, no modo automático, notifica e salva. No manual, espera a confirmação na interface.
6. **Notificação:** hack/smurf sem toxicidade invalida em silêncio; toxicidade ou antijogo invalida e notifica; sem prova, link inválido e link sem acesso também notificam.
7. **Links do Google Drive** ([drive_check.py](modulos/toxi/bot/drive_check.py)): checados num perfil dedicado (conta Google do staff), sem downloads e sem cliques.
8. **IA** ([ia_validator.py](modulos/toxi/bot/ia_validator.py)): consulta o Gemini no caso silencioso; se indisponível, vale a regra local.

O histórico local fica em `logs/processed_reports.csv`; o dashboard "Histórico GC" filtra por dia, semana, mês, 3 meses e ano.

## Regras (`config.json`)

`whitelist_dominios`, `blacklist_padroes` e os textos do painel da GC. Ao iniciar, o app tenta baixar o `config.json` do repositório e usa o arquivo local (ao lado do `.exe`, ou o embutido) se a busca falhar.

## Build (pasta `ToxiCleaner`)

```bat
build.bat
```

Gera a pasta `dist\ToxiCleaner\` com `ToxiCleaner.exe` + `_internal\` (PyInstaller `--onedir`, janela sem console, ~280 MB). Distribua a pasta inteira (zip). Variáveis opcionais: `TOXI_DIST` e `TOXI_WORK` para gerar fora da pasta do projeto (recomendado fora da OneDrive) e `TOXI_ONEFILE=1` para um único `.exe`.

**Por que pasta e não arquivo único:** o `.exe` único extrai ~260 MB em `%TEMP%` a cada abertura. Com o disco cheio (ou antivírus segurando o arquivo) a extração falha com o diálogo `Failed to extract ... vk_swiftshader.dll: decompression resulted in return code -1`, e encerrar o processo à força deixa `_MEI*` de lixo no `%TEMP%`. A pasta não extrai nada e abre mais rápido.

- Ponto de entrada `app\main.py`; versão e nome vêm de `app/tema.py` (metadados do `.exe` incluídos).
- Embutidos: `config.json`, `gc_logo.png`, `versao.json`, `app/assets`, cliente do Flet, driver do Playwright e todos os módulos (o shell os carrega dinamicamente).
- Excluídos: `credenciais.py`, `.env`, perfis de navegador, logs e preferências. `tools\verificar_exe.py` lista o conteúdo do pacote e **falha o build** se achar algum deles.
- O `.exe` não inclui os navegadores do Playwright; o Garga usa o Edge instalado no Windows. O Selenium baixa o driver na primeira execução (precisa de internet).
- Nada é publicado ou enviado pelo build.

## Testes

```bat
.venv\Scripts\python.exe -m pytest
```

## Pontos de atenção

- Flet fixado em `0.28.3`: não atualize (a partir da 1.0 a API é assíncrona e o modelo de threads quebra). O Garga Intel foi escrito para o Flet 0.23.2 e está sendo portado.
- Selenium (Toxi) e Playwright (Garga) convivem no mesmo processo, cada um na sua thread e no seu perfil de navegador.
- Canal de atualização automática (`toxigarga_core/updater`) ainda não está ligado ao app: depende da escolha do canal oficial.
- Devolução de RP e o dashboard unificado de histórico são placeholders.
