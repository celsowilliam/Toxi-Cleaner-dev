# GC ToxiCleaner

Bot de triagem de reports de toxicidade da Gamers Club. Uma interface desktop (Flet) controla um robô Selenium que lê os reports pendentes do dia, classifica cada um e aplica o veredito no painel da GC.

> Uso interno. As regras (whitelist/blacklist) e os fluxos do painel são confidenciais.

## Como funciona

1. **Login.** O robô abre o navegador (Edge ou Chrome) com o perfil salvo em `browser_profile/`. Se a sessão não estiver logada, pede o login manual pela interface.
2. **Listagem.** Busca os reports pendentes da data informada.
3. **Classificação** ([bot/evidence.py](bot/evidence.py)), a partir do campo "Provas":
   - sem link, ou só links de partida/perfil/busca (blacklist): **inválido**;
   - com link de domínio conhecido, como YouTube, Medal ou Streamable (whitelist): **válido**;
   - com link de domínio desconhecido: **revisão manual**. O bot nunca decide sozinho nesse caso.
4. **Checagens extras** ([bot/scraper.py](bot/scraper.py)):
   - **Duplicado**: mesma combinação de reportante, reportado e partida já vista na sessão, ou referência a outro report no HTML da página. Vira inválido.
   - **Report silencioso**: termo de hack/smurf (ex.: hack, wall, smurf, xit) no corpo da página e sem tag de toxicidade. Antes de invalidar, a IA é consultada (ver abaixo).
   - **Tags de toxicidade**: palavras-chave da descrição (racismo, homofobia, antijogo, troll, tóxico).
5. **Veredito** ([bot/actions.py](bot/actions.py)): seleciona "Inválido" no painel, preenche o comentário da staff e, no modo automático, clica em Notificar e Salvar. No modo manual, o robô espera a confirmação na interface.
6. **Resultado.** Os reports aparecem em colunas (válidos, inválidos, smurfs, revisão manual).

### Auditoria por IA (report silencioso)

Quando um report cai em "silencioso", o bot pergunta ao Gemini ([bot/ia_validator.py](bot/ia_validator.py)) se a descrição traz também toxicidade, racismo, antijogo ou ameaças.

- Se a IA encontrar toxicidade, racismo, antijogo ou ameaças, o report vai para **revisão manual**.
- Se a IA confirmar que é só hack/smurf, o report é invalidado.
- Se a IA estiver indisponível (sem chave ou erro), vale a regra local: é invalidado **sem notificar** o jogador.

A chave é lida da variável de ambiente `GEMINI_API_KEY`.

### Links do Google Drive

Cada link do Drive na prova é checado num navegador isolado ([bot/drive_check.py](bot/drive_check.py)), sem a conta do staff e sem downloads. Regras:

- Apresentação com um único slide (demo): inválido automático.
- Pede permissão de acesso ("Você precisa ter acesso") ou redireciona para login: inválido automático.
- Não deu para avaliar (página vazia, arquivo inexistente): revisão manual.

A notificação ao jogador segue a mesma regra do resto: hack/smurf sem toxicidade invalida **sem notificar**; com toxicidade, invalida **e notifica**.

## Estrutura

```
app.py                Ponto de entrada (`python app.py`); chama toxi_flet.main
toxi_flet.py          Interface (Flet) e BotWorker (thread do robô)
config.json           Whitelist, blacklist e textos do painel
credenciais.py        (ignorado no git) credenciais opcionais
preferencias_user.json (ignorado) preferências salvas pela interface
bot/
  browser.py          Abre o navegador com o perfil salvo
  scraper.py          Leitura de reports, duplicados, tags e consulta à IA
  evidence.py         Classificação das provas por whitelist/blacklist
  actions.py          Preenchimento e envio do veredito
  ia_validator.py     Auditoria por Gemini
  storage.py          Registro CSV dos reports processados (logs/processed_reports.csv)
resumos/              Resumos de execução (ignorado)
logs/                 Logs CSV (ignorado)
```

A interface e o robô se comunicam por uma `queue.Queue`. O robô nunca mexe nos componentes do Flet diretamente; ele envia eventos (`log`, `resultado`, `contador`, `fim`, `pedir_login`, `pedir_ok_manual`), e a interface os consome. Para pedidos que precisam de resposta humana (login e validação manual), o robô espera um `Event` que a interface dispara ao clicar em "Confirmei" ou "Cancelar".

## Configuração

1. Python (o venv do projeto usa 3.14) e dependências:
   ```bash
   pip install -r requirements.txt
   ```
   A versão do Flet está fixada em `0.28.3`. **Não atualize**: a partir da 1.0 a API é assíncrona e o modelo de threads do projeto quebra.
2. (Opcional) Chave da IA:
   ```bash
   set GEMINI_API_KEY=sua-chave
   ```
3. (Opcional) `credenciais.py` com `FIREBASE_URL` e `FIREBASE_SECRET`. Hoje o código não usa Firebase; o arquivo só é lido se existir.

## Regras (`config.json`)

- `whitelist_dominios`: domínios que contam como prova.
- `blacklist_padroes`: trechos de URL que não servem como prova.
- `resultado_invalido_texto_opcao`, `comentario_staff_template`, `texto_botao_notificar`: textos usados no painel da GC.

Atenção: ao iniciar, a aplicação tenta baixar o `config.json` do repositório no GitHub e só usa o arquivo local se a busca falhar. Alterações locais só valem depois de publicadas no repositório.

## Build (PyInstaller)

```bash
pyinstaller --noconfirm --onedir --windowed --name "GC ToxiCleaner" app.py
```

## Pendências conhecidas

- O `versao.json` ainda não é consumido pelo código e a versão da interface (`VERSAO_ATUAL`) não bate com ele. O auto-update descrito em versões anteriores não está no código atual.
- `legado/app_prototipo.py` é o protótipo antigo da interface, mantido só como referência. Pode ser apagado.
- Devolução de RP e histórico no Firebase não fazem parte do código atual.
