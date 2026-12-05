# app_unico: casca e servidor (passo 0)

Quem escreve seção (Garga em `secoes/smurf/`, Replay em `secoes/partida_dados/`, depois os outros): **leia "Contrato de rotas"**.

## Como rodar

```
cd ToxiBot-app-unico
..\ToxiBot\.venv\Scripts\python.exe -m app_unico              # janela PyWebView
..\ToxiBot\.venv\Scripts\python.exe -m app_unico --navegador  # navegador padrão (desenvolvimento)
..\ToxiBot\.venv\Scripts\python.exe -m app_unico --sem-janela # só o servidor
..\ToxiBot\.venv\Scripts\python.exe -m pytest tests\app_unico
```

- Precisa de `pywebview` (instalado no venv do ToxiBot: pywebview 6.2.1, que traz pythonnet, clr_loader, bottle e proxy_tools). Falta acrescentar em `requirements.txt`.
- Porta **8770** fixa. Ocupada, usa a reserva **8772** e avisa quem ocupa (o Painel de Smurf antigo também usa a 8770). Nunca sorteia porta.
- Porta **8773** fixa, sem reserva: páginas antigas do Replay (replay 2D, voz, chat, log, alertas, provas), só leitura, em origem separada para o JS delas não alcançar o token do app. Sobe no primeiro `partida/abrir`; é o único endereço aceito em `frame-src`.
- Sem build em `app_unico/estatico/index.html`, serve a página provisória de `app_unico/placeholder/`. O build do Front (`web/app-unico`) deve sair em `app_unico/estatico/`.
- Dados do app em `%LOCALAPPDATA%\ToxiGarga` (logs, arquivos, armazenamento da janela). Nunca no OneDrive nem no repositório.
- Segunda abertura: o mutex nomeado impede um segundo servidor; ela traz a janela para a frente e a primeira gera chave nova.

## Contrato de rotas (para as seções)

Uma seção é uma pasta `app_unico/secoes/<secao>/` com `__init__.py` e `api.py`. O servidor descobre `api.py` sozinho. O `api.py` expõe até **dois dicionários**:

```python
# app_unico/secoes/smurf/api.py
from app_unico.contrato import ErroDeRota

def pares(params: dict) -> dict:            # função PURA: recebe o JSON do corpo, devolve dict
    if not params.get("periodo"):
        raise ErroDeRota(400, "periodo_obrigatorio")     # erro previsto: status + código curto, sem dado de jogador
    return {"pares": [...]}

ROTAS_LER = {"pares": pares}                # leitura: POST /api/smurf/pares, token `ler`
ROTAS_AGIR = {}                             # AÇÃO REAL: só do passo 8 em diante (hoje, 501 e a função nem é chamada)
```

Regras do contrato:

1. **URL**: `POST /api/<secao>/<rota>` com `Content-Type: application/json` e o objeto no corpo (vira `params`). Nomes: `[a-z][a-z0-9_]{0,40}`. Toda rota é POST (até as de leitura): a conferência de Origin vale para todas.
2. **Função pura**: `def rota_x(params: dict) -> dict`. Nada de HTTP, cabeçalho, token ou `print`. Tem de devolver `dict` serializável em JSON (outro tipo vira 500).
3. **Erro previsto**: `raise ErroDeRota(status, "codigo_curto")`. Qualquer outra exceção vira 500 `{"erro": "erro_interno"}` e o log guarda **só o tipo** da exceção (E2): não coloque Steam, nick nem texto de página na mensagem da exceção mesmo assim.
4. **Reaproveite os módulos atuais por import** (`modulos/garga/painel_smurf/*`, `toxigarga_core/*`...). Não reescreva regra de negócio nem trava de alvo.
5. **Leitura só lê**: nada que clique, grave, puna, alerte ou marque. O que muda estado é `ROTAS_AGIR`.
6. **ROTAS_AGIR (passo 8)**: exigem token `acao` (uso único, 120 s, preso ao pedido) e passam por `toxigarga_core/acoes/registro.py` (reserva antes de agir, `NadaAplicado` só quando nada foi aplicado). Até lá o servidor responde **501 `acao_real_desligada`** e **não chama a função**. Não coloque ação real em `ROTAS_LER`.
7. **Rotas reservadas do servidor**: `/api/sessao`, `/api/acao/preparar` (token `ler`) e `/api/acao/confirmar` (token `acao`): só `toxi.punir`, em PC com a chave (passo 8c); o resto é 501. Não use a seção `acao`.
8. **Seção que não importa** não derruba o app: fica em `Registro.falhas` e o log guarda só o nome da seção e o tipo do erro. Rotas duplicadas ou nomes inválidos também recusam a seção inteira.
9. **Arquivos grandes** (áudio, demo): não devolva bytes por JSON. Registre no `IndiceArquivos` (`app_unico/arquivos.py`: `registrar(caminho, caso, mime)`, o caminho tem de estar dentro da pasta de arquivos do app) e devolva o **ID opaco**; o front pede `GET /arquivo/<id>?t=<token arquivo>` (token do escopo `arquivo`, preso ao caso, 10 min, emitido por `Tokens.emitir_arquivo(caso)`). Tipos permitidos: `audio/*`, `video/mp4|webm`, `application/octet-stream`; nunca HTML/SVG/JS.
10. **Logs**: use `logging.getLogger("app_unico.<secao>")`. O filtro apaga Steam64, e-mail, IP, UUID e token, mas **não escreva** ID de jogador, Steam, nick, voz, IP, e-mail, HWID, nome de PC, token, cookie nem chave: pode número do caso, tipo do erro e código curto (regra E).
11. **Testes**: chame a função direto (`pares({...})`) e, se quiser, registre em `Registro().adicionar("smurf", ler=ROTAS_LER)` e fale com o servidor de teste (`tests/app_unico/conftest.py` tem `app`, `pedir`, `sessao`).

