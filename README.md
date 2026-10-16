# ToxiCleaner (ToxiCleaner + Garga Intel)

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

Menu: Início | ToxiCleaner (Triagem, Devolver RP, Histórico GC, Invalidação em massa) | Garga (Scanner, Enforcement, Registros, Toxicidade, Alerta) | Histórico | Configurações (modo fantasma, navegador, quantidade, interface).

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
