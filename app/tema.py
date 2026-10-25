"""Tokens visuais do app unificado (paleta do Garga Intel: preto e cinza, cor só para estado)."""

NOME_APP = "ToxiCleaner + Garga Intel"
VERSAO_APP = "1.6"

# Grafite azulado profundo, superfícies em degraus claros e um único destaque violeta (cores de estado só com significado)
BG_BASE = "#0F1115"       # fundo do app
BG_SURFACE = "#171A20"    # menu, cards grandes, tabelas
BG_CARD = "#1C2027"       # cards menores / itens de lista
BG_INPUT = "#232832"      # campos, chips e itens selecionados
COR_HOVER = "#272D38"
BORDER_COLOR = "#2A303B"
BORDER_HOVER = "#3B4352"
COR_GRADE = "#14171C"
PASSO_GRADE = 20

COLOR_BRAND = "#9D8CFF"   # destaque principal: seleção, ação principal, foco
COLOR_SUCCESS = "#5FD39A"
COLOR_DANGER = "#F06B6B"
COLOR_WARN = "#EBC15A"
# Logo e ícone do app (emblema "G" da GamersClub). Ficam em app/assets/logo e entram no pacote (spec: datas).
PASTA_ASSETS = "app/assets"
ICONE_JANELA = "logo/app_icone_gc.ico"      # relativo a PASTA_ASSETS (é assim que o Flet resolve window.icon)
LOGO_MENU = "app/assets/logo/gc_logo_64.png"
COLOR_ACCENT = "#9D8CFF"   # destaque com propósito: ação de análise e item selecionado

TEXT_MAIN = "#F3F4F8"
TEXT_MUTED = "#9AA1AF"    # AA sobre BG_CARD e BG_INPUT (era #8c8c8c)
TEXT_FAINT = "#5B6270"    # só decorativo / desabilitado; nunca informação

# Análise de reports: cor só com significado (amarelo = pendente/alerta, verde = julgado/ok, vermelho = punição ativa/erro,
# azul = ação principal e seleção, cinza = o resto). Os *_BG são os fundos tintados das faixas.
BG_HOVER_CAMPO = "#2C3340"   # hover de segmento / card de prova / botão neutro
ACCENT_BG = "#2B2850"        # prova selecionada, item da lista com foco de teclado
WARN_BG = "#3A3324"          # faixa de aviso
SUCCESS_BG = "#1B3328"       # faixa de concluído
DANGER_BG = "#3A2226"        # punição ativa e erro
COLOR_BAN = "#D14B55"        # segmento Ban selecionado (texto branco)
COLOR_NADA = "#434A58"       # segmento Nada selecionado
BTN_OFF_BG = "#272C36"       # botão desabilitado
BTN_OFF_FG = "#6B7280"
BORDER_FOCUS = "#9D8CFF"     # foco de campo

LARGURA_MENU = 236
LARGURA_MENU_ICONES = 72
LARGURA_MENU_OCULTO = 44


def fundo_grade():
    """Sem grade: o fundo liso deixa as superfícies em degraus fazerem o trabalho. Mantido para compatibilidade."""
    return None


def _fundo_grade_antigo():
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