## Passo 8a: preparar e confirmar (`acoes_fluxo.py`)

Três portas: `config.ACOES_REAIS_LIGADAS`, o dono do tipo (`toxigarga_core/acoes/donos.py` + `registro.db` do PC) e um `Caminho` registrado. Desde o 8c só `toxi.punir` passa (ver abaixo); resolver ação incerta pelo app segue desligado.

Corpo: `preparar` `{tipo, caso, decisao, letras}`; `confirmar` os mesmos mais `confirmacao`. `caso` é opaco (`c_...`), criado pelo Python; letras A a F; campo a mais é 400. Códigos: 400 entrada; 403 `pedido_diferente`; 401 `pedido_vencido`; 409 `aguarde_15s`, `outra_acao_em_andamento`, `sem_report`, `conta_sem_identificador`, `nao_esta_incerta`, `sem_ficha`, `ficha_mudou`, `ficha_velha`, `conta_punida_ha_pouco`, `alvo_nao_conferido`, `nada_aplicado`; 502 `resultado_incerto`; 503 `registro_indisponivel`. Já registrada: 200 `{executada: false, estado, hora}`.

**Correções da revisão do Cyber (29/11, `REVISAO_CYBER_PASSO8.md`), tudo ainda desligado:**
- G1: o `Caminho` tem `ler_alvo(pedido) -> Prova(report, contas)` e `espaco` ("gc", "steam"); quem compara o cabeçalho e cada letra é o fluxo. `Pedido` é `(report, contas letra->id, resumo, ficha_lida_em)`. `acoes_caso.montar_do_caso` monta a partir do Caso aberto e sem `lida_em` ao vivo cai em `ficha_velha`.
- G2: `executar(pedido, guarda)` só grava por `guarda.gravar(letra, clicar, assentar)`: confere antes, clica, assenta (voltar ao report depois do Salvar) e confere de novo. Falha, letra sem gravar ou `NadaAplicado` depois de clique viram `incerto`.
- G4: o registro reserva por conta no mesmo report (todos os `*.punir` juntos); espaço de identificador diferente no report também recusa.
- M1: leitura em `/api/acoes_pendentes/lista` (número, letras, tipo, hora; só leitura). Resolver: `preparar`/`confirmar` com `{tipo: "registro.resolver", id, decisao: aplicada|nao_aplicada}`, ligado desde 30/11 (`montar_fluxo` passa `resolver_incertos=True`).
- M2: ação sem número de report é recusada (`sem_report`) até haver validade decidida. M3: o resumo entra no hash (nada volátil nele). M4: `sem_decisao` e `nada` não entram em caminho. M5: `preparar` com `{secao, ...}` responde 501. M6: nova abertura derruba o token `acao`.

**Antes de ligar qualquer tipo (8c, com revisão do Cyber):**
- G3 (pendente): o Clássico daquele tipo passar a consultar `donos.quem_aplica`, recusar, e reservar no mesmo `registro.db`;
- `ler_alvo` e executor reais de cada caminho, com teste do 186184; o executor não pode clicar fora da guarda (teste estático);
- o mesmo `espaco` (mesmo identificador) em todos os caminhos de punição;
- o que a confirmação mostra para o staff bater a letra com a GC (decisão do Celso; hoje só número e letras);
- M2: validade da chave `alt:` (Smurf e Comparar contas);
- os 30 min por conta ficam só em memória (o registro barra o mesmo report; outro report, não);
- processo morto no meio: o registro mostra `em_andamento` por 10 min e só depois `incerto` (nos dois, recusa);
- o sal do registro não é recriado com ações gravadas (falha fechada, `registro_indisponivel`);
- seções de leitura já importam `modulos.garga.core` (Scanner) e `painel_smurf.servidor` (Smurf); o teste estático proíbe os executores nos imports diretos, não nos indiretos.

