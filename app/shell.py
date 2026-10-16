"""Janela única do app: tema, título, tamanho, menu lateral agrupado e fechamento seguro.

Os módulos (modulos/<m>/visoes.py) só devolvem `Visao`s (ver app/contexto.py). O shell é o único
dono de page.title/window/theme/bgcolor e do page.add. As telas ficam MONTADAS e só alternam a
visibilidade, então um robô em segundo plano continua rodando e o estado da tela não se perde.
"""
from __future__ import annotations

import importlib
import logging
import traceback
from typing import Callable, Dict, List, Optional

import flet as ft

from app import tema as T
from app.contexto import Contexto, Visao

log = logging.getLogger("toxigarga.shell")

# Menu lateral, nesta ordem. Visões com o mesmo id vindas dos módulos substituem o placeholder.
GRUPO_TOXI = "TOXICLEANER"
GRUPO_GARGA = "GARGA"
PLACEHOLDERS_GARGA = [
    ("garga.scanner", "Scanner", ft.Icons.RADAR_ROUNDED, "Varredura de jogadores"),
    ("garga.enforcement", "Enforcement", ft.Icons.GAVEL_ROUNDED, "Aplicação de punições e bans"),
    ("garga.registros", "Registros", ft.Icons.RECEIPT_LONG_ROUNDED, "Registros de punição"),
    ("garga.toxicidade", "Toxicidade", ft.Icons.REPORT_ROUNDED, "Punição por toxicidade (cartões 1 a 5)"),
    ("garga.alerta", "Alerta", ft.Icons.NOTIFICATION_IMPORTANT_ROUNDED, "Alertas a jogadores"),
]
MODULOS = [
    # (chave, módulo Python, título do grupo)
    ("toxi", "modulos.toxi.visoes", GRUPO_TOXI),
    ("garga", "modulos.garga.visoes", GRUPO_GARGA),
]


def _g(obj, nome, padrao=None):
    return getattr(obj, nome, padrao)


def carregar_visoes(page: ft.Page, ctx: Contexto) -> Dict[str, dict]:
    """Importa cada módulo de forma tolerante. Devolve {chave: {titulo, visoes, erro}}."""
    resultado: Dict[str, dict] = {}
    for chave, caminho, titulo in MODULOS:
        info = {"titulo": titulo, "visoes": [], "erro": None}
        try:
            mod = importlib.import_module(caminho)
            info["visoes"] = list(mod.criar_visoes(page, ctx))
        except ModuleNotFoundError as e:
            # Módulo ainda não entregue (esperado para o Garga) ou dependência ausente.
            info["erro"] = "módulo ainda não disponível" if e.name == caminho else f"dependência ausente: {e.name}"
            log.warning("Módulo %s indisponível: %s", chave, e)
        except Exception as e:  # um módulo com defeito não derruba a janela
            info["erro"] = f"falha ao carregar: {e}"
            log.error("Falha ao carregar %s:\n%s", chave, traceback.format_exc())
        resultado[chave] = info
    return resultado


def _placeholder(icone, titulo: str, descricao: str, motivo: Optional[str] = None) -> ft.Control:
    return ft.Column([
        ft.Column([
            ft.Text(titulo, size=22, weight=ft.FontWeight.BOLD, color=T.TEXT_MAIN),
            ft.Text(descricao, size=13, color=T.TEXT_MUTED),
        ], spacing=2),
        ft.Container(
            content=ft.Column([
                ft.Icon(icone, size=48, color=T.TEXT_MUTED),
                ft.Text("Em desenvolvimento", size=16, weight=ft.FontWeight.BOLD, color=T.TEXT_MAIN),
                ft.Text(motivo or "Esta seção ainda não está disponível nesta versão.", size=13, color=T.TEXT_MUTED),
            ], horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=10),
            alignment=ft.alignment.center, expand=True,
        ),
    ], spacing=16, expand=True)


