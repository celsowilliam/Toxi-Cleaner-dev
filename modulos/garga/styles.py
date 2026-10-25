"""Tema visual do Garga Intel: preto e cinza, com cores só onde indicam estado.

`C` substitui `ft.Colors`. Nomes que existem aqui usam a paleta abaixo; os demais
caem no `ft.Colors` original, então nada quebra.
"""
import flet as ft

_CORES_FLET = ft.Colors

# ==========================================
# PALETA
# ==========================================

PALETA = {
    # Texto (do mais forte ao mais discreto)
    "WHITE": "#F3F4F8",
    "WHITE70": "#B4BAC6",
    "WHITE54": "#8D95A3",
    "WHITE38": "#5B6270",
    "WHITE24": "#3A404C",
    "WHITE10": "#1E222A",
    "BLACK87": "#0F1115",

    # Acento neutro (prata): títulos, destaques e estados em andamento
    "TEAL_300": "#C9BFFF",
    "TEAL_400": "#9D8CFF",
    "TEAL_500": "#7F6FE0",
    "TEAL_600": "#4B4290",

    # Estados (tons dessaturados: aparecem só quando há algo a comunicar)
    "RED_400": "#F5A3A3",
    "RED_500": "#F06B6B",
    "RED_700": "#8E2630",
    "RED_900": "#3A1A20",
    "ORANGE_300": "#e5c9a0",
    "ORANGE_400": "#d9b08c",
    "ORANGE_500": "#c9a27c",
    "ORANGE_700": "#6b4a2b",
    "AMBER": "#EBC15A",
    "AMBER_400": "#EBC15A",
    "GREEN_400": "#5FD39A",
    "GREEN_900": "#163026",

    # Clusters de hardware: tons distintos, mas discretos
    "BLUE_400": "#9bb8d6",
    "BLUE_700": "#2c3e55",
    "BLUE_900": "#16202d",
    "PURPLE_400": "#b8a7d1",
    "PURPLE_600": "#4a3d62",
    "CYAN_400": "#a6c9cf",
    "DEEP_ORANGE_800": "#5c3a22",
}


def with_opacity(opacidade, cor):
    """Aplica transparência. Cores hex usam o formato #AARRGGBB que o Flet aceita."""
    if isinstance(cor, str) and cor.startswith("#") and len(cor) == 7:
        alpha = round(opacidade * 255)
        return f"#{alpha:02x}{cor[1:]}"
    return _CORES_FLET.with_opacity(opacidade, cor)


class _Tema:
    with_opacity = staticmethod(with_opacity)

    def __getattr__(self, nome):
        if nome in PALETA:
            return PALETA[nome]
        return getattr(_CORES_FLET, nome)


C = _Tema()

# ==========================================
# SUPERFÍCIES E BORDAS
# ==========================================

# Fonte única das cores de fundo e borda: app/tema.py (app unificado). Fora dele (Garga isolado)
# valem os padrões abaixo.
try:
    from app import tema as _T
except ImportError:  # pragma: no cover
    _T = None

BG_MAIN = _T.BG_BASE if _T else "#0F1115"
BG_PANEL = _T.BG_SURFACE if _T else "#171A20"
BG_INPUT = _T.BG_INPUT if _T else "#232832"
BG_CARD = _T.BG_CARD if _T else "#1C2027"
BORDER_COLOR = _T.BORDER_COLOR if _T else "#2A303B"
BORDER_HOVER = _T.BORDER_HOVER if _T else "#3f3f46"

COLOR_TEAL = _T.COLOR_BRAND if _T else "#9D8CFF"
COLOR_DANGER = "#8E2630"  # fundo de botão destrutivo (o tema usa outro tom para texto de estado)
COLOR_WARN = _T.COLOR_WARN if _T else "#e0c27a"

# ==========================================
# CABEÇALHO DE PÁGINA (mesmo padrão das telas do Toxi: título 22 + subtítulo cinza)
# ==========================================

def cabecalho_pagina(titulo, subtitulo=""):
    cores_texto = _T.TEXT_MAIN if _T else "#fafafa"
    cor_sub = _T.TEXT_MUTED if _T else "#9a9a9a"
    itens = [ft.Text(titulo, size=22, weight=ft.FontWeight.BOLD, color=cores_texto)]
    if subtitulo:
        itens.append(ft.Text(subtitulo, size=13, color=cor_sub))
    return ft.Column(itens, spacing=2)


# ==========================================
# CAMPOS
# ==========================================

INPUT_STYLE = {
    "bgcolor": BG_INPUT,
    "border_color": "transparent",
    "focused_border_color": "#9D8CFF",
    "cursor_color": "#9D8CFF",
    "border_radius": 10,
    "content_padding": 16,
    "color": "#E6E8EE",
}

INPUT_STYLE_MULTI = {**INPUT_STYLE, "multiline": True}

INPUT_STYLE_OBS = {
    **INPUT_STYLE_MULTI,
    "min_lines": 2,
    "max_lines": 3,
    "text_size": 12,
}

DROPDOWN_STYLE = {
    "bgcolor": BG_INPUT,
    "border_color": "transparent",
    "focused_border_color": "#9D8CFF",
    "border_radius": 10,
}

# ==========================================
# BOTÕES
# ==========================================

BTN_PRIMARY = ft.ButtonStyle(
    shape=ft.RoundedRectangleBorder(radius=10),
    bgcolor="#9D8CFF",
    color="#0F1115",
    elevation=0,
    padding=18,
)

# Botão principal "Iniciar": cinza claro, hover mais claro, desabilitado/ocupado apagado
BTN_INICIAR = ft.ButtonStyle(
    shape=ft.RoundedRectangleBorder(radius=10),
    bgcolor={ft.ControlState.DEFAULT: "#9D8CFF", ft.ControlState.HOVERED: "#B5A8FF",
             ft.ControlState.DISABLED: BG_INPUT},
    color={ft.ControlState.DEFAULT: "#0F1115", ft.ControlState.DISABLED: "#6B7280"},
    overlay_color="#14000000",
    elevation={ft.ControlState.DEFAULT: 0, ft.ControlState.HOVERED: 2},
    padding=ft.padding.symmetric(horizontal=28, vertical=16),
    animation_duration=150,
)

BTN_DANGER = ft.ButtonStyle(
    shape=ft.RoundedRectangleBorder(radius=10),
    bgcolor=COLOR_DANGER,
    color="#F3F4F8",
    elevation=0,
    padding=18,
)

BTN_OUTLINE = ft.ButtonStyle(
    shape=ft.RoundedRectangleBorder(radius=10),
    color="#E6E8EE",
    side=ft.BorderSide(1, BORDER_HOVER),
    padding=15,
)