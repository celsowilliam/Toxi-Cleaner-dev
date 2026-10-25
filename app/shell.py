"""Janela única do app: tema, título, tamanho, menu lateral agrupado e fechamento seguro.

Os módulos (modulos/<m>/visoes.py) só devolvem `Visao`s (ver app/contexto.py). O shell é o único
dono de page.title/window/theme/bgcolor e do page.add. As telas ficam MONTADAS e só alternam a
visibilidade, então um robô em segundo plano continua rodando e o estado da tela não se perde.
"""
from __future__ import annotations

import base64
import importlib
import os
import subprocess
import logging
import threading
import time
import traceback
from typing import Callable, Dict, List, Optional

import flet as ft

from app import equipe_ui
from app import menu_arrasto as MA
from app import tema as T
from app.contexto import Contexto, Visao

log = logging.getLogger("toxigarga.shell")

# Menu lateral, nesta ordem. Visões com o mesmo id vindas dos módulos substituem o placeholder.
GRUPO_TOXI = "TOXICLEANER"
GRUPO_GARGA = "GARGA"
PLACEHOLDERS_GARGA = [
    ("garga.scanner", "Scanner", ft.Icons.RADAR_ROUNDED, "Varredura de jogadores"),
    ("garga.enforcement", "Punição", ft.Icons.GAVEL_ROUNDED, "Aplicação de punições e bans"),
    ("garga.registros", "Registros", ft.Icons.RECEIPT_LONG_ROUNDED, "Registros de punição"),
]
PAGINA_HISTORICO = "historico"     # `Visao.aba_de` que leva a tela para as abas da página Histórico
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


TEMPO_LIMITE_FECHAR = 3.0         # prazo da limpeza em segundo plano ao fechar a janela


def finalizar_processo():
    """Garante o fim do processo: encerra esta árvore (inclui driver/navegador do robô e o cliente do Flet) sem esperar.
    Fora do Windows ou sob o pytest só encerra o interpretador / não faz nada."""
    if os.environ.get("PYTEST_CURRENT_TEST"):
        return
    try:
        subprocess.Popen(["taskkill", "/F", "/T", "/PID", str(os.getpid())], creationflags=0x08000000,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL)
    except Exception:
        pass
    time.sleep(1.0)
    os._exit(0)