## Passo 8c: caminho real de `toxi.punir`, LIGADO por PC (29/11/2026)

- Contrato da tela em `CONTRATO_8C.md`; porta do motor em `modulos/garga/PORTA_8C.md`; adaptador em `caminho_novo.py` (única exceção do teste de executores; só o `__main__.ligar_acoes` o importa).
- **Dono por PC** (30/11/2026): sem nada gravado, as ações são do app novo (`registro.DO_APP_POR_PADRAO`) e os programas antigos com a trava recusam. Volta de emergência: `Voltar ao Classico (emergencia).bat` (no `.exe`, `voltar_punir_ao_classico.bat`); desfazer: `--chave todos app`.
- Trava G3 no Clássico: `41ceb60`/`bb4e3ea` do repositório `ToxiBot`. Um Clássico mais antigo IGNORA a trava e pode punir duas vezes: atualizar todos os PCs antes de ligar a chave em qualquer um deles. O `registro.db` é por PC: ele não enxerga o que outro PC fez.
- Conta punida entra no `punicoes_aplicadas.json` (o mesmo do Clássico). O report continua em "Revisão manual" na lista salva; o registro impede repetir.
- Ação "incerta" feita pelo app não tem botão de resolver em nenhum dos dois: conferir no site; o report fica travado.
- No `.exe`, sem `pasta_classico.txt` válido o caminho não é ligado e `--toxi-punir app` é recusado.
- Incerta feita pelo Clássico com a chave no app só se resolve voltando a chave (`voltar_punir_ao_classico.bat`).
- Chave geral: `config.ACOES_REAIS_LIGADAS = False` desliga tudo no próximo build.

## Passo 8b: Caso aberto, só leitura e simulação

Reports > Caso aberto (`secoes/caso_aberto/`, formato das respostas no `LEIAME.md` de lá). `ROTAS_AGIR` vazio: a "simulação" só calcula o que aconteceria, sem token, registro, fluxo do 8a, navegador, GC ou EMAC. Caso aberto = report salvo em "Revisão manual" (**escolha provisória**: a Análise roda ao vivo na GC e não deixa casos em andamento salvos). A tela recusa resposta fora do formato: mudou `modulos/toxi/decisao.py` ou a seção, muda `web/app-unico/src/reports/casoAberto.ts` junto. Rodando do worktree, os dados lidos são os do worktree, não os da pasta `ToxiBot`.

## Segurança (resumo; o texto completo é `REGRAS_SEGURANCA_APP.md`)

- Host exato `127.0.0.1:<porta>` (421); Origin exato nos POST (403); só JSON até 64 KB (415, 411, 413); sem CORS (OPTIONS 405); CSP `'self'` e `no-store`.
- Tokens: `ler` (12 h), `arquivo` (10 min, de um caso), `acao` (uso único, 120 s). Um escopo não vale no outro. A chave de abertura vai só em `#k=`, é de uso único e vira sessão; uma abertura nova derruba as sessões antigas.
- O front manda **letras**, nunca IDs; quem monta o pedido e confere o alvo é o Python (passo 8).

## Como uma seção pede um áudio (ou qualquer arquivo)

O áudio nunca vai por JSON nem por caminho. O fluxo é sempre o mesmo e o núcleo faz o resto:

1. A seção expõe `definir_indice(indice)` no `api.py`. O servidor chama isso sozinho ao subir (`Registro.ligar_indice`), com o `IndiceArquivos` dele, cuja raiz é `%LOCALAPPDATA%\ToxiGargarquivos`. Guarde o índice num global do módulo (veja `secoes/smurf_voz/api.py`).
2. O arquivo tem de estar **dentro dessa pasta** (a seção grava o trabalho em `arquivos\<secao>\...`). Fora dela, ou por link simbólico, junção ou `..`, `registrar` recusa (`ArquivoRecusado`).
3. A rota de **leitura** registra o arquivo e devolve só o ID e o caso, nunca o caminho:
   ```python
   id_ = indice.registrar(caminho, caso, "audio/mpeg")     # mime da lista fechada: audio/*, video/mp4|webm, octet-stream
   return {"ok": True, "arquivo": id_, "caso": caso}
   ```
4. O **servidor acrescenta** `url` e `expira_em` à resposta: `{"arquivo": id, "caso": caso, "url": "/arquivo/<id>?t=<token>", "expira_em": ...}`. O token é do escopo `arquivo`, preso àquele caso e vale 10 min. Só ganha `url` o ID que existe no índice e é do mesmo caso: ID inventado ou de outro caso não ganha token, e a seção não emite token nenhum.
5. O front usa a `url` direto (`<audio src={url}>`). Aceita `Range`. Venceu o token: pede a rota de novo (o ID vale enquanto o app estiver aberto).

