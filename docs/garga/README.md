👨‍💻 DEV DOCS: Garga Intel - Enterprise Edition
Este documento contém a arquitetura técnica, fluxo de dados (Data Flow), peculiaridades de dependências e regras do algoritmo de clustering do sistema Garga Intel.

🏗️ Arquitetura do Sistema
O projeto utiliza o padrão Producer-Consumer para comunicar entre a Interface Gráfica (Flet) e os Workers de scraping/automação (Playwright), garantindo que a thread principal da UI nunca congele.

1. Estrutura de Diretórios
Plaintext
Gargamel/
├── .venv/                  # Ambiente virtual (Obrigatório, gerido pelo dev)
├── .env                    # Ficheiro não-comitado contendo SUPABASE_URL e SUPABASE_KEY
├── credentials.json        # Service Account GCP para o Gspread (Não-comitado)
└── src/
    ├── main.py             # UI, Gestão de Estado Flet, e Consumer Thread (_poll_fila)
    ├── core.py             # Lógica de Negócio, Classes de Worker (Threads) e Algoritmos
    ├── styles.py           # Constantes de Design System (Cores, Fontes, Dimensões)
    └── security.py         # Módulo Wrapper de Criptografia (Fernet/AES)
2. O Ecossistema e Fixação de Versões (CRÍTICO ⚠️)
Linguagem: Python 3.x
Bibliotecas Pip: flet==0.23.2, playwright, supabase, gspread, google-auth, cryptography, python-dotenv.

🚨 AVISO SOBRE O FLET (NÃO ATUALIZAR)
O projeto está estritamente "pinado" à versão flet==0.23.2.

Porquê? Versões posteriores do Flet introduziram Breaking Changes severas (remoção de ft.ElevatedButton, ft.OutlinedButton, e remoção dos submódulos ft.padding.symmetric / ft.padding.only).

Regras de UI Atuais:

Nunca usar symmetric ou only. O padding/margin deve ser passado como inteiro direto (ex: padding=10).

As cores e ícones usam snake_case (ft.colors.teal_500, ft.icons.security).

O arranque da aplicação é feito via ft.run(main), não via ft.app().

🔄 Fluxo de Dados (Data Flow & Threading)
Como o Playwright bloqueia a thread de execução, o sistema utiliza a biblioteca nativa threading acoplada à queue.Queue.

O Ciclo de Vida de uma Ação:
Trigger (UI): O dev clica em "Iniciar Varredura". A função _iniciar_varredura() no main.py limpa a interface.

Producer (core.py): Uma instância de GargaWorker (ou GargaEnforcer) é instanciada passando a fila_eventos e chamamos .start(). Esta classe herda de threading.Thread.

Processamento: O Worker abre o Playwright (modo Headless ou Headed, controlado pelo Switch "Modo Fantasma" da UI), faz a extração OSINT, valida HWIDs, etc.

Comunicação: O Worker não mexe na UI. Ele injeta tuplas na fila: self.fila.put(("progresso", valor, max_valor, "Texto")) ou self.fila.put(("resultado", dict_dados_extraidos)).

Consumer (main.py): Existe uma thread infinita em background (_poll_fila) que lê a fila a cada 0.1s (time.sleep(0.1)). Quando apanha um evento, atualiza o estado dos componentes Flet e chama page.update().

🧠 Algoritmos e Regras de Negócio Core
1. Sistema de Auditoria (Audit Trail)
Objetivo: Rastreabilidade governamental/militar de todas as ações.

Ficheiro: garga_audit.json (criptografado em disco com security.py).

Como funciona: A função registrar_auditoria("ACAO", "Detalhes") é invocada no core.py e main.py. O sistema limita a 2.000 registos (logs[-2000:]) para evitar estouro de memória no carregamento do Flet.

Decifragem: Só ocorre em runtime quando o dev clica no ícone de histórico no Header da UI.

2. Lógica de Clustering HWID (renderizar_resultados)
A complexidade principal da UI não é desenhar cards, mas descobrir ligações ocultas.

hw_frequencies: Conta quantas contas partilham o mesmo HWID.

physical_clusters: Agrupa contas pelo SYSTEM UUID (Placa-mãe) para detetar PCs que foram Formatados (mesmo UUID, diferentes Instalações Windows).

