"""Regras (puras, sem Flet) da alça arrastável da barra lateral.

A borda direita do menu é uma alça: arrastar redimensiona em tempo real e a barra FICA exatamente onde foi solta
(largura livre entre `LARGURA_ARRASTO_MIN` e `largura_maxima`). Sem encaixes: só arrastar até quase zero
(`LIMIAR_OCULTO`) esconde a barra (largura 0, sobra a alça na borda da janela). Os rótulos aparecem quando cabem
(`LIMIAR_TEXTO`); mais estreita, ficam só os ícones. O clique na alça alterna completo <-> só ícones. A barra NUNCA
some por completo: a alça tem sempre pelo menos `LARGURA_MIN_VISIVEL` px, clicável, para reabrir.
"""
from app import tema as T

MODOS = ("expandido", "icones", "oculto")
LARGURA_COMPLETA_MIN = T.LARGURA_MENU                      # menu completo nunca fica mais estreito que isto
LARGURA_COMPLETA_MAX = 560                                 # teto do arraste (janela grande)
FRACAO_JANELA_MAX = 0.6                                    # ... e no máximo 60% da largura da janela
LARGURA_COMPLETA_MIN_ESTREITA = 240                        # mesmo em janela pequena dá para arrastar até aqui
LARGURA_ARRASTO_MIN = 56                                   # mais estreita que isto só escondendo a barra
LIMIAR_TEXTO = 150                                         # a partir daqui os rótulos cabem; abaixo, só ícones
LIMIAR_OCULTO = 24                                         # arrastado abaixo disto, a barra fica oculta
LARGURA_MIN_VISIVEL = 10                                   # o que sobra da barra quando ela é recolhida ao máximo
LARGURA_ALCA = 10                                          # nunca menor que LARGURA_MIN_VISIVEL (vale também no meio do arrasto)
LARGURA_ALCA_OCULTA = 12                                   # com a barra oculta a alça fica mais fácil de achar (traz um ícone)
DURACAO_ANIMACAO_MS = 260                                  # abrir/recolher: largura com curva suave
DURACAO_FADE_MS = 160                                      # textos aparecem/somem com fade


def largura_maxima(largura_janela=None):
    """Teto da barra: o menor entre 560 px e 60% da janela (nunca abaixo de 240 px)."""
    teto = LARGURA_COMPLETA_MAX
    if isinstance(largura_janela, (int, float)) and largura_janela > 0:
        teto = min(teto, int(largura_janela * FRACAO_JANELA_MAX))
    return max(LARGURA_COMPLETA_MIN_ESTREITA, teto)


def limitar_completa(largura, largura_janela=None):
    """Largura livre da barra dentro dos limites: a que o usuário soltou, só limitada pelo mínimo e pelo teto."""
    try:
        w = int(largura) if isinstance(largura, (int, float, str)) else LARGURA_COMPLETA_MIN
    except (TypeError, ValueError):
        w = LARGURA_COMPLETA_MIN
    return max(LARGURA_ARRASTO_MIN, min(largura_maxima(largura_janela), w))


def modo_para_largura(largura):
    """Ao soltar: só esconde se arrastou até quase zero; senão a barra fica na largura livre (sem encaixes)."""
    return "oculto" if largura < LIMIAR_OCULTO else "expandido"


def largura_do_modo(modo, largura_completa=LARGURA_COMPLETA_MIN, largura_janela=None):
    if modo == "oculto":
        return 0
    if modo == "icones":
        return T.LARGURA_MENU_ICONES
    return limitar_completa(largura_completa, largura_janela)


def texto_visivel(largura):
    """Com a barra mais estreita do que cabem os rótulos, eles somem (fade) e ficam só os ícones."""
    return largura >= LIMIAR_TEXTO


def alternar(modo):
    """Clique na alça: completo <-> só ícones; oculto reabre no completo."""
    return "icones" if modo == "expandido" else "expandido"


def estado_salvo(modo, largura, largura_janela=None):
    """Valida o que veio do armazenamento (nunca confia): devolve (modo, largura_completa)."""
    if modo not in MODOS:
        modo = "expandido"
    return modo, limitar_completa(largura, largura_janela)
