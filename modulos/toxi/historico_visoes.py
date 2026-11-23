"""Dashboard "Histórico GC · Reports tratados" (extraído de visoes.py), com animação lenta e fluida.

Números: bot/estatisticas.py (cada REPORT conta uma vez). Animação (estudo em docs/historico_animacao.md): o site
da GC anima a altura das barras com ease-out (~0,4 s); aqui a mesma curva, porém mais lenta (~900 ms):
- um conjunto FIXO de barras (pool) é reaproveitado: trocar de período só muda largura/altura (animadas), então
  barras que somem encolhem a zero e as novas crescem de zero, em vez de recriar o gráfico;
- ligar/desligar uma categoria anima a altura dos segmentos e o máximo reajusta com a mesma suavidade;
- os números dos cartões contam de um valor para o outro (tween em thread, ~30 quadros/s);
- ao abrir a tela, os cartões e as barras entram com fade e subida suaves.
"""
import threading
import time
from types import SimpleNamespace
from typing import Any, Callable, Dict, List, Optional

import flet as ft

from modulos.toxi import limpezas_por_dia, reports_equipe, reports_salvos
from modulos.toxi.bot import estatisticas
from modulos.toxi.toxi_flet import (
    BG_BASE, BG_CARD, BG_SURFACE, BORDER_COLOR, BORDER_HOVER, COLOR_BRAND, COLOR_SUCCESS, TEXT_MAIN, TEXT_MUTED,
)

CH_GRAFICO = 220
GAP = 4
MAX_BARRAS = 30
DURACAO_MS = 900
CURVA = ft.AnimationCurve.EASE_OUT_CUBIC      # ~ cubic-bezier(0.22, 0.61, 0.36, 1) do gráfico de bans da GC
LARG_MIN, LARG_MAX = 6, 56

# Cores por grupo (as já usadas no dashboard; Duplicado e Revisão manual ganharam cor própria).
CORES = {
    "aprovados": COLOR_SUCCESS, "smurf": "#b8a7d1", "sem_prova": "#e07070", "hack": "#d9b08c",
    "link": "#9bb8d6", "duplicado": "#e0c27a", "revisao": "#a6c9cf", "outros": "#5e5e5e",
}
SOMBRA = ft.BoxShadow(blur_radius=12, spread_radius=0, color="#00000033", offset=ft.Offset(0, 2))


def ease_out_cubic(t: float) -> float:
    t = min(1.0, max(0.0, t))
    return 1 - (1 - t) ** 3


def largura_barra(n: int, largura_total: float) -> int:
    """Largura de cada barra para `n` barras ocuparem ~`largura_total`, entre LARG_MIN e LARG_MAX."""
    if n <= 0:
        return LARG_MIN
    return max(LARG_MIN, min(LARG_MAX, int(largura_total / n) - GAP))


def altura_segmento(valor: int, maximo: int) -> int:
    return 0 if valor <= 0 else max(2, round(valor * CH_GRAFICO / max(1, maximo)))


class Animador:
    """Tween de números dos cartões (count-up/down). `tick` é público para testes com relógio falso."""

    def __init__(self, page, duracao: float = DURACAO_MS / 1000, fps: int = 30,
                 relogio: Callable[[], float] = time.monotonic, dormir: Callable[[float], None] = time.sleep) -> None:
        self.page, self.duracao, self.fps = page, duracao, fps
        self._relogio, self._dormir = relogio, dormir
        self._ativos: Dict[int, dict] = {}
        self._atual: Dict[int, float] = {}
        self._lock = threading.Lock()
        self._thread: Optional[threading.Thread] = None

    def numero(self, controle: Any, para: float, fmt: Callable[[float], str]) -> None:
        """Anima `controle.value` do valor mostrado até `para` (recomeça do valor atual se já estava animando)."""
        with self._lock:
            de = self._atual.get(id(controle), 0.0)
            self._ativos[id(controle)] = {"c": controle, "de": de, "para": float(para), "fmt": fmt, "t0": self._relogio()}
            rodando = self._thread is not None and self._thread.is_alive()
        if not rodando:
            self._thread = threading.Thread(target=self._laco, daemon=True, name="HistAnim")
            self._thread.start()

    def tick(self) -> List[Any]:
        agora = self._relogio()
        mudou, terminou = [], []
        with self._lock:
            itens = list(self._ativos.items())
        for chave, a in itens:
            p = ease_out_cubic((agora - a["t0"]) / self.duracao) if self.duracao > 0 else 1.0
            v = a["de"] + (a["para"] - a["de"]) * p
            a["c"].value = a["fmt"](v)
            self._atual[chave] = v
            mudou.append(a["c"])
            if p >= 1.0:
                terminou.append(chave)
        with self._lock:
            for k in terminou:
                self._ativos.pop(k, None)
        if mudou:
            try:
                self.page.update(*mudou)
            except Exception:
                pass
        return mudou

    def _laco(self) -> None:
        while True:
            self.tick()
            with self._lock:
                if not self._ativos:
                    return
            self._dormir(1.0 / self.fps)