Identificação da Conta Principal (👑):

O algoritmo de "Desempate" é feito pelo Score (Pontuação GC):

+20.000 pts se for assinante.

+10.000 pts se for Verificado.

(Horas de CS / 10).

Quantidade de partidas jogadas nos últimos 4 meses.

O maior score vence. Em caso de empate de score, o desempate final é o Timestamp de Criação/Login mais antigo (Cronologia do HWID).

Tags (Badges) Inteligentes:

LAN House (🌐): Detetado se um HWID tem ≥ 5 contas vinculadas, ou se o Hostname contém "PC1", "LAN" ou RegExp PC-\d+.

PC Revendido (♻️): Detetado se a data do HWID de uma conta for > 180 dias em relação à conta "Principal", os emails forem diferentes e o Titular de Pagamento não coincidir.

Nick Similar: Normaliza os nicks (remove números por letras leetspeak 4->a, 1->i, remove carateres especiais) e compara se o nick/nome real de uma conta Smurf está contido no da Principal.

3. Automação de Enforcement (Bans)
Existem 3 modos de atuação geridos por GargaEnforcer:

Ban por Smurf: A UI exige 1 ID Principal e uma lista de Smurfs. Aplica a infração de contas múltiplas às smurfs e pontua a principal.

Inversão de Punição: Mesmo processo técnico, mas com flags de infração revertidas na plataforma.

Compartilhamento: Não existe "Main". A UI só recebe os IDs alvo, o robô entra no sistema e marca infração de "Partilha de Conta" a todos de igual para igual.

4. Cloud e Estado Persistente
Google Sheets (GargaSheetAPIWorker):

Autenticação via JWT (google.oauth2.service_account.Credentials).

Atualiza o placar de produtividade da equipa de forma assíncrona.

Supabase (get_supabase_client):

Sincroniza os contadores (Principais Punidas, Smurfs Banidas) associadas ao admin_id do operador logado.

🛠️ Procedimento de Debugging
Se tiveres de fazer manutenção no código e algo estiver a falhar:

Problemas Visuais (Ecrã Vermelho no Flet):
Garante que não inseriste nenhum ft.padding.symmetric ou ft.app() acidentalmente. Verifica os imports. Verifica se não atualizaste o flet sem querer.

Problemas de Automação (Playwright falha a extração):

Vai a main.py, desliga a flag Modo Fantasma na interface (Toggle switch no header).

Roda o bot. O Chromium vai abrir visível e poderás ver em que página o GamersClub/Steam está a bloquear o robô (ex: Cloudflare Turnstile, ou alteração de DOM do site).

Ajusta os seletores (page.locator()) no core.py.

Problemas de Login (GamersClub desconectou):

O código tem um evento_login.set(). Se o Playwright detetar que a sessão caiu, envia pedir_login para a fila.

A UI transforma os botões em "⚠ RESOLVER LOGIN". Ao clicar, a UI liberta o evento_login, permitindo que o dev resolva o Captcha manualmente na janela aberta do Playwright, devolvendo o controlo ao Worker.

Documentação gerada para manutenção interna. Se a estrutura do core.py for alterada, garanta que os payloads da queue mantêm a tupla exata esperada pelo _poll_fila.

## Núcleo compartilhado (toxigarga_core)

O Garga usa o pacote `Trabalho/toxigarga_core` (eventos, configuração, cifra e histórico) de forma opcional, via `src/nucleo.py`.
Instalação no venv: `.venv\Scripts\pip install -e ..	oxigarga_core --no-deps` (já instalado). Sem o pacote o app roda igual, com os mesmos valores.
`SHEET_ID`, `ABA_CONTAGEM` e `TABELA_STATS` agora vêm de `CONFIG` (padrões em `nucleo.PADROES_GARGA`; podem ser sobrescritos por `TOXIGARGA_GARGA__SHEET_ID` etc.). A chave Fernet e `security.py` NÃO foram alterados.


## Execução como pacote

`modulos/garga` é um pacote (imports relativos; entrada `main.executar()`). Rode com `.venv\Scripts\python -m src.main` a partir da raiz (o `Iniciar Garga Intel.bat` já faz isso). Rodar `python src\main.py` direto deixou de funcionar. No app unificado o pacote será `modulos.garga`.
