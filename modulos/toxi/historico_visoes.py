"""Dashboard "Histórico GC · Reports tratados" (extraído de visoes.py).

Os números vêm de bot/estatisticas.py: cada REPORT conta uma vez, mesmo que o robô passe várias vezes no mesmo
dia (regras de deduplicação no topo daquele módulo).
"""
from types import SimpleNamespace
from typing import Any, Dict

import flet as ft

from modulos.toxi.bot import estatisticas
from modulos.toxi.toxi_flet import (
    BG_BASE, BG_CARD, BG_SURFACE, BORDER_COLOR, BORDER_HOVER, COLOR_BRAND, COLOR_SUCCESS, TEXT_MAIN, TEXT_MUTED,
)

CH_GRAFICO = 220
LARG_BARRA = 14

# Cores por grupo (as já usadas no dashboard; Duplicado e Revisão manual ganharam cor própria).
CORES = {
    "aprovados": COLOR_SUCCESS, "smurf": "#b8a7d1", "sem_prova": "#e07070", "hack": "#d9b08c",
    "link": "#9bb8d6", "duplicado": "#e0c27a", "revisao": "#a6c9cf", "outros": "#5e5e5e",
}
SOMBRA = ft.BoxShadow(blur_radius=12, spread_radius=0, color="#00000033", offset=ft.Offset(0, 2))