class AnimadorInstantaneo:
    """Sem animação: aplica o valor final na hora (testes e telas que não precisam de contagem)."""

    def __init__(self, page=None) -> None:
        self.page = page

    def numero(self, controle: Any, para: float, fmt: Callable[[float], str]) -> None:
        controle.value = fmt(para)


def construir_historico(page: ft.Page, config_data: Dict[str, Any], animador: Any = None,
                        agendar: Optional[Callable[[float, Callable[[], None]], Any]] = None,
                        abrir_report: Optional[Callable[[Any], None]] = None,
                        copiar_url: Optional[Callable[[Any], None]] = None) -> SimpleNamespace:
    animador = animador or Animador(page)
    agendar = agendar or (lambda atraso, fn: (lambda t: (setattr(t, "daemon", True), t.start()))(threading.Timer(atraso, fn)))
    ANIM = ft.Animation(DURACAO_MS, CURVA)
    grupos_visiveis = set(estatisticas.CHAVES)
    periodo_hist = {"atual": "mes"}
    estado = {"primeira": True}
    chips_grupo: Dict[str, tuple] = {}
    chips_periodo: Dict[str, tuple] = {}
    nomes_periodo = dict(estatisticas.PERIODOS)

    # ---------------- cartões (valores animados por contagem) ----------------
    def _texto_kpi(valor="0"):
        return ft.Text(valor, size=28, weight=ft.FontWeight.BOLD, color=TEXT_MAIN)

    txt_total, txt_media, txt_pico, txt_pct = _texto_kpi(), _texto_kpi("0,0"), _texto_kpi(), _texto_kpi("0%")
    det_total, det_media = ft.Text("", size=12, color=TEXT_MUTED), ft.Text("Reports tratados em cada barra", size=12, color=TEXT_MUTED)
    det_pico, det_aprov = ft.Text("", size=12, color=TEXT_MUTED), ft.Text("0 reports válidos", size=12, color=TEXT_MUTED)

    def _kpi(titulo, valor_ctl, detalhe_ctl, cor):
        # compacto: ponto de cor + título; embaixo o número e, ao lado dele, o detalhe (antes eram 4 linhas empilhadas)
        return ft.Container(
            content=ft.Column([
                ft.Row([ft.Container(width=8, height=8, border_radius=4, bgcolor=cor),
                        ft.Text(titulo, size=12, color=TEXT_MUTED)], spacing=8),
                ft.Row([valor_ctl, ft.Container(detalhe_ctl, expand=True, padding=ft.padding.only(bottom=4))], spacing=10,
                       vertical_alignment=ft.CrossAxisAlignment.END),
            ], spacing=6),
            bgcolor=BG_SURFACE, padding=ft.padding.symmetric(horizontal=18, vertical=14), border_radius=14, shadow=SOMBRA, expand=True,
        )

    kpis_hist = ft.Row([
        _kpi("Total no período", txt_total, det_total, COLOR_BRAND),
        _kpi("Média por barra", txt_media, det_media, "#a3a3a3"),
        _kpi("Pico", txt_pico, det_pico, "#d9b08c"),
        _kpi("Aprovados", txt_pct, det_aprov, COLOR_SUCCESS),
    ], spacing=14, opacity=0, offset=ft.Offset(0, 0.04), animate_opacity=ft.Animation(DURACAO_MS, CURVA),
        animate_offset=ft.Animation(DURACAO_MS, CURVA))

    # ---------------- gráfico: pool fixo de barras ----------------
    barras: List[dict] = []
    for _ in range(MAX_BARRAS):
        segs = {c: ft.Container(height=0, width=0, bgcolor=CORES[c], animate=ANIM) for c in estatisticas.CHAVES}
        vazio = ft.Container(height=0, width=0, bgcolor=BORDER_COLOR, border_radius=2, animate=ANIM)
        coluna = ft.Column([segs[c] for c in reversed(estatisticas.CHAVES)] + [vazio], spacing=0, height=CH_GRAFICO,
                           alignment=ft.MainAxisAlignment.END)
        slot = ft.Container(content=coluna, width=0, padding=ft.padding.only(right=GAP), animate=ANIM)
        barras.append({"slot": slot, "segs": segs, "vazio": vazio})
    grafico_hist = ft.Row([b["slot"] for b in barras], spacing=0, vertical_alignment=ft.CrossAxisAlignment.END)
    eixo_hist = ft.AnimatedSwitcher(content=ft.Row([], spacing=0), duration=550, reverse_duration=300,
                                    transition=ft.AnimatedSwitcherTransition.FADE,
                                    switch_in_curve=CURVA, switch_out_curve=ft.AnimationCurve.EASE_IN)
    legenda_hist = ft.Row(spacing=18, wrap=True)
    lbl_pico_hist = ft.Text("Máximo por barra: 1", size=12, color=TEXT_MUTED)
    nota_hist = ft.Text("", size=11, color=TEXT_MUTED)
    # a nota de rodapé virou dica de um "i" ao lado do título do gráfico; a legenda sai (os chips de cima já são a legenda)
    icone_nota_hist = ft.Icon(ft.Icons.INFO_OUTLINE_ROUNDED, size=16, color=TEXT_MUTED, tooltip="")

    def _largura_disponivel() -> float:
        try:
            return max(300.0, float(page.width) - 330 - 44)
        except (TypeError, ValueError):
            return 700.0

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
        ponto = ft.Container(width=8, height=8, border_radius=4, bgcolor=CORES[chave], animate=ANIM)
        texto = ft.Text(rotulo, size=13, color=TEXT_MAIN)
        cont = ft.Container(
            content=ft.Row([ponto, texto], spacing=8, tight=True),
            padding=ft.padding.symmetric(horizontal=14, vertical=8), border_radius=20,
            on_click=lambda e, k=chave: _alternar_grupo(k), ink=True, animate=ft.Animation(250, CURVA),
        )
        chips_grupo[chave] = (cont, ponto, texto)
        return cont

    def _chip_periodo(chave, rotulo):
        texto = ft.Text(rotulo, size=13, color=TEXT_MUTED)
        cont = ft.Container(
            content=texto, padding=ft.padding.symmetric(horizontal=16, vertical=8), border_radius=20,
            on_click=lambda e, k=chave: _definir_periodo(k), ink=True, animate=ft.Animation(250, CURVA),
        )
        chips_periodo[chave] = (cont, texto)
        return cont

    def _aplicar_barras(r: Dict[str, Any], zerado: bool) -> None:
        """Escreve larguras/alturas-alvo no pool. Com `zerado` tudo fica em zero (ponto de partida da entrada)."""
        n = len(r["barras"])
        bw = largura_barra(n, _largura_disponivel())
        maximo = r["maximo"]
        for i, b in enumerate(barras):
            ativa = i < n and not zerado
            b["slot"].width = (bw + GAP) if ativa else 0
            soma = 0
            detalhes = []
            if i < n:
                rotulo, valores, soma = r["barras"][i]
                detalhes = [f"{rotulo}: {soma} reports"] + [
                    f"{dict((c, rr) for c, rr, _ in estatisticas.GRUPOS)[c]}: {valores[c]}"
                    for c in estatisticas.CHAVES if valores[c]]
            b["slot"].tooltip = "\n".join(detalhes) if detalhes else None
            for c in estatisticas.CHAVES:
                v = r["barras"][i][1][c] if i < n else 0
                b["segs"][c].height = altura_segmento(v, maximo) if ativa else 0
                b["segs"][c].width = bw if ativa else 0
            b["vazio"].height = 3 if (ativa and soma == 0) else 0
            b["vazio"].width = bw if (ativa and soma == 0) else 0

    def atualizar(*args):
        periodo = periodo_hist["atual"]
        try:
            base = estatisticas.carregar(config_data)
            serie = estatisticas.serie_periodo(base.unicos, periodo)
        except Exception:      # CSV ausente/ilegível: painel vazio em vez de quebrar a tela
            base, serie = estatisticas.Base(unicos=[]), estatisticas.serie_periodo([], periodo)
        r = estatisticas.resumo_serie(serie, grupos_visiveis)
        n = len(r["barras"])
        entrada = estado["primeira"]
        estado["primeira"] = False

        # cartões: números contam do valor atual até o novo; textos de apoio trocam na hora
        animador.numero(txt_total, r["total"], lambda v: str(int(round(v))))
        animador.numero(txt_media, r["media"], lambda v: f"{v:.1f}".replace(".", ","))
        animador.numero(txt_pico, r["pico_valor"], lambda v: str(int(round(v))))
        animador.numero(txt_pct, r["pct_aprovados"], lambda v: f"{int(round(v))}%")
        em_rev = r["em_revisao"]
        animador.numero(det_aprov, r["passaram"], lambda v: f"{int(round(v))} reports válidos"
                        + (f" (inclui {em_rev} em revisão manual)" if em_rev else ""))
        animador.numero(lbl_pico_hist, r["maximo"], lambda v: f"Máximo por barra: {int(round(v))}")
        det_total.value = nome_periodo = nomes_periodo[periodo]
        det_pico.value = f"Em {r['pico_rotulo']}"

        # eixo: rótulos novos entram com fade (AnimatedSwitcher troca o conteúdo)
        passo = max(1, -(-n // 8))
        bw = largura_barra(n, _largura_disponivel())
        eixo_hist.content = ft.Row([
            ft.Container(width=(bw + GAP) * passo, content=ft.Text(rotulo, size=11, color=TEXT_MUTED, no_wrap=True))
            for i, (rotulo, _v, _s) in enumerate(r["barras"]) if i % passo == 0], spacing=0)

        extras = base.linhas - base.linhas_invalidas - base.linhas_de_teste - len(base.unicos)
        nota_hist.value = (f"Cada report conta uma vez (status mais recente, no dia em que o reporte foi feito). "
                           f"{len(base.unicos)} reports únicos em {base.linhas} linhas do histórico"
                           + (f"; {extras} repetições ignoradas" if extras > 0 else "")
                           + (f"; {base.sem_data_report} sem a data do reporte (contados no dia do tratamento)"
                              if base.sem_data_report else "") + ".")
        icone_nota_hist.tooltip = nota_hist.value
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

        try:
            reports_ui.atualizar(sem_update=True)    # a lista de reports salvos acompanha o gráfico
            _montar_menu_ver()                        # e o menu "Ver reports" mostra as contagens novas
            dias_ui.renderizar()                      # por último: se falhar, não leva o menu junto
        except Exception:
            pass

        if entrada:
            # 1º quadro: tudo zerado e transparente; logo depois, alvos reais: o cliente anima a subida/crescimento
            _aplicar_barras(r, zerado=True)
            kpis_hist.opacity, kpis_hist.offset = 0, ft.Offset(0, 0.04)
            page.update()

            def _revelar():
                _aplicar_barras(r, zerado=False)
                kpis_hist.opacity, kpis_hist.offset = 1, ft.Offset(0, 0)
                page.update()
            agendar(0.12, _revelar)
        else:
            _aplicar_barras(r, zerado=False)
            kpis_hist.opacity, kpis_hist.offset = 1, ft.Offset(0, 0)
            page.update()

    periodos_controles = ft.Row([_chip_periodo(c, r) for c, r in estatisticas.PERIODOS], spacing=8, wrap=True)

    # ---- seletor "Ver reports" (canto superior direito): escolhe o tipo e mostra a lista de reports dele ----
    def _ver_reports(chave):
        reports_ui.definir_grupo(chave)
        try:
            pagina.scroll_to(key="reports-salvos", duration=350, curve=ft.AnimationCurve.EASE_OUT)
        except Exception:
            pass
        _montar_menu_ver()
        try:
            page.update()
        except Exception:
            pass

    menu_ver = ft.PopupMenuButton(
        tooltip="Escolha o tipo de report para ver (hack, smurf, aprovados…) e clique no report para abrir na GC",
        content=ft.Container(
            content=ft.Row([ft.Icon(ft.Icons.HISTORY_ROUNDED, size=18, color=BG_BASE),
                            ft.Text("Ver reports", size=13, weight=ft.FontWeight.BOLD, color=BG_BASE),
                            ft.Icon(ft.Icons.ARROW_DROP_DOWN_ROUNDED, size=20, color=BG_BASE)], spacing=6, tight=True),
            bgcolor=COLOR_BRAND, border_radius=999, padding=ft.padding.symmetric(horizontal=14, vertical=8)),
        items=[])

    def _montar_menu_ver():
        """Itens do menu com a contagem de cada tipo (o marcado é o que está sendo visto na lista)."""
        cont = reports_ui.contagem()
        total = sum(cont.values())
        atual = reports_ui.estado["grupo"]
        itens = [("todos", f"Todos ({total})")] + [(c, f"{r} ({cont.get(c, 0)})") for c, r, _d in estatisticas.GRUPOS]
        menu_ver.items = [
            ft.PopupMenuItem(text=("✓  " if chave == atual else "     ") + texto, on_click=lambda e, k=chave: _ver_reports(k))
            for chave, texto in itens]
    grupos_controles = ft.Row([_chip_grupo(c, r) for c, r, _d in estatisticas.GRUPOS], spacing=8, wrap=True)

    # lista de todos os reports limpos (clicar no card abre o report na GC); cresce conforme o robô limpa
    reports_ui = reports_salvos.construir(page, config_data, CORES, abrir_report=abrir_report, copiar_url=copiar_url)
    dias_ui = limpezas_por_dia.construir(page, lambda: reports_equipe.juntar(reports_ui.estado["itens"], reports_equipe.itens_da_nuvem()),
                                         abrir_report=abrir_report,
                                         abrir_detalhe=reports_ui.abrir_detalhe)

    pagina = ft.Column([
        ft.Row([
            ft.Column([
                ft.Text("HISTÓRICO GC", size=11, weight=ft.FontWeight.BOLD, color=COLOR_BRAND),
                ft.Text("Reports tratados", size=26, weight=ft.FontWeight.BOLD, color=TEXT_MAIN),
            ], spacing=4),
            ft.Row([periodos_controles, menu_ver], spacing=14, wrap=True, vertical_alignment=ft.CrossAxisAlignment.CENTER),
        ], alignment=ft.MainAxisAlignment.SPACE_BETWEEN, vertical_alignment=ft.CrossAxisAlignment.END, wrap=True),
        grupos_controles,
        kpis_hist,
        ft.Container(
            content=ft.Column([
                ft.Row([
                    ft.Row([ft.Text("Reports por período", size=15, weight=ft.FontWeight.BOLD, color=TEXT_MAIN),
                            icone_nota_hist], spacing=8),
                    lbl_pico_hist,
                ], alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
                ft.Container(content=grafico_hist, height=CH_GRAFICO + 4),
                eixo_hist,
            ], spacing=14),
            bgcolor=BG_SURFACE, padding=22, border_radius=14, shadow=SOMBRA,
        ),
        reports_ui.controle,
    ], spacing=18, scroll=ft.ScrollMode.AUTO, expand=True)

    return SimpleNamespace(pagina=pagina, atualizar=atualizar, reports=reports_ui, dias=dias_ui, grupos_visiveis=grupos_visiveis, periodo=periodo_hist,
                           barras=barras, kpis=kpis_hist, animador=animador, eixo=eixo_hist,
                           textos=SimpleNamespace(total=txt_total, media=txt_media, pico=txt_pico, pct=txt_pct,
                                                  aprovados=det_aprov, maximo=lbl_pico_hist, nota=nota_hist))
