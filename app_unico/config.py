"""Constantes do app único. Nada aqui lê segredo nem dado de jogador."""
from __future__ import annotations

import os

HOST = "127.0.0.1"
PORTA_PADRAO = 8770          # A4: porta fixa (origem estável para o localStorage)
PORTA_RESERVA = 8772         # A4: única alternativa; nunca se sorteia porta
LIMITE_CORPO = 64 * 1024     # A1: 64 KB
# Passo 7: escuta das páginas antigas do Replay (secoes/partida), em ORIGEM SEPARADA para o JS delas nunca alcançar o
# token do app. Fixa, porque o volume por jogador fica no localStorage dessa origem.
PORTA_PAGINAS = 8773
PORTA_REPLAY = 8771           # as páginas do próprio Replay GC, mostradas em iframe (07/12); a mesma de secoes/replay/motor.py

# A2: validade por escopo (segundos)
VALIDADE_S = {"ler": 12 * 3600, "arquivo": 10 * 60, "acao": 120}

# Tempo de INATIVIDADE do socket (ler cabeçalho/corpo, escrever resposta). Mesmo valor do Painel antigo (TEMPO_CONEXAO = 10 s):
# sem isso um cliente que abre a conexão e não manda nada prenderia a thread para sempre. NÃO é o prazo do navegador.
TEMPO_SOCKET_S = 10

# Rota que espera o navegador (leitura do EMAC, login do staff...) bloqueia a thread da rota, não o socket: o socket só
# fica parado enquanto a função roda. O limite dessa espera é o do próprio navegador (painel_smurf.navegador.PRAZO_TAREFA_SEG
# = 15 min, que inclui os 10 min de login do EMAC). O front precisa esperar pelo menos isso, e a rota nunca deve passar
# desse prazo (o `TempoEsgotado` do navegador a corta antes). Constante só para os dois ficarem documentados juntos.
PRAZO_ROTA_NAVEGADOR_S = 15 * 60

# Passo 8c ligado por ordem do Celso (29/11/2026), SÓ para `toxi.punir` por `/api/acao/preparar` e `/api/acao/confirmar`.
# Em cada PC ainda falta o dono no registro (`--toxi-punir app`); sem ele a resposta é 501 e vale o Clássico.
# As rotas "agir" das seções continuam 501 SEM chamar a função. False desliga tudo.
ACOES_REAIS_LIGADAS = True

# Permissão por pessoa (login com a conta da GC, 07/12/2026). DESLIGADA: ligar só no release, depois da 0008 aplicada e de todos
# terem entrado (docs/core/login_0008.md).
BLOQUEIO_POR_PESSOA_LIGADO = False

# Limpar Toxi de verdade (ordem do Celso, 05/12/2026). Lista FECHADA: só estas rotas "agir" são chamadas, e só com o token
# `acao` (uso único, preso ao pedido). As demais "agir" continuam 501 SEM chamar a função (ex.: ferramentas_replay semana_limpar).
ROTAS_AGIR_LIBERADAS = frozenset({("limpar_toxi", "iniciar"), ("remocao_teste", "executar"), ("devolver_rp", "enviar"),
                                  ("devolver_rp", "enviar_jogador"), ("ferramentas_replay", "antigos_apagar")})
# Rotas de leitura que devolvem `pedido` e recebem em troca um token `acao` preso a ele (como /api/acao/preparar).
ROTAS_QUE_EMITEM_ACAO = frozenset({("limpar_toxi", "preparar"), ("remocao_teste", "preparar"), ("devolver_rp", "preparar"),
                                   ("devolver_rp", "preparar_jogador"), ("ferramentas_replay", "antigos_preparar")})

# REMOÇÃO DE TESTE (05/12/2026, ordem do Celso): desfaz no site UMA observação ou UM cartão C1 aplicado pelo teste na conta do
# próprio admin. Fica DESLIGADA: mude para True só durante o teste e volte a False depois. Ban não tem remoção aqui.
REMOCAO_DE_TESTE_LIGADA = False

# Importa o Replay GC ao abrir, em segundo plano (decisão do Celso, 28/11/2026). Copia nick, ID, frases e provas para o banco
# local; a partida apagada no Replay sai da tela Partida e há retenção de 40 dias (secoes/partida_dados). False desliga.
IMPORTAR_REPLAY_AO_ABRIR = True

NOME_MUTEX = "Local\\ToxiGargaAppUnico"
NOME_EVENTO_REABRIR = "Local\\ToxiGargaAppUnico.Reabrir"
TITULO_JANELA = "Atena"
# Versão deste app, igual à do `versao.json` publicado no release (a tela avisa quando o publicado for maior). Suba a cada release.
VERSAO_APP = "2.4"
BUILD = 12                    # número do release (unico-pre-10-12-<BUILD>); a atualização compara com ele

RAIZ_PACOTE = os.path.dirname(os.path.abspath(__file__))
PASTA_ESTATICO = os.path.join(RAIZ_PACOTE, "estatico")        # build do front (web/app-unico)
PASTA_PLACEHOLDER = os.path.join(RAIZ_PACOTE, "placeholder")   # usada só se não houver build
RAIZ_REPOSITORIO = os.path.dirname(RAIZ_PACOTE)
ICONE = os.path.join(RAIZ_REPOSITORIO, "app", "assets", "logo", "app_icone_gc.ico")     # janela e barra de tarefas
ID_NA_BARRA = "ToxiBot.AppNovo"          # sem isso o Windows agrupa a janela no ícone do Python


class PastaInvalida(RuntimeError):
    pass


def recusa_onedrive_ou_repo(caminho: str) -> str:
    """Dados do app nunca moram no OneDrive nem dentro do repositório (C5, F1)."""
    real = os.path.realpath(caminho)
    baixo = real.lower()
    if "onedrive" in baixo:
        raise PastaInvalida("pasta no OneDrive")
    repo = os.path.realpath(RAIZ_REPOSITORIO).lower()
    if baixo == repo or baixo.startswith(repo + os.sep):
        raise PastaInvalida("pasta dentro do repositório")
    return real


def pasta_dados() -> str:
    """%LOCALAPPDATA%\\ToxiGarga (fora do OneDrive e do repositório)."""
    base = os.environ.get("LOCALAPPDATA") or ""
    if not base:
        raise PastaInvalida("LOCALAPPDATA indisponível")
    return recusa_onedrive_ou_repo(os.path.join(base, "ToxiGarga"))