def construir_historico(page: ft.Page, config_data: Dict[str, Any]) -> SimpleNamespace:
    grupos_visiveis = set(estatisticas.CHAVES)
    periodo_hist = {"atual": "mes"}
    chips_grupo: Dict[str, tuple] = {}
    chips_periodo: Dict[str, tuple] = {}
    nomes_periodo = dict(estatisticas.PERIODOS)
    kpis_hist = ft.Row(spacing=14)
    grafico_hist = ft.Row(spacing=4, vertical_alignment=ft.CrossAxisAlignment.END)
    eixo_hist = ft.Row(spacing=0)
    legenda_hist = ft.Row(spacing=18, wrap=True)
    lbl_pico_hist = ft.Text("", size=12, color=TEXT_MUTED)
    nota_hist = ft.Text("", size=11, color=TEXT_MUTED)

    def _alternar_grupo(chave):
        if chave in grupos_visiveis and len(grupos_visiveis) > 1:
            grupos_visiveis.discard(chave)
        else:
            grupos_visiveis.add(chave)
        atualizar()

    def _definir_periodo(chave):
        periodo_hist["atual"] = chave
        atualizar()

    def _chip_grupo(chave, rotulo):
        ponto = ft.Container(width=8, height=8, border_radius=4, bgcolor=CORES[chave])
        texto = ft.Text(rotulo, size=13, color=TEXT_MAIN)
        cont = ft.Container(
            content=ft.Row([ponto, texto], spacing=8, tight=True),
            padding=ft.padding.symmetric(horizontal=14, vertical=8), border_radius=20,
            on_click=lambda e, k=chave: _alternar_grupo(k), ink=True,
        )
        chips_grupo[chave] = (cont, ponto, texto)
        return cont

    def _chip_periodo(chave, rotulo):
        texto = ft.Text(rotulo, size=13, color=TEXT_MUTED)
        cont = ft.Container(
            content=texto, padding=ft.padding.symmetric(horizontal=16, vertical=8), border_radius=20,
            on_click=lambda e, k=chave: _definir_periodo(k), ink=True,
        )
        chips_periodo[chave] = (cont, texto)
        return cont

    def _kpi(titulo, valor, detalhe, cor):
        return ft.Container(
            content=ft.Column([
                ft.Container(width=28, height=3, bgcolor=cor, border_radius=2),
                ft.Text(titulo.upper(), size=11, weight=ft.FontWeight.BOLD, color=TEXT_MUTED),
                ft.Text(valor, size=28, weight=ft.FontWeight.BOLD, color=TEXT_MAIN),
                ft.Text(detalhe, size=12, color=TEXT_MUTED),
            ], spacing=6),
            bgcolor=BG_SURFACE, padding=18, border_radius=14, shadow=SOMBRA, expand=True,
        )

    def atualizar(*args):
        periodo = periodo_hist["atual"]
        try:
            base = estatisticas.carregar(config_data)
            serie = estatisticas.serie_periodo(base.unicos, periodo)
        except Exception:      # CSV ausente/ilegível: painel vazio em vez de quebrar a tela
            base, serie = estatisticas.Base(unicos=[]), estatisticas.serie_periodo([], periodo)
        r = estatisticas.resumo_serie(serie, grupos_visiveis)
        total, media = r["total"], r["media"]
        nome_periodo = nomes_periodo[periodo]
        kpis_hist.controls = [
            _kpi("Total no período", str(total), nome_periodo, COLOR_BRAND),
            _kpi("Média por barra", f"{media:.1f}".replace(".", ","), "Reports tratados em cada barra", "#a3a3a3"),
            _kpi("Pico", str(r["pico_valor"]), f"Em {r['pico_rotulo']}", "#d9b08c"),
            _kpi("Aprovados", f"{r['pct_aprovados']}%", f"{r['aprovados']} reports válidos", COLOR_SUCCESS),
        ]

        maximo = r["maximo"]
        n = len(r["barras"])
        barras, eixo = [], []
        passo = max(1, -(-n // 8))  # um rótulo a cada `passo` barras, no máximo cerca de 8 rótulos
        for i, (rotulo, valores, _soma) in enumerate(r["barras"]):
            segmentos = []
            for chave in estatisticas.CHAVES:
                v = valores[chave]
                if v:
                    altura = max(2, round(v * CH_GRAFICO / maximo))
                    segmentos.append(ft.Container(height=altura, width=LARG_BARRA, bgcolor=CORES[chave]))
            if not segmentos:
                segmentos = [ft.Container(height=3, width=LARG_BARRA, bgcolor=BORDER_COLOR, border_radius=2)]
            barras.append(ft.Column(list(reversed(segmentos)), spacing=0, height=CH_GRAFICO,
                                    alignment=ft.MainAxisAlignment.END, width=LARG_BARRA))
            if i % passo == 0:
                eixo.append(ft.Container(width=(LARG_BARRA + 4) * passo,
                                         content=ft.Text(rotulo, size=11, color=TEXT_MUTED, no_wrap=True)))
        grafico_hist.controls = barras
        eixo_hist.controls = eixo
        lbl_pico_hist.value = f"Máximo por barra: {maximo}"
        extras = base.linhas - base.linhas_invalidas - base.linhas_de_teste - len(base.unicos)
        nota_hist.value = (f"Cada report conta uma vez (status mais recente, no dia em que foi tratado pela 1ª vez). "
                           f"{len(base.unicos)} reports únicos em {base.linhas} linhas do histórico"
                           + (f"; {extras} repetições ignoradas." if extras > 0 else "."))

        legenda_hist.controls = [
            ft.Row([ft.Container(width=8, height=8, border_radius=4, bgcolor=CORES[c]),
                    ft.Text(r_, size=12, color=TEXT_MUTED)], spacing=6, tight=True)
            for c, r_, _d in estatisticas.GRUPOS
        ]

        for chave, (cont, texto) in chips_periodo.items():
            ativo = chave == periodo
            cont.bgcolor = COLOR_BRAND if ativo else BG_CARD
            texto.color = BG_BASE if ativo else TEXT_MUTED
            texto.weight = ft.FontWeight.BOLD if ativo else ft.FontWeight.NORMAL
        for chave, (cont, ponto, texto) in chips_grupo.items():
            ativo = chave in grupos_visiveis
            cont.bgcolor = ft.Colors.with_opacity(0.14, CORES[chave]) if ativo else BG_CARD
            ponto.bgcolor = CORES[chave] if ativo else BORDER_HOVER
            texto.color = TEXT_MAIN if ativo else TEXT_MUTED
        page.update()

    periodos_controles = ft.Row([_chip_periodo(c, r) for c, r in estatisticas.PERIODOS], spacing=8, wrap=True)
    grupos_controles = ft.Row([_chip_grupo(c, r) for c, r, _d in estatisticas.GRUPOS], spacing=8, wrap=True)

    pagina = ft.Column([
        ft.Row([
            ft.Column([
                ft.Text("HISTÓRICO GC", size=11, weight=ft.FontWeight.BOLD, color=COLOR_BRAND),
                ft.Text("Reports tratados", size=26, weight=ft.FontWeight.BOLD, color=TEXT_MAIN),
            ], spacing=4),
            periodos_controles,
        ], alignment=ft.MainAxisAlignment.SPACE_BETWEEN, vertical_alignment=ft.CrossAxisAlignment.END, wrap=True),
        grupos_controles,
        kpis_hist,
        ft.Container(
            content=ft.Column([
                ft.Row([
                    ft.Text("Reports por período", size=15, weight=ft.FontWeight.BOLD, color=TEXT_MAIN),
                    lbl_pico_hist,
                ], alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
                ft.Container(content=grafico_hist, height=CH_GRAFICO + 4),
                eixo_hist,
                legenda_hist,
                nota_hist,
            ], spacing=14),
            bgcolor=BG_SURFACE, padding=22, border_radius=14, shadow=SOMBRA,
        ),
    ], spacing=18, scroll=ft.ScrollMode.AUTO, expand=True)

    return SimpleNamespace(pagina=pagina, atualizar=atualizar, grupos_visiveis=grupos_visiveis, periodo=periodo_hist)