def _logo_menu(tamanho: int = 32):
    """Emblema da GC para o topo do menu; sem o arquivo, cai no escudo antigo (nunca derruba a interface)."""
    try:
        from modulos.toxi.caminhos import recurso
        with open(recurso(T.LOGO_MENU), "rb") as f:
            b64 = base64.b64encode(f.read()).decode("ascii")
        return ft.Image(src_base64=b64, width=tamanho, height=tamanho, fit=ft.ImageFit.CONTAIN)
    except Exception:
        return ft.Icon(ft.Icons.SHIELD_ROUNDED, color=T.COLOR_BRAND, size=tamanho - 6)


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
        page.window.icon = T.ICONE_JANELA   # janela e barra de tarefas (o Flet resolve dentro de app/assets)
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

    def _bloco_acao(v):
        """Bloco grande e clicável de uma tela: ícone em quadrado tingido, nome e para que serve."""
        fundo_ic = ft.Container(content=ft.Icon(v.icone, size=22, color=T.COLOR_BRAND), width=44, height=44,
                                border_radius=12, bgcolor=T.ACCENT_BG, alignment=ft.alignment.center)
        seta = ft.Icon(ft.Icons.ARROW_FORWARD_ROUNDED, size=18, color=T.TEXT_FAINT)
        bloco = ft.Container(
            content=ft.Column([
                ft.Row([fundo_ic, seta], alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
                ft.Container(height=6),
                ft.Text(v.rotulo, size=15, weight=ft.FontWeight.W_600, color=T.TEXT_MAIN),
                ft.Text(_g(v, "dica") or "", size=12, color=T.TEXT_MUTED, max_lines=2, overflow=ft.TextOverflow.ELLIPSIS),
            ], spacing=2),
            width=252, height=138, padding=18, border_radius=16, bgcolor=T.BG_SURFACE, ink=True,
            border=ft.border.all(1, T.BORDER_COLOR), animate=ft.Animation(140, ft.AnimationCurve.EASE_OUT),
            on_click=lambda e, vid=v.id: mostrar(vid))

        def _hover(e):
            sobre = str(e.data).lower() == "true"
            bloco.border = ft.border.all(1, T.COLOR_BRAND if sobre else T.BORDER_COLOR)
            bloco.bgcolor = T.BG_CARD if sobre else T.BG_SURFACE
            seta.color = T.COLOR_BRAND if sobre else T.TEXT_FAINT
            try:
                bloco.update()
            except Exception:
                pass
        bloco.on_hover = _hover
        return bloco

    def _cartao_modulo(titulo, descricao, lista, erro):
        ocupados = [v for v in lista if callable(_g(v, "ocupado")) and v.ocupado()]
        estado = ("Robô em execução" if ocupados else ("Indisponível: " + erro if erro else "Pronto"))
        cor = T.COLOR_WARN if ocupados else (T.COLOR_DANGER if erro else T.COLOR_SUCCESS)
        selo = ft.Container(
            content=ft.Row([ft.Container(width=7, height=7, border_radius=4, bgcolor=cor),
                            ft.Text(estado, size=12, color=T.TEXT_MUTED)], spacing=7, tight=True),
            padding=ft.padding.symmetric(horizontal=12, vertical=6), border_radius=999, bgcolor=T.BG_SURFACE,
            border=ft.border.all(1, T.BORDER_COLOR))
        return ft.Column([
            ft.Row([
                ft.Column([
                    ft.Text(titulo, size=11, weight=ft.FontWeight.BOLD, color=T.COLOR_BRAND,
                            style=ft.TextStyle(letter_spacing=1.6)),
                    ft.Text(descricao, size=13, color=T.TEXT_MUTED),
                ], spacing=3, expand=True),
                selo,
            ], vertical_alignment=ft.CrossAxisAlignment.START),
            ft.Row([_bloco_acao(v) for v in lista if not _g(v, "acao")], spacing=14, run_spacing=14, wrap=True),
        ], spacing=14)

    cartoes_inicio = ft.Column(spacing=30)
    aba_ids: set = set()     # ids das visões que viram aba da página Histórico (preenchido mais abaixo)

    def _atualizar_inicio():
        cartoes_inicio.controls = [
            _cartao_modulo("TOXICLEANER", "Triagem automática dos reports de toxicidade da Gamers Club.",
                           [v for v in visoes_toxi if v.id not in aba_ids] + ([fixas["historico"]] if "historico" in fixas and aba_ids else []),
                           erro_toxi),
            _cartao_modulo("GARGA INTEL", "Scanner, punições e registros de jogadores.",
                           [v for v in visoes_garga if v.id not in aba_ids], erro_garga),
        ]

    _atualizar_inicio()
    pagina_inicio = ft.Column([
        _cabecalho("Início", "Escolha por onde começar."),
        ft.Container(height=4),
        cartoes_inicio,
    ], spacing=18, expand=True, scroll=ft.ScrollMode.AUTO)
    fixas["inicio"] = Visao(id="inicio", rotulo="Início", icone=ft.Icons.HOME_ROUNDED, controle=pagina_inicio,
                            ao_mostrar=lambda: (_atualizar_inicio(), page.update()),
                            dica="Resumo dos módulos")

    # ---- página "Histórico": UMA entrada no menu, com abas (pílulas) no topo; cada aba é a tela de uma visão ----
    abas: List[Visao] = sorted(
        [v for v in por_id.values() if _g(v, "aba_de", "") == PAGINA_HISTORICO and not _g(v, "acao")],
        key=lambda v: _g(v, "ordem_aba", 0))
    aba_ids.update(v.id for v in abas)
    aba_ativa = {"id": None}
    pilulas: Dict[str, dict] = {}
    pilha_abas = ft.Column(expand=True, spacing=0)
    barra_abas = ft.Row(spacing=8, wrap=True)
    _anim_pilula = ft.Animation(180, ft.AnimationCurve.EASE_OUT)

    def _texto_badge(v: Visao):
        f = _g(v, "badge")
        try:
            n = f() if callable(f) else None
        except Exception:
            n = None
        return ("99+" if n and n > 99 else (str(n) if n else "")), bool(n)

    def _pintar_abas():
        for vid, p in pilulas.items():
            sel = vid == aba_ativa["id"]
            p["cont"].bgcolor = T.COLOR_BRAND if sel else T.BG_INPUT
            p["ic"].color = T.BG_BASE if sel else T.TEXT_MUTED
            p["tx"].color = T.BG_BASE if sel else T.TEXT_MAIN
            p["env"].visible = sel
            txt, tem = _texto_badge(por_id[vid])
            p["badge"].visible = tem
            p["badge_tx"].value = txt

    def _salvar_aba(vid):
        try:
            page.client_storage.set("shell.historico_aba", vid)
        except Exception:
            pass

    def _selecionar_aba(vid, ao_clicar=False):
        if vid not in aba_ids:
            return
        aba_ativa["id"] = vid
        _pintar_abas()
        _salvar_aba(vid)
        if ao_clicar:
            cb = _g(por_id[vid], "ao_mostrar")
            if cb:
                try:
                    cb()
                except Exception:
                    log.error("ao_mostrar(%s) falhou:\n%s", vid, traceback.format_exc())
            _pintar_abas()
            page.update()

    if abas:
        for v in abas:
            ic = ft.Icon(_g(v, "icone_aba") or v.icone, size=16, color=T.TEXT_MUTED)
            tx = ft.Text(_g(v, "rotulo_aba") or v.rotulo, size=13, weight=ft.FontWeight.W_600, color=T.TEXT_MAIN)
            badge_tx = ft.Text("", size=10, weight=ft.FontWeight.BOLD, color=T.BG_BASE)
            badge = ft.Container(content=badge_tx, bgcolor=T.COLOR_ACCENT, border_radius=999, visible=False,
                                 padding=ft.padding.symmetric(horizontal=6, vertical=1))
            cont = ft.Container(
                content=ft.Row([ic, tx, badge], spacing=8, tight=True, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                padding=ft.padding.symmetric(horizontal=16, vertical=8), border_radius=999, ink=True,
                bgcolor=T.BG_INPUT, animate=_anim_pilula, tooltip=_g(v, "dica") or v.rotulo,
                on_click=lambda e, vid=v.id: _selecionar_aba(vid, ao_clicar=True))
            env = ft.Container(content=v.controle, expand=True, visible=False)
            pilulas[v.id] = {"cont": cont, "ic": ic, "tx": tx, "badge": badge, "badge_tx": badge_tx, "env": env}
            barra_abas.controls.append(cont)
            pilha_abas.controls.append(env)
        try:
            salva = page.client_storage.get("shell.historico_aba")
        except Exception:
            salva = None
        aba_ativa["id"] = salva if salva in aba_ids else abas[0].id
        _pintar_abas()
        pagina_historico = ft.Column([barra_abas, pilha_abas], spacing=14, expand=True)

        def _ao_mostrar_historico():
            cb = _g(por_id[aba_ativa["id"]], "ao_mostrar")
            if cb:
                cb()
            _pintar_abas()      # contadores depois de a aba carregar os dados
    else:
        pagina_historico = _placeholder(ft.Icons.INSIGHTS_ROUNDED, "Histórico", "Nenhum histórico disponível")
        _ao_mostrar_historico = None
    fixas["historico"] = Visao(
        id="historico", rotulo="Histórico", icone=ft.Icons.HISTORY_ROUNDED, controle=pagina_historico,
        ao_mostrar=_ao_mostrar_historico,
        dica="Reports GC, punições do Garga e histórico da equipe")

    def _secao_cfg(titulo, filhos):
        return ft.Container(
            content=ft.Column([ft.Text(titulo.upper(), size=11, weight=ft.FontWeight.BOLD, color=T.TEXT_MUTED,
                                       style=ft.TextStyle(letter_spacing=1.4))] + filhos, spacing=16),
            bgcolor=T.BG_SURFACE, padding=22, border_radius=14, border=ft.border.all(1, T.BORDER_COLOR))

    corpo_cfg: List[ft.Control] = [_cabecalho("Configurações", "Execução dos robôs e interface")]
    for v in secoes_config:
        corpo_cfg.append(v.controle)
    secao_equipe, form_equipe = equipe_ui.secao(page)
    corpo_cfg.append(secao_equipe)
    corpo_cfg.append(_secao_cfg("Aplicativo", [
        ft.Text(f"{T.NOME_APP} v{T.VERSAO_APP}", size=14, color=T.TEXT_MAIN),
        ft.Text(f"Pasta de dados: {ctx.raiz}", size=12, color=T.TEXT_MUTED, selectable=True),
    ]))
    pagina_cfg = ft.Column(corpo_cfg, spacing=16, expand=True, scroll=ft.ScrollMode.AUTO)
    fixas["config"] = Visao(id="config", rotulo="Configurações", icone=ft.Icons.SETTINGS_ROUNDED,
                            controle=pagina_cfg, dica="Modo fantasma, navegador, quantidade e interface")
    por_id.update(fixas)

    # ---------------- menu lateral ----------------
    _fade_menu = ft.Animation(MA.DURACAO_FADE_MS, ft.AnimationCurve.EASE_OUT)   # rótulos aparecem/somem com fade
    itens: Dict[str, List[tuple]] = {}   # id -> [(container, icone, texto)] (um item pode aparecer no menu e no flyout)
    ativo = {"id": None}
    grupos_menu: List[dict] = []         # itens com sub-opções: {"ids", "cont", "ic", "tx"}
    # Barra lateral recolhível: expandido (textos) | icones (só ícones) | oculto (só o botão de reabrir).
    estado_menu = {"modo": "expandido"}
    rotulos_menu: List[ft.Control] = []      # textos e setas que somem no modo só ícones
    subs_menu: List[tuple] = []              # (coluna de sub-opções, estado do grupo)
    flyouts_menu: List[ft.Container] = []
    cabecalhos_grupo: List[ft.Control] = []  # títulos "TOXICLEANER" / "GARGA"

    def _item(v: Visao, recuo: int = 0, depois=None, flyout: bool = False) -> ft.Control:
        ic = ft.Icon(v.icone, size=20, color=T.TEXT_MUTED)
        tx = ft.Text(v.rotulo, size=13, color=T.TEXT_MUTED, no_wrap=True, max_lines=1, overflow=ft.TextOverflow.CLIP,
                     animate_opacity=_fade_menu)
        acao = _g(v, "acao")

        def _clique(e, vid=v.id, a=acao):
            if depois:
                depois()
            if a:
                a()
            else:
                mostrar(vid)

        cont = ft.Container(
            content=ft.Row([ic, tx], spacing=12),
            padding=ft.padding.only(left=13 + recuo, right=14, top=10, bottom=10), border_radius=12, ink=True,
            border=ft.border.only(left=ft.BorderSide(3, "transparent")),
            tooltip=None if flyout else (_g(v, "dica") or v.rotulo), on_click=_clique,
        )
        if not acao:
            itens.setdefault(v.id, []).append((cont, ic, tx))
        if not flyout:   # o flyout é o próprio rótulo: ícone + texto sempre à mostra, mesmo com a barra só em ícones
            rotulos_menu.append(tx)
        return cont

    # Item de menu com sub-opções (ex.: Devolver RP): passar o mouse abre um flyout ao lado; clicar expande
    # as opções logo abaixo (para toque/teclado). O flyout fica no overlay da página, sobre o conteúdo.
    def _item_grupo(titulo: str, icone, filhos: List[Visao]) -> ft.Control:
        ic = ft.Icon(icone, size=20, color=T.TEXT_MUTED)
        tx = ft.Text(titulo, size=13, color=T.TEXT_MUTED, no_wrap=True, max_lines=1, overflow=ft.TextOverflow.CLIP,
                     animate_opacity=_fade_menu)
        seta = ft.Icon(ft.Icons.CHEVRON_RIGHT_ROUNDED, size=18, color=T.TEXT_FAINT, animate_opacity=_fade_menu)
        estado = {"timer": None, "aberto": False}

        def _atualizar_so_flyout():
            """Passar o mouse só mexe no flyout: o page.update() refaz a árvore inteira do app e fazia o fundo piscar."""
            try:
                flyout.update()
            except Exception:
                try:
                    page.update()
                except Exception:
                    pass

        def _ocultar_flyout():
            flyout.visible = False
            _atualizar_so_flyout()

        def _cancelar_timer():
            t = estado["timer"]
            if t is not None:
                t.cancel()
                estado["timer"] = None

        def _agendar_ocultar(_=None):
            _cancelar_timer()
            t = threading.Timer(0.25, _ocultar_flyout)
            t.daemon = True
            estado["timer"] = t
            t.start()

        def _entrou_no_pai(e):
            _cancelar_timer()
            gy, ly = getattr(e, "global_y", None), getattr(e, "local_y", None)
            if gy is not None and ly is not None:
                flyout.top = max(0, gy - ly - 6)
            flyout.visible = True
            _atualizar_so_flyout()

        def _entrou_no_flyout(_=None):
            _cancelar_timer()

        def _alternar_inline(e=None):
            _cancelar_timer()
            if estado_menu["modo"] != "expandido":   # só ícones: as opções abrem no flyout, ao lado
                _entrou_no_pai(e) if e is not None else None
                return
            flyout.visible = False
            estado["aberto"] = not estado["aberto"]
            sub.visible = estado["aberto"]
            seta.name = ft.Icons.EXPAND_MORE_ROUNDED if estado["aberto"] else ft.Icons.CHEVRON_RIGHT_ROUNDED
            for c in (flyout, sub, seta):
                try:
                    c.update()
                except Exception:
                    page.update()
                    break

        pai = ft.Container(
            content=ft.Row([ic, tx, ft.Container(expand=True), seta], spacing=12),
            padding=ft.padding.symmetric(horizontal=16, vertical=10), border_radius=12, ink=True,
            on_click=_alternar_inline)
        sub = ft.Column([_item(v, recuo=22) for v in filhos], spacing=2, visible=False)
        flyout = ft.Container(
            content=ft.Column([ft.Text(titulo, size=10, weight=ft.FontWeight.BOLD, color=T.TEXT_FAINT)] +
                              [_item(v, depois=lambda: _ocultar_flyout(), flyout=True) for v in filhos], spacing=2, tight=True),
            left=T.LARGURA_MENU - 6, top=60, visible=False, width=210, padding=6, border_radius=12,
            bgcolor=T.BG_SURFACE, border=ft.border.all(1, T.BORDER_COLOR),
            shadow=ft.BoxShadow(blur_radius=12, spread_radius=0, color="#00000055", offset=ft.Offset(0, 4)))
        page.overlay.append(flyout)
        flyouts_menu.append(flyout)
        rotulos_menu.extend([tx, seta])
        subs_menu.append((sub, estado))
        grupos_menu.append({"ids": {v.id for v in filhos}, "cont": pai, "ic": ic, "tx": tx})
        pai_hover = ft.GestureDetector(content=pai, on_enter=_entrou_no_pai, on_exit=_agendar_ocultar,
                                       mouse_cursor=ft.MouseCursor.CLICK)
        flyout.on_hover = lambda e: (_entrou_no_flyout() if str(getattr(e, "data", "")).lower() == "true"
                                     else _agendar_ocultar())
        return ft.Column([pai_hover, sub], spacing=2)

    def _itens_da_lista(visoes: List[Visao]) -> List[ft.Control]:
        """Itens do menu de um módulo; visões com o mesmo `grupo_menu` viram um único item com sub-opções."""
        saida: List[ft.Control] = []
        vistos = set()
        for v in visoes:
            g = _g(v, "grupo_menu", "") or ""
            if not g:
                saida.append(_item(v))
            elif g not in vistos:
                vistos.add(g)
                filhos = [x for x in visoes if (_g(x, "grupo_menu", "") or "") == g]
                saida.append(_item_grupo(g, _g(v, "icone_grupo") or v.icone, filhos))
        return saida

    def _grupo(titulo):
        cab = ft.Container(
            content=ft.Text(titulo, size=10, weight=ft.FontWeight.BOLD, color=T.TEXT_FAINT, no_wrap=True,
                            style=ft.TextStyle(letter_spacing=1.6)),
            padding=ft.padding.only(left=16, top=14, bottom=4), animate_opacity=_fade_menu)
        cabecalhos_grupo.append(cab)
        return cab

    itens_menu: List[ft.Control] = [_item(fixas["inicio"]), _grupo(GRUPO_TOXI)]
    itens_menu += _itens_da_lista([v for v in visoes_toxi if v.id not in aba_ids])
    itens_menu += [_grupo(GRUPO_GARGA)]
    itens_menu += _itens_da_lista([v for v in visoes_garga if v.id not in aba_ids])
    itens_menu += [ft.Container(height=8), _item(fixas["historico"]), ft.Container(expand=True), _item(fixas["config"])]

    logo = ft.Container(content=_logo_menu(32), tooltip="ToxiCleaner", ink=False)
    titulo_menu = ft.Column([ft.Text("ToxiCleaner", size=14, weight=ft.FontWeight.BOLD, color=T.TEXT_MAIN, no_wrap=True),
                             ft.Text(f"+ Garga Intel · v{T.VERSAO_APP}", size=11, color=T.TEXT_MUTED, no_wrap=True)],
                            spacing=0, expand=True, animate_opacity=_fade_menu)
    cabecalho_menu = ft.Row([logo, titulo_menu], spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER)
    lista_menu = ft.Column(itens_menu, spacing=2, expand=True)

    _anim_menu = ft.Animation(MA.DURACAO_ANIMACAO_MS, ft.AnimationCurve.EASE_IN_OUT_CUBIC)
    conteudo_menu = ft.Column([ft.Container(cabecalho_menu, padding=ft.padding.only(left=10)), lista_menu], spacing=6,
                              animate_opacity=_fade_menu)
    menu = ft.Container(
        content=conteudo_menu,
        width=T.LARGURA_MENU, bgcolor=T.BG_SURFACE, padding=ft.padding.symmetric(vertical=16, horizontal=10),
        clip_behavior=ft.ClipBehavior.HARD_EDGE, animate=_anim_menu,
    )

    # Alça na borda direita da barra: arrastar redimensiona e a barra fica onde foi solta (sem encaixes); clique alterna
    # completo <-> ícones. Com a barra oculta ela fica na borda esquerda da janela e reabre com clique ou arrasto.
    estado_menu.setdefault("largura", MA.LARGURA_COMPLETA_MIN)
    linha_alca = ft.Container(width=2, bgcolor=T.BORDER_COLOR, border_radius=1, animate=ft.Animation(120, ft.AnimationCurve.EASE_OUT))
    corpo_alca = ft.Container(content=linha_alca, width=MA.LARGURA_ALCA, alignment=ft.alignment.center,
                              animate=ft.Animation(160, ft.AnimationCurve.EASE_OUT))
    grip_alca = ft.Icon(ft.Icons.DRAG_INDICATOR, size=12, color=T.TEXT_MUTED)    # alça visível com a barra recolhida
    arrasto = {"ativo": False, "hover": False, "largura": 0.0, "ultimo_toque": 0.0, "x0": None, "w0": 0.0,
               "atualizacoes": 0, "rotulos": True}

    def _realcar_alca():
        ativa = arrasto["ativo"] or arrasto["hover"]
        linha_alca.bgcolor = T.COLOR_ACCENT if ativa else T.BORDER_COLOR
        linha_alca.width = 3 if ativa else (4 if estado_menu["modo"] == "oculto" else 2)
        try:
            linha_alca.update()
        except Exception:
            pass

    def _passou_mouse(e):
        arrasto["hover"] = True
        if not arrasto["ativo"]:
            _realcar_alca()

    def _saiu_mouse(e):
        arrasto["hover"] = False
        if not arrasto["ativo"]:
            _realcar_alca()

    def _arrasto_inicio(e):
        arrasto["ativo"] = True
        arrasto["w0"] = arrasto["largura"] = float(menu.width or 0)
        arrasto["x0"] = getattr(e, "global_x", None)
        arrasto["rotulos"] = MA.texto_visivel(arrasto["w0"])
        menu.animate = None            # o arrasto segue o mouse sem atraso; a curva só vale no assentamento
        _realcar_alca()

    def _largura_do_evento(e):
        """Largura alvo. Usa a posição absoluta do mouse (não acumula atraso se o cliente pular eventos)."""
        gx = getattr(e, "global_x", None)
        if arrasto["x0"] is not None and isinstance(gx, (int, float)):
            alvo = arrasto["w0"] + (gx - arrasto["x0"])
        else:
            alvo = arrasto["largura"] + float(getattr(e, "delta_x", 0) or 0)
        return max(0.0, min(float(MA.largura_maxima(_largura_janela())), alvo))

    def _fade_rotulos(visiveis: bool):
        for c in rotulos_menu + cabecalhos_grupo + [titulo_menu]:
            c.opacity = 1 if visiveis else 0

    def _arrasto_move(e):
        """Cada evento move a barra para onde o mouse está: sem degraus, sem limite de taxa, sem tocar na página."""
        w = arrasto["largura"] = _largura_do_evento(e)
        menu.width = w
        arrasto["atualizacoes"] += 1
        visiveis = MA.texto_visivel(w)
        if visiveis != arrasto["rotulos"]:        # só ao cruzar o limiar: os rótulos aparecem/somem com fade
            arrasto["rotulos"] = visiveis
            _fade_rotulos(visiveis)
        try:
            menu.update()
        except Exception:
            pass

    def _arrasto_fim(e):
        arrasto["ativo"] = False
        w = arrasto["largura"]
        modo = MA.modo_para_largura(w)
        # uma única vez: a barra fica exatamente onde foi solta (sem animar, sem encaixe) e a largura é persistida
        _definir_menu(modo, salvar=True, largura=w if modo == "expandido" else None, animar=False)
        _realcar_alca()

    def _clicou_na_alca(e):
        agora = time.monotonic()
        if agora - arrasto["ultimo_toque"] < 0.4:   # duplo clique = um só toque (não volta ao estado anterior)
            return
        arrasto["ultimo_toque"] = agora
        novo = MA.alternar(estado_menu["modo"])
        if novo == "expandido" and estado_menu["largura"] < MA.LIMIAR_TEXTO:
            estado_menu["largura"] = MA.LARGURA_COMPLETA_MIN   # a largura livre era estreita demais para os rótulos
        _definir_menu(novo)

    alca = ft.GestureDetector(
        content=corpo_alca, mouse_cursor=ft.MouseCursor.RESIZE_LEFT_RIGHT,
        on_enter=_passou_mouse, on_exit=_saiu_mouse, on_tap=_clicou_na_alca,
        drag_interval=0, hover_interval=100,
        on_horizontal_drag_start=_arrasto_inicio, on_horizontal_drag_update=_arrasto_move, on_horizontal_drag_end=_arrasto_fim,
    )

    def _largura_janela():
        v = getattr(page, "width", None)
        return v if isinstance(v, (int, float)) else None

    def _definir_menu(modo: str, salvar: bool = True, largura=None, animar: bool = True):
        """Ajusta a barra (completo com largura própria, só ícones ou oculta); o estado fica lembrado."""
        if modo not in MA.MODOS:
            modo = "expandido"
        estado_menu["modo"] = modo
        if modo == "expandido":
            estado_menu["largura"] = MA.limitar_completa(largura if largura is not None else estado_menu["largura"], _largura_janela())
        oculto = modo == "oculto"
        larg = MA.largura_do_modo(modo, estado_menu["largura"], _largura_janela())
        compacto = oculto or not MA.texto_visivel(larg)   # sem espaço para os rótulos: ficam só os ícones
        menu.animate = _anim_menu if animar else None
        menu.width = larg
        corpo_alca.width = MA.LARGURA_ALCA_OCULTA if oculto else MA.LARGURA_ALCA
        corpo_alca.content = grip_alca if oculto else linha_alca
        corpo_alca.bgcolor = T.BG_SURFACE if oculto else None   # oculta: vira uma aba visível na borda, com ícone de arrastar
        alca.content.tooltip = "Arraste para abrir o menu (ou clique)" if oculto else None
        arrasto["rotulos"] = not compacto
        _fade_rotulos(not compacto)                # fade, sem trocar 'visible' (nada quebra de linha nem pula)
        conteudo_menu.opacity = 0 if oculto else 1
        for sub, est in subs_menu:
            sub.visible = (not compacto) and est["aberto"]
        for fl in flyouts_menu:
            fl.visible = False
            fl.left = larg + corpo_alca.width - 6
        _realcar_alca()
        if salvar:
            try:
                page.client_storage.set("shell.menu", modo)
                page.client_storage.set("shell.menu_largura", int(estado_menu["largura"]))
            except Exception:
                pass  # sem armazenamento (teste/primeira execução): o estado só vale nesta sessão
        try:
            page.update()
        except Exception:
            pass

    try:
        _modo_salvo = page.client_storage.get("shell.menu")
        _larg_salva = page.client_storage.get("shell.menu_largura")
    except Exception:
        _modo_salvo = _larg_salva = None
    _modo_salvo, _larg_salva = MA.estado_salvo(_modo_salvo, _larg_salva, _largura_janela())
    estado_menu["largura"] = _larg_salva
    if _modo_salvo in ("icones", "oculto") or _larg_salva != MA.LARGURA_COMPLETA_MIN:
        _definir_menu(_modo_salvo, salvar=False, animar=False)

    def _ao_redimensionar(e=None):
        """Janela encolheu: o menu completo não pode ocupar mais do que cabe."""
        if estado_menu["modo"] == "expandido":
            novo = MA.limitar_completa(estado_menu["largura"], _largura_janela())
            if novo != estado_menu["largura"]:
                _definir_menu("expandido", salvar=False, largura=novo, animar=False)

    try:
        page.on_resized = _ao_redimensionar
    except Exception:
        pass

    # ---------------- área de conteúdo: tudo montado, só alterna 'visible' ----------------
    envoltorios: Dict[str, ft.Container] = {}
    for vid, v in por_id.items():
        if _g(v, "acao") or vid in aba_ids:     # as abas do Histórico vivem dentro da página Histórico
            continue
        envoltorios[vid] = ft.Container(content=v.controle, expand=True, visible=False,
                                        padding=ft.padding.only(left=24, right=24, top=20, bottom=16))
    area = ft.Column(list(envoltorios.values()), expand=True, spacing=0)

    def mostrar(vid: str):
        if vid in aba_ids:          # rota antiga de uma aba: abre a página Histórico já nessa aba
            _selecionar_aba(vid)
            vid = PAGINA_HISTORICO
        if vid not in envoltorios:
            return
        for k, w in envoltorios.items():
            w.visible = k == vid
        for k, lista in itens.items():
            sel = k == vid
            for cont, ic, tx in lista:
                cont.bgcolor = T.ACCENT_BG if sel else None
                cont.border = ft.border.only(left=ft.BorderSide(3, T.COLOR_BRAND if sel else "transparent"))
                ic.color = T.COLOR_BRAND if sel else T.TEXT_MUTED
                tx.color = T.TEXT_MAIN if sel else T.TEXT_MUTED
        for g in grupos_menu:      # o item do grupo fica realçado enquanto uma sub-opção está aberta
            sel = vid in g["ids"]
            g["cont"].bgcolor = T.ACCENT_BG if sel else None
            g["ic"].color = T.COLOR_BRAND if sel else T.TEXT_MUTED
            g["tx"].color = T.TEXT_MAIN if sel else T.TEXT_MUTED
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

    fechando = {"iniciado": False}

    def encerrar(*_):
        """Fecha na hora: esconde a janela e só então limpa em segundo plano (prazo curto, threads daemon),
        encerrando o processo e seus filhos (driver/navegador do robô). Nenhum update de UI depois de esconder."""
        if fechando["iniciado"]:
            return
        fechando["iniciado"] = True
        try:
            page.window.visible = False
            page.update()
        except Exception:
            pass   # sem janela (teste) ou já fechada

        def _fechar_visao(v, f):
            try:
                f()
            except Exception:
                log.error("ao_fechar(%s) falhou:\n%s", v.id, traceback.format_exc())

        def _limpar():
            prazo = time.monotonic() + TEMPO_LIMITE_FECHAR
            threads = []
            for v in _todas_visoes():
                f = _g(v, "ao_fechar")
                if callable(f):
                    t = threading.Thread(target=_fechar_visao, args=(v, f), daemon=True)
                    t.start()
                    threads.append(t)
            for t in threads:
                t.join(max(0.0, prazo - time.monotonic()))
            try:
                page.window.destroy()
            except Exception:
                pass
            finalizar_processo()

        threading.Thread(target=_limpar, daemon=True).start()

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
            encerrar()   # confirmado: fecha sem mais atualizações de tela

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
    page.add(ft.Row([menu, alca, fundo], expand=True, spacing=0, vertical_alignment=ft.CrossAxisAlignment.STRETCH))
    mostrar("inicio")
    if not os.environ.get("PYTEST_CURRENT_TEST"):
        # Conexão obrigatória: sem código validado o app fica bloqueado nesse diálogo (só interface; a proteção dos dados é o
        # servidor). Já conectado abre normal, mesmo sem internet; código revogado/trocado bloqueia de novo.
        from toxigarga_core.history import conexao as _conexao

        _bloqueio = equipe_ui.exigir_conexao(page)
        _conexao.ao_revogar(_bloqueio.revogado)
    return {"ctx": ctx, "modulos": modulos, "por_id": por_id, "mostrar": mostrar, "menu": menu, "area": area,
            "envoltorios": envoltorios, "itens": itens, "encerrar": encerrar,
            "ao_evento_janela": ao_evento_janela, "robo_rodando": _robo_rodando,
            "definir_menu": _definir_menu, "estado_menu": estado_menu, "alca": alca, "linha_alca": linha_alca,
            "corpo_alca": corpo_alca, "arrasto_estado": arrasto, "arrasto": {"inicio": _arrasto_inicio, "move": _arrasto_move, "fim": _arrasto_fim}}


def main(page: ft.Page):
    montar(page)
