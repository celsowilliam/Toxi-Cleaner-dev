"""Tokens visuais do app unificado (paleta do Garga Intel: preto e cinza, cor só para estado)."""

NOME_APP = "ToxiCleaner + Garga Intel"
VERSAO_APP = "1.5.1"

# Fundo e superfícies (cinzas da referência: base #1E1E1E, grade #272727 a cada 20 px)
BG_BASE = "#1E1E1E"       # fundo do app (shell e módulos usam este único token)
BG_SURFACE = "#242424"    # menu, cards grandes, tabelas
BG_CARD = "#262626"       # cards menores / itens de lista
BG_INPUT = "#2C2C2C"      # campos, chips e itens selecionados
COR_HOVER = "#2A2A2A"
BORDER_COLOR = "#2E2E2E"
BORDER_HOVER = "#3f3f46"
COR_GRADE = "#272727"
PASSO_GRADE = 20

COLOR_BRAND = "#d4d4d4"
COLOR_SUCCESS = "#9fd3b0"
COLOR_DANGER = "#e07070"
COLOR_WARN = "#e0c27a"
# Logo e ícone do app (emblema "G" da GamersClub). Ficam em app/assets/logo e entram no pacote (spec: datas).
PASTA_ASSETS = "app/assets"
ICONE_JANELA = "logo/app_icone_gc.ico"      # relativo a PASTA_ASSETS (é assim que o Flet resolve window.icon)
LOGO_MENU = "app/assets/logo/gc_logo_64.png"
COLOR_ACCENT = "#8ab4e8"   # destaque com propósito: ação de análise e item selecionado

TEXT_MAIN = "#fafafa"
TEXT_MUTED = "#9a9a9a"    # AA sobre BG_CARD e BG_INPUT (era #8c8c8c)
TEXT_FAINT = "#5e5e5e"    # só decorativo / desabilitado; nunca informação

# Análise de reports: cor só com significado (amarelo = pendente/alerta, verde = julgado/ok, vermelho = punição ativa/erro,
# azul = ação principal e seleção, cinza = o resto). Os *_BG são os fundos tintados das faixas.
BG_HOVER_CAMPO = "#323232"   # hover de segmento / card de prova / botão neutro
ACCENT_BG = "#343a41"        # prova selecionada, item da lista com foco de teclado
WARN_BG = "#403c32"          # faixa de aviso
SUCCESS_BG = "#373e39"       # faixa de concluído
DANGER_BG = "#403030"        # punição ativa e erro
COLOR_BAN = "#c25050"        # segmento Ban selecionado (texto branco)
COLOR_NADA = "#4a4a4a"       # segmento Nada selecionado
BTN_OFF_BG = "#333333"       # botão desabilitado
BTN_OFF_FG = "#707070"
BORDER_FOCUS = "#a3a3a3"     # foco de campo

LARGURA_MENU = 236
LARGURA_MENU_ICONES = 72
LARGURA_MENU_OCULTO = 44


def fundo_grade():
    """DecorationImage com a grade sutil repetida (tile 20x20 em app/assets). None se faltar o arquivo."""
    import base64
    import os

    import flet as ft

    caminho = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "grade_20.png")
    try:
        with open(caminho, "rb") as f:
            dados = base64.b64encode(f.read()).decode("ascii")
    except OSError:
        return None
    return ft.DecorationImage(src_base64=dados, repeat=ft.ImageRepeat.REPEAT, fit=ft.ImageFit.NONE)
