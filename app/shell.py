"""Janela única do app: tema, título, tamanho, menu lateral agrupado e fechamento seguro.

Os módulos (modulos/<m>/visoes.py) só devolvem `Visao`s (ver app/contexto.py). O shell é o único
dono de page.title/window/theme/bgcolor e do page.add. As telas ficam MONTADAS e só alternam a
visibilidade, então um robô em segundo plano continua rodando e o estado da tela não se perde.
"""
from __future__ import annotations

import base64
import importlib
import logging
import threading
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
    ("garga.enforcement", "Punição", ft.Icons.GAVEL_ROUNDED, "Aplicação de punições e bans"),
    ("garga.registros", "Registros", ft.Icons.RECEIPT_LONG_ROUNDED, "Registros de punição"),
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
            _cartao_modulo("GARGA INTEL", "Scanner, punições e registros de jogadores.",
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
    itens: Dict[str, List[tuple]] = {}   # id -> [(container, icone, texto)] (um item pode aparecer no menu e no flyout)
    ativo = {"id": None}
    grupos_menu: List[dict] = []         # itens com sub-opções: {"ids", "cont", "ic", "tx"}
    # Barra lateral recolhível: expandido (textos) | icones (só ícones) | oculto (só o botão de reabrir).
    estado_menu = {"modo": "expandido"}
    rotulos_menu: List[ft.Control] = []      # textos e setas que somem no modo só ícones
    conts_menu: List[tuple] = []             # (container do item, recuo) para ajustar o padding
    subs_menu: List[tuple] = []              # (coluna de sub-opções, estado do grupo)
    flyouts_menu: List[ft.Container] = []
    cabecalhos_grupo: List[ft.Control] = []  # títulos "TOXICLEANER" / "GARGA"

    def _item(v: Visao, recuo: int = 0, depois=None) -> ft.Control:
        ic = ft.Icon(v.icone, size=20, color=T.TEXT_MUTED)
        tx = ft.Text(v.rotulo, size=13, color=T.TEXT_MUTED)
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
            padding=ft.padding.only(left=14 + recuo, right=14, top=10, bottom=10), border_radius=10, ink=True,
            tooltip=_g(v, "dica") or v.rotulo, on_click=_clique,
        )
        if not acao:
            itens.setdefault(v.id, []).append((cont, ic, tx))
        rotulos_menu.append(tx)
        conts_menu.append((cont, recuo))
        return cont

    # Item de menu com sub-opções (ex.: Devolver RP): passar o mouse abre um flyout ao lado; clicar expande
    # as opções logo abaixo (para toque/teclado). O flyout fica no overlay da página, sobre o conteúdo.
    def _item_grupo(titulo: str, icone, filhos: List[Visao]) -> ft.Control:
        ic = ft.Icon(icone, size=20, color=T.TEXT_MUTED)
        tx = ft.Text(titulo, size=13, color=T.TEXT_MUTED)
        seta = ft.Icon(ft.Icons.CHEVRON_RIGHT_ROUNDED, size=18, color=T.TEXT_FAINT)
        estado = {"timer": None, "aberto": False}

        def _ocultar_flyout():
            flyout.visible = False
            try:
                page.update()
            except Exception:
                pass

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
            page.update()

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
            page.update()

        pai = ft.Container(
            content=ft.Row([ic, tx, ft.Container(expand=True), seta], spacing=12),
            padding=ft.padding.symmetric(horizontal=14, vertical=10), border_radius=10, ink=True,
            on_click=_alternar_inline)
        sub = ft.Column([_item(v, recuo=22) for v in filhos], spacing=2, visible=False)
        flyout = ft.Container(
            content=ft.Column([ft.Text(titulo, size=10, weight=ft.FontWeight.BOLD, color=T.TEXT_FAINT)] +
                              [_item(v, depois=lambda: _ocultar_flyout()) for v in filhos], spacing=2, tight=True),
            left=T.LARGURA_MENU - 6, top=60, visible=False, width=210, padding=6, border_radius=12,
            bgcolor=T.BG_SURFACE, border=ft.border.all(1, T.BORDER_COLOR),
            shadow=ft.BoxShadow(blur_radius=12, spread_radius=0, color="#00000055", offset=ft.Offset(0, 4)))
        page.overlay.append(flyout)
        flyouts_menu.append(flyout)
        rotulos_menu.extend([tx, seta])
        conts_menu.append((pai, 0))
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
            content=ft.Text(titulo, size=10, weight=ft.FontWeight.BOLD, color=T.TEXT_FAINT,
                            style=ft.TextStyle(letter_spacing=1.6)),
            padding=ft.padding.only(left=14, top=14, bottom=4))
        cabecalhos_grupo.append(cab)
        return cab

    itens_menu: List[ft.Control] = [_item(fixas["inicio"]), _grupo(GRUPO_TOXI)]
    itens_menu += _itens_da_lista(visoes_toxi)
    itens_menu += [_grupo(GRUPO_GARGA)]
    itens_menu += _itens_da_lista(visoes_garga)
    itens_menu += [ft.Container(height=8), _item(fixas["historico"]), ft.Container(expand=True), _item(fixas["config"])]

    logo = ft.Container(content=_logo_menu(32), tooltip="ToxiCleaner", ink=False)
    titulo_menu = ft.Column([ft.Text("ToxiCleaner", size=14, weight=ft.FontWeight.BOLD, color=T.TEXT_MAIN),
                             ft.Text(f"+ Garga Intel · v{T.VERSAO_APP}", size=11, color=T.TEXT_MUTED)], spacing=0, expand=True)
    btn_recolher = ft.IconButton(icon=ft.Icons.CHEVRON_LEFT_ROUNDED, icon_size=20, icon_color=T.TEXT_MUTED,
                                 tooltip="Recolher o menu (só ícones)", on_click=lambda e: _definir_menu(
                                     "icones" if estado_menu["modo"] == "expandido" else "expandido"))
    btn_ocultar = ft.IconButton(icon=ft.Icons.KEYBOARD_DOUBLE_ARROW_LEFT_ROUNDED, icon_size=18, icon_color=T.TEXT_FAINT,
                                tooltip="Ocultar o menu", on_click=lambda e: _definir_menu("oculto"))
    btn_abrir = ft.IconButton(icon=ft.Icons.MENU_ROUNDED, icon_size=20, icon_color=T.TEXT_MUTED, visible=False,
                              tooltip="Mostrar o menu", on_click=lambda e: _definir_menu("expandido"))
    cabecalho_menu = ft.Row([logo, titulo_menu, btn_ocultar, btn_recolher], spacing=6,
                            vertical_alignment=ft.CrossAxisAlignment.CENTER)
    # Só ícones (72 px): não cabe a linha inteira; o emblema e os DOIS controles ficam empilhados e sempre visíveis.
    btn_expandir_i = ft.IconButton(icon=ft.Icons.CHEVRON_RIGHT_ROUNDED, icon_size=20, icon_color=T.TEXT_MUTED,
                                   tooltip="Expandir o menu", on_click=lambda e: _definir_menu("expandido"))
    btn_ocultar_i = ft.IconButton(icon=ft.Icons.KEYBOARD_DOUBLE_ARROW_LEFT_ROUNDED, icon_size=18, icon_color=T.TEXT_FAINT,
                                  tooltip="Ocultar o menu", on_click=lambda e: _definir_menu("oculto"))
    cabecalho_icones = ft.Column([ft.Container(content=_logo_menu(32), tooltip="ToxiCleaner"), btn_expandir_i, btn_ocultar_i],
                                 spacing=0, horizontal_alignment=ft.CrossAxisAlignment.CENTER, visible=False)
    lista_menu = ft.Column(itens_menu, spacing=2, expand=True)

    menu = ft.Container(
        content=ft.Column([cabecalho_menu, cabecalho_icones, btn_abrir, lista_menu], spacing=2),
        width=T.LARGURA_MENU, bgcolor=T.BG_SURFACE, padding=ft.padding.symmetric(vertical=12, horizontal=10),
        border=ft.border.only(right=ft.border.BorderSide(1, T.BORDER_COLOR)),
        clip_behavior=ft.ClipBehavior.HARD_EDGE, animate=ft.Animation(220, ft.AnimationCurve.EASE_OUT),
    )

    def _definir_menu(modo: str, salvar: bool = True):
        """Desliza a largura do menu entre expandido, só ícones e oculto; o estado fica lembrado."""
        if modo not in ("expandido", "icones", "oculto"):
            modo = "expandido"
        estado_menu["modo"] = modo
        compacto = modo != "expandido"
        larg = {"expandido": T.LARGURA_MENU, "icones": T.LARGURA_MENU_ICONES, "oculto": T.LARGURA_MENU_OCULTO}[modo]
        menu.width = larg
        menu.padding = ft.padding.symmetric(vertical=12, horizontal=10 if modo != "oculto" else 2)
        for c in rotulos_menu + cabecalhos_grupo:
            c.visible = not compacto
        for cont, recuo in conts_menu:
            cont.padding = (ft.padding.symmetric(horizontal=16, vertical=10) if compacto
                            else ft.padding.only(left=14 + recuo, right=14, top=10, bottom=10))
        for sub, est in subs_menu:
            sub.visible = (not compacto) and est["aberto"]
        for fl in flyouts_menu:
            fl.visible = False
            fl.left = larg - 6
        titulo_menu.visible = btn_ocultar.visible = modo == "expandido"
        logo.visible = modo == "expandido"
        cabecalho_menu.visible = modo == "expandido"
        cabecalho_icones.visible = modo == "icones"     # recolher/expandir e ocultar sempre à mão
        btn_recolher.icon = ft.Icons.CHEVRON_LEFT_ROUNDED if modo == "expandido" else ft.Icons.CHEVRON_RIGHT_ROUNDED
        btn_recolher.tooltip = "Recolher o menu (só ícones)" if modo == "expandido" else "Expandir o menu"
        btn_abrir.visible = modo == "oculto"
        lista_menu.visible = modo != "oculto"
        if salvar:
            try:
                page.client_storage.set("shell.menu", modo)
            except Exception:
                pass  # sem armazenamento (teste/primeira execução): o estado só vale nesta sessão
        try:
            page.update()
        except Exception:
            pass

    try:
        _modo_salvo = page.client_storage.get("shell.menu")
    except Exception:
        _modo_salvo = None
    if _modo_salvo in ("icones", "oculto"):
        _definir_menu(_modo_salvo, salvar=False)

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
        for k, lista in itens.items():
            sel = k == vid
            for cont, ic, tx in lista:
                cont.bgcolor = T.BG_INPUT if sel else None
                ic.color = T.COLOR_BRAND if sel else T.TEXT_MUTED
                tx.color = T.TEXT_MAIN if sel else T.TEXT_MUTED
        for g in grupos_menu:      # o item do grupo fica realçado enquanto uma sub-opção está aberta
            sel = vid in g["ids"]
            g["cont"].bgcolor = T.BG_INPUT if sel else None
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
            "ao_evento_janela": ao_evento_janela, "robo_rodando": _robo_rodando,
            "definir_menu": _definir_menu, "estado_menu": estado_menu}


def main(page: ft.Page):
    montar(page)