Exemplo pronto: `POST /api/smurf_voz/audio` com `{comparacao, letra, nome}`. Não existe rota que liste arquivos nem que receba caminho; a tela manda letras e nomes de trecho, o Python resolve.

## Perfil do navegador, login e logs (regras F3, F4, E)

- Estas duas travas moram em `toxigarga_core` de propósito: o `core.py` antigo e as automações importam delas e `toxigarga_core` sempre vai no executável (`app_unico` poderia não ir). Teste: `toxigarga_core` nunca importa `app_unico`.
- **Um perfil, um dono (F4)**: `toxigarga_core/seguranca/perfil_lock.py` (importe daqui; `app_unico/perfil_lock.py` é só um re-export do caminho antigo). `with usar_perfil(pasta_do_perfil, lock_local=core._lock_navegador):` pega o mutex nomeado do Windows daquele perfil (vale entre processos) e depois o lock local do core. Ocupado além da espera: `PerfilOcupado` e nada é aberto. O mutex é da thread que o pegou (adquirir e liberar na mesma thread); dono que morreu não trava o perfil.
- **Login é do staff (F3)**: `toxigarga_core/seguranca/login.py` (idem: `app_unico/login.py` é re-export). `esperar_login(esta_logado)` só observa; nunca digita nem clica nem navega; limite de 10 min, depois `LoginNaoFeito` e a ação nem começa. Chame antes de qualquer ação real.
- **Logs**: `logs.configurar(pasta)` põe o arquivo e o filtro (Steam, e-mail, IP, UUID, token, `logmask`) nos loggers `app_unico`, `modulos` e `toxigarga_core` e em todos os handlers do root. Chame depois de criar os outros handlers. `logs.desinstalar()` desfaz (testes).
- **Tempos**: socket parado por mais de `config.TEMPO_SOCKET_S` (10 s, o mesmo do Painel antigo) é derrubado. Uma rota que espera o navegador não é cortada por isso (a espera não usa o socket); o limite dela é o do navegador, `config.PRAZO_ROTA_NAVEGADOR_S` = `navegador.PRAZO_TAREFA_SEG` = 15 min, e o front precisa esperar esse tempo.

## Testes gerais de segurança

- **H2** (`tests/app_unico/test_h2_fixtures.py`): varre as pastas de amostras (`tests/fixtures`, `tests/garga/dados`, `tests/toxi/fixtures_rp` e qualquer pasta `fixtures`/`dados`/`amostras` nova de `tests/`) e reprova e-mail fora de `exemplo.test`, IP fora das faixas de documentação (203.0.113.x, 192.0.2.x, 198.51.100.x), Steam64 fora do falso, UUID fora de `0000…`, número de report real, Bearer, JWT, cookie e token/campo oculto. Pasta de HTML nova que a varredura não enxerga também reprova. A checagem é testada com dado plantado.
- **I1** (`tests/app_unico/test_i1_nunca_le_obsidian_nem_cx.py`): estático. Nenhum literal, import ou nome em `app_unico/**/*.py` e em `web/app-unico/src` pode citar o vault do Obsidian, `Senhas.md` nem o CX (`cx.gamersclub`, `cx-replaygc`...). Docstring e comentário podem dizer que "não lê". Uma exceção (ex.: o passo 8 do Toxi gravar no CX) só entra com decisão do Cyber, no dicionário `PERMITIDOS` do teste.

## O que ainda não existe (fica para depois)

**Pendente (dono: Garga, arquivos do Painel antigo e do core)**: o Painel antigo e as automações do Garga ainda NÃO usam `usar_perfil`; enquanto não usarem, o app novo só exclui outro processo que também use o mutex. É preciso ligar `usar_perfil` onde o core abre o `PerfilGarga` (`modulos/garga/core.py`, `painel_smurf/navegador.py`).


Ação real (passo 8); `preparar`/`confirmar` de verdade; trava de 15 s; `PerfilApp` ligado à abertura (existe `perfil.criar_do_garga`, não chamada); migração dos dados antigos.

## Login nas leituras (30/11, ordem do Celso)

Nenhuma leitura tem segunda etapa: se cair no login da GC, do EMAC ou do admin, a janela do navegador vem sozinha para a
frente já na tela de login, o staff entra (o robô nunca digita), a janela volta para fora da tela e a mesma leitura
continua. 10 min sem login: a leitura para sem dado.

`POST /api/nucleo/login {}` (token `ler`) → `{"aguardando": bool}`: a tela consulta (a cada ~2 s) enquanto qualquer
leitura roda, inclusive nas rotas que ficam bloqueadas (`report_vivo/ler`, `acao/preparar`, `acao/confirmar`), e mostra
"Aguardando login no navegador". O Replay é outro processo e não entra nesse aviso.
