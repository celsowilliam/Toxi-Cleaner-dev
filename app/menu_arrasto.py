"""Regras (puras, sem Flet) da alça arrastável da barra lateral.

A borda direita do menu é uma alça: arrastar redimensiona em tempo real. A largura "completa" varia entre
`LARGURA_COMPLETA_MIN` e `LARGURA_COMPLETA_MAX`; ao arrastar abaixo de `LIMIAR_ICONES` a barra encaixa em
"só ícones" e, abaixo de `LIMIAR_OCULTO`, em "oculto" (largura 0, sobra só a alça na borda da janela).
"""
from app import tema as T

MODOS = ("expandido", "icones", "oculto")
LARGURA_COMPLETA_MIN = T.LARGURA_MENU                      # menu completo nunca fica mais estreito que isto
LARGURA_COMPLETA_MAX = 320                                 # teto do arraste (janela grande)
FRACAO_JANELA_MAX = 0.35                                   # ... e no máximo 35% da largura da janela
LARGURA_CONTEUDO_MIN = 640                                 # o conteúdo principal nunca fica menor que isto
LARGURA_COMPLETA_MIN_ESTREITA = 200                        # em janela estreita o menu completo pode ficar um pouco menor
LIMIAR_ICONES = (T.LARGURA_MENU_ICONES + LARGURA_COMPLETA_MIN) // 2   # abaixo: encaixa em só ícones
LIMIAR_OCULTO = T.LARGURA_MENU_ICONES // 2                 # abaixo: encaixa em oculto
LARGURA_ALCA = 8
LARGURA_ALCA_OCULTA = 14                                   # com a barra oculta a alça fica mais fácil de achar


def largura_maxima(largura_janela=None):
    """Teto do menu completo: o menor entre 320 px, 35% da janela e o que deixa 640 px para o conteúdo."""
    teto = LARGURA_COMPLETA_MAX
    if isinstance(largura_janela, (int, float)) and largura_janela > 0:
        teto = min(teto, int(largura_janela * FRACAO_JANELA_MAX), int(largura_janela) - LARGURA_CONTEUDO_MIN)
    return max(LARGURA_COMPLETA_MIN_ESTREITA, teto)


def limitar_completa(largura, largura_janela=None):
    """Largura do menu completo dentro dos limites (mínimo do menu completo e teto da janela atual)."""
    try:
        w = int(largura)
    except (TypeError, ValueError):
        w = LARGURA_COMPLETA_MIN
    teto = largura_maxima(largura_janela)
    return max(min(LARGURA_COMPLETA_MIN, teto), min(teto, w))


def modo_para_largura(largura):
    """Modo em que a barra encaixa para uma largura arrastada (limiares de snap)."""
    if largura < LIMIAR_OCULTO:
        return "oculto"
    if largura < LIMIAR_ICONES:
        return "icones"
    return "expandido"


def largura_do_modo(modo, largura_completa=LARGURA_COMPLETA_MIN, largura_janela=None):
    if modo == "oculto":
        return 0
    if modo == "icones":
        return T.LARGURA_MENU_ICONES
    return limitar_completa(largura_completa, largura_janela)


def alternar(modo):
    """Clique na alça: completo <-> só ícones; oculto reabre no completo."""
    return "icones" if modo == "expandido" else "expandido"


def estado_salvo(modo, largura, largura_janela=None):
    """Valida o que veio do armazenamento (nunca confia): devolve (modo, largura_completa)."""
    if modo not in MODOS:
        modo = "expandido"
    return modo, limitar_completa(largura, largura_janela)
