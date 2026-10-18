"""Regras (puras, sem Flet) da alça arrastável da barra lateral.

A borda direita do menu é uma alça: arrastar redimensiona em tempo real. A largura "completa" varia entre
`LARGURA_COMPLETA_MIN` e `LARGURA_COMPLETA_MAX`; ao arrastar abaixo de `LIMIAR_ICONES` a barra encaixa em
"só ícones" e, abaixo de `LIMIAR_OCULTO`, em "oculto" (largura 0, sobra só a alça na borda da janela).
"""
from app import tema as T

MODOS = ("expandido", "icones", "oculto")
LARGURA_COMPLETA_MIN = T.LARGURA_MENU                      # menu completo nunca fica mais estreito que isto
LARGURA_COMPLETA_MAX = 360
LIMIAR_ICONES = (T.LARGURA_MENU_ICONES + LARGURA_COMPLETA_MIN) // 2   # abaixo: encaixa em só ícones
LIMIAR_OCULTO = T.LARGURA_MENU_ICONES // 2                 # abaixo: encaixa em oculto
LARGURA_ALCA = 8
LARGURA_ALCA_OCULTA = 14                                   # com a barra oculta a alça fica mais fácil de achar


def limitar_completa(largura, largura_janela=None):
    """Largura do menu completo dentro dos limites (e sem passar de ~40% de uma janela estreita)."""
    try:
        w = int(largura)
    except (TypeError, ValueError):
        w = LARGURA_COMPLETA_MIN
    teto = LARGURA_COMPLETA_MAX
    if isinstance(largura_janela, (int, float)) and largura_janela > 0:
        teto = min(teto, max(LARGURA_COMPLETA_MIN, int(largura_janela * 0.4)))
    return max(LARGURA_COMPLETA_MIN, min(teto, w))


def modo_para_largura(largura):
    """Modo em que a barra encaixa para uma largura arrastada (limiares de snap)."""
    if largura < LIMIAR_OCULTO:
        return "oculto"
    if largura < LIMIAR_ICONES:
        return "icones"
    return "expandido"


def largura_do_modo(modo, largura_completa=LARGURA_COMPLETA_MIN):
    if modo == "oculto":
        return 0
    if modo == "icones":
        return T.LARGURA_MENU_ICONES
    return limitar_completa(largura_completa)


def alternar(modo):
    """Clique na alça: completo <-> só ícones; oculto reabre no completo."""
    return "icones" if modo == "expandido" else "expandido"


def estado_salvo(modo, largura, largura_janela=None):
    """Valida o que veio do armazenamento (nunca confia): devolve (modo, largura_completa)."""
    if modo not in MODOS:
        modo = "expandido"
    return modo, limitar_completa(largura, largura_janela)