def montar(page: ft.Page, carregador: Callable = carregar_visoes) -> dict:
    """Configura a janela e monta toda a interface. Devolve handles (úteis em testes)."""
    # ---------------- janela, tema, título ----------------
    page.title = f"{T.NOME_APP} v{T.VERSAO_APP}"
    page.bgcolor = T.BG_BASE
    page.padding = 0
    page.theme_mode = ft.ThemeMode.DARK
    page.theme = ft.Theme(font_family="Inter", color_scheme_seed=T.COLOR_BRAND)
    try:
        page.window.width = 1280
        page.window.height = 860
        page.window.min_width = 1040
        page.window.min_height = 680
        page.window.prevent_close = True
    except AttributeError:
        page.window_width = 1280
        page.window_height = 860
        page.window_prevent_close = True

    ctx = Contexto()
    modulos = carregador(page, ctx)

    # ---------------- reúne as visões ----------------
    visoes_toxi: List[Visao] = []
    visoes_garga: List[Visao] = []
    secoes_config: List[Visao] = []
    por_id: Dict[str, Visao] = {}

    def _classificar(chave: str, lista_destino: List[Visao]):
        for v in modulos.get(chave, {}).get("visoes", []):
            if _g(v, "secao_config", False):
                secoes_config.append(v)
            else:
                lista_destino.append(v)
            por_id[v.id] = v

    _classificar("toxi", visoes_toxi)
    _classificar("garga", visoes_garga)

    erro_toxi = modulos.get("toxi", {}).get("erro")
    erro_garga = modulos.get("garga", {}).get("erro")
    # Placeholders do Garga que o módulo ainda não entregou (mantém a ordem do menu).
    entregues = {v.id for v in visoes_garga}
    faltantes = []
    for vid, rotulo, icone, desc in PLACEHOLDERS_GARGA:
        if vid not in entregues:
            ph = Visao(id=vid, rotulo=rotulo, icone=icone, dica=desc,
                       controle=_placeholder(icone, rotulo, desc, erro_garga and f"Módulo Garga: {erro_garga}."))
            faltantes.append(ph)
            por_id[vid] = ph
    ordem_garga = {vid: i for i, (vid, *_r) in enumerate(PLACEHOLDERS_GARGA)}
    visoes_garga = sorted(visoes_garga + faltantes, key=lambda v: ordem_garga.get(v.id, 99))

    # ---------------- páginas próprias do shell ----------------
    fixas: Dict[str, Visao] = {}

    def _cabecalho(titulo, subtitulo):
        return ft.Column([
            ft.Text(titulo, size=22, weight=ft.FontWeight.BOLD, color=T.TEXT_MAIN),
            ft.Text(subtitulo, size=13, color=T.TEXT_MUTED),
        ], spacing=2)

    def _cartao_modulo(titulo, descricao, lista, erro):
        botoes = [
            ft.OutlinedButton(
                v.rotulo, icon=v.icone, tooltip=_g(v, "dica") or v.rotulo,
                on_click=lambda e, vid=v.id: mostrar(vid),
                style=ft.ButtonStyle(color=T.COLOR_BRAND, shape=ft.RoundedRectangleBorder(radius=10),
                                     side=ft.BorderSide(1, T.BORDER_HOVER),
                                     padding=ft.padding.symmetric(horizontal=14, vertical=10)))
            for v in lista if not _g(v, "acao")
        ]
        ocupados = [v for v in lista if callable(_g(v, "ocupado")) and v.ocupado()]
        estado = ("Robô em execução" if ocupados else ("Indisponível: " + erro if erro else "Pronto"))
        cor = T.COLOR_WARN if ocupados else (T.COLOR_DANGER if erro else T.COLOR_SUCCESS)
        return ft.Container(
            content=ft.Column([
                ft.Row([
                    ft.Text(titulo, size=11, weight=ft.FontWeight.BOLD, color=T.TEXT_MUTED,
                            style=ft.TextStyle(letter_spacing=1.4)),
                    ft.Row([ft.Container(width=8, height=8, border_radius=4, bgcolor=cor),
                            ft.Text(estado, size=12, color=T.TEXT_MUTED)], spacing=6),
                ], alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
                ft.Text(descricao, size=13, color=T.TEXT_MUTED),
                ft.Row(botoes, spacing=8, wrap=True),
            ], spacing=14),
            bgcolor=T.BG_SURFACE, padding=22, border_radius=14, border=ft.border.all(1, T.BORDER_COLOR),
            expand=True,
        )

    cartoes_inicio = ft.Row(spacing=16, vertical_alignment=ft.CrossAxisAlignment.START)

    def _atualizar_inicio():
        cartoes_inicio.controls = [
            _cartao_modulo("TOXICLEANER", "Triagem automática dos reports de toxicidade da Gamers Club.",
                           visoes_toxi, erro_toxi),
            _cartao_modulo("GARGA INTEL", "Scanner, punições, registros e alertas de jogadores.",
                           visoes_garga, erro_garga),
        ]

    _atualizar_inicio()
    pagina_inicio = ft.Column([
        _cabecalho("Início", "Resumo dos módulos e atalhos"),
        cartoes_inicio,
    ], spacing=18, expand=True)
    fixas["inicio"] = Visao(id="inicio", rotulo="Início", icone=ft.Icons.HOME_ROUNDED, controle=pagina_inicio,
                            ao_mostrar=lambda: (_atualizar_inicio(), page.update()),
                            dica="Resumo dos módulos")
    fixas["historico"] = Visao(
        id="historico", rotulo="Histórico", icone=ft.Icons.HISTORY_ROUNDED,
        controle=_placeholder(ft.Icons.INSIGHTS_ROUNDED, "Histórico", "Dashboard do setor inteiro (ToxiCleaner + Garga)"),
        dica="Dashboard unificado do setor (em desenvolvimento)")

    def _secao_cfg(titulo, filhos):
        return ft.Container(
            content=ft.Column([ft.Text(titulo.upper(), size=11, weight=ft.FontWeight.BOLD, color=T.TEXT_MUTED,
                                       style=ft.TextStyle(letter_spacing=1.4))] + filhos, spacing=16),
            bgcolor=T.BG_SURFACE, padding=22, border_radius=14, border=ft.border.all(1, T.BORDER_COLOR))

    corpo_cfg: List[ft.Control] = [_cabecalho("Configurações", "Execução dos robôs e interface")]
    for v in secoes_config:
        corpo_cfg.append(v.controle)
    corpo_cfg.append(_secao_cfg("Aplicativo", [
        ft.Text(f"{T.NOME_APP} v{T.VERSAO_APP}", size=14, color=T.TEXT_MAIN),
        ft.Text(f"Pasta de dados: {ctx.raiz}", size=12, color=T.TEXT_MUTED, selectable=True),
    ]))
    pagina_cfg = ft.Column(corpo_cfg, spacing=16, expand=True, scroll=ft.ScrollMode.AUTO)
    fixas["config"] = Visao(id="config", rotulo="Configurações", icone=ft.Icons.SETTINGS_ROUNDED,
                            controle=pagina_cfg, dica="Modo fantasma, navegador, quantidade e interface")
    por_id.update(fixas)

    # ---------------- menu lateral ----------------
    itens: Dict[str, tuple] = {}   # id -> (container, icone, texto)
    ativo = {"id": None}

    def _item(v: Visao) -> ft.Control:
        ic = ft.Icon(v.icone, size=20, color=T.TEXT_MUTED)
        tx = ft.Text(v.rotulo, size=13, color=T.TEXT_MUTED)
        acao = _g(v, "acao")
        cont = ft.Container(
            content=ft.Row([ic, tx], spacing=12),
            padding=ft.padding.symmetric(horizontal=14, vertical=10), border_radius=10, ink=True,
            tooltip=_g(v, "dica") or v.rotulo,
            on_click=(lambda e, a=acao: a()) if acao else (lambda e, vid=v.id: mostrar(vid)),
        )
        if not acao:
            itens[v.id] = (cont, ic, tx)
        return cont

    def _grupo(titulo):
        return ft.Container(
            content=ft.Text(titulo, size=10, weight=ft.FontWeight.BOLD, color=T.TEXT_FAINT,
                            style=ft.TextStyle(letter_spacing=1.6)),
            padding=ft.padding.only(left=14, top=14, bottom=4))

    itens_menu: List[ft.Control] = [_item(fixas["inicio"]), _grupo(GRUPO_TOXI)]
    itens_menu += [_item(v) for v in visoes_toxi]
    itens_menu += [_grupo(GRUPO_GARGA)]
    itens_menu += [_item(v) for v in visoes_garga]
    itens_menu += [ft.Container(height=8), _item(fixas["historico"]), ft.Container(expand=True), _item(fixas["config"])]

    menu = ft.Container(
        content=ft.Column([
            ft.Container(
                content=ft.Row([ft.Icon(ft.Icons.SHIELD_ROUNDED, color=T.COLOR_BRAND, size=26),
                                ft.Column([ft.Text("ToxiCleaner", size=14, weight=ft.FontWeight.BOLD, color=T.TEXT_MAIN),
                                           ft.Text(f"+ Garga Intel · v{T.VERSAO_APP}", size=11, color=T.TEXT_MUTED)],
                                          spacing=0)], spacing=10),
                padding=ft.padding.symmetric(horizontal=14, vertical=8), tooltip=f"{T.NOME_APP} v{T.VERSAO_APP}"),
        ] + itens_menu, spacing=2),
        width=T.LARGURA_MENU, bgcolor=T.BG_SURFACE, padding=ft.padding.symmetric(vertical=12, horizontal=10),
        border=ft.border.only(right=ft.border.BorderSide(1, T.BORDER_COLOR)),
    )

    # ---------------- área de conteúdo: tudo montado, só alterna 'visible' ----------------
    envoltorios: Dict[str, ft.Container] = {}
    for vid, v in por_id.items():
        if _g(v, "acao"):
            continue
        envoltorios[vid] = ft.Container(content=v.controle, expand=True, visible=False,
                                        padding=ft.padding.only(left=24, right=24, top=20, bottom=16))
    area = ft.Column(list(envoltorios.values()), expand=True, spacing=0)

    def mostrar(vid: str):
        if vid not in envoltorios:
            return
        for k, w in envoltorios.items():
            w.visible = k == vid
        for k, (cont, ic, tx) in itens.items():
            sel = k == vid
            cont.bgcolor = T.BG_INPUT if sel else None
            ic.color = T.COLOR_BRAND if sel else T.TEXT_MUTED
            tx.color = T.TEXT_MAIN if sel else T.TEXT_MUTED
        ativo["id"] = vid
        cb = _g(por_id[vid], "ao_mostrar")
        if cb:
            try:
                cb()
            except Exception:
                log.error("ao_mostrar(%s) falhou:\n%s", vid, traceback.format_exc())
        page.update()

    # ---------------- fechamento seguro ----------------
    def _todas_visoes():
        return list(por_id.values())

    def _robo_rodando() -> List[str]:
        nomes = []
        for v in _todas_visoes():
            f = _g(v, "ocupado")
            try:
                if callable(f) and f():
                    nomes.append(v.rotulo)
            except Exception:
                pass
        return nomes

    def encerrar(*_):
        for v in _todas_visoes():
            f = _g(v, "ao_fechar")
            if callable(f):
                try:
                    f()
                except Exception:
                    log.error("ao_fechar(%s) falhou:\n%s", v.id, traceback.format_exc())
        try:
            page.window.destroy()
        except AttributeError:
            page.window_destroy()

    def ao_evento_janela(e):
        if getattr(e, "data", None) != "close":
            return
        rodando = _robo_rodando()
        if not rodando:
            encerrar()
            return

        def _cancelar(_):
            dlg.open = False
            page.update()

        def _fechar(_):
            dlg.open = False
            page.update()
            encerrar()

        dlg = ft.AlertDialog(
            modal=True,
            title=ft.Text("Robô em execução", color=T.COLOR_WARN, weight=ft.FontWeight.BOLD),
            content=ft.Text("Há um robô rodando (" + ", ".join(rodando) + "). Fechar agora interrompe a "
                            "triagem em andamento. Deseja fechar mesmo assim?", size=14),
            actions=[
                ft.TextButton("Continuar rodando", on_click=_cancelar),
                ft.FilledButton("Fechar mesmo assim", bgcolor=T.COLOR_DANGER, color="white", on_click=_fechar),
            ],
            bgcolor=T.BG_SURFACE, shape=ft.RoundedRectangleBorder(radius=12),
        )
        page.open(dlg)

    try:
        page.window.on_event = ao_evento_janela
    except AttributeError:
        page.on_window_event = ao_evento_janela

    # Fundo com grade sutil atrás do conteúdo; cards e campos têm superfícies sólidas por cima.
    fundo = ft.Container(content=area, expand=True, bgcolor=T.BG_BASE, image=T.fundo_grade())
    page.add(ft.Row([menu, fundo], expand=True, spacing=0))
    mostrar("inicio")
    return {"ctx": ctx, "modulos": modulos, "por_id": por_id, "mostrar": mostrar, "menu": menu, "area": area,
            "envoltorios": envoltorios, "itens": itens, "encerrar": encerrar,
            "ao_evento_janela": ao_evento_janela, "robo_rodando": _robo_rodando}


def main(page: ft.Page):
    montar(page)
