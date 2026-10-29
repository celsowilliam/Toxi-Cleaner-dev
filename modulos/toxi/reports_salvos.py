"""Lista "Reports salvos" do Histórico GC: todos os reports limpos, para abrir um a um (válidos, hack, smurf, inválidos...).

Mostra o que o robô guardou de cada report (arquivo permanente `reports_arquivo.jsonl` + o CSV de histórico): clicar
abre o detalhe com data, quem tratou, tipo, partida, reportante, reportado(s), descrição, provas e o texto completo da
página. Reports limpos antes de o arquivo existir aparecem só com o resumo. `filtrar` e `texto_de_busca` são puras.
"""
import re
from datetime import date, datetime, timedelta
from types import SimpleNamespace

import flet as ft

from modulos.toxi import analise_report as ar
from modulos.toxi.bot import arquivo_reports, estatisticas
from modulos.toxi.toxi_flet import (
    BG_CARD, BG_INPUT, BG_SURFACE, BORDER_COLOR, COLOR_BRAND, TEXT_MAIN, TEXT_MUTED,
)

PASSO = 100
PERIODOS = [("tudo", "Tudo"), ("hoje", "Hoje"), ("7", "7 dias"), ("30", "30 dias")]
ROTULOS = {c: r for c, r, _d in estatisticas.GRUPOS}


def _data_item(item):
    try:
        return datetime.strptime(str(item.get("data_report", ""))[:10], "%d/%m/%Y").date()
    except ValueError:
        return None


def texto_de_busca(item):
    """Tudo o que dá para procurar num report salvo, em minúsculas."""
    r = item.get("registro") or {}
    jogadores = " ".join(f"{j.get('id', '')} {j.get('nick', '')}" for j in r.get("jogadores", []))
    partes = [item["id"], item.get("resultado"), item.get("motivo"), item.get("staff"), r.get("descricao"), r.get("reportante"),
              r.get("duplicado_de"),
              r.get("partida"), r.get("tipo_report"), r.get("categoria"), jogadores, r.get("provas"), " ".join(item.get("links") or [])]
    return " ".join(str(p) for p in partes if p).lower()


def filtrar(itens, grupo="todos", busca="", periodo="tudo", hoje=None):
    hoje = hoje or date.today()
    busca = (busca or "").strip().lower()
    limite = {"hoje": hoje, "7": hoje - timedelta(days=6), "30": hoje - timedelta(days=29)}.get(periodo)
    saida = []
    for i in itens:
        if grupo != "todos" and i.get("grupo") != grupo:
            continue
        if limite is not None:
            d = _data_item(i)
            if d is None or d < limite:
                continue
        if busca and busca not in texto_de_busca(i):
            continue
        saida.append(i)
    return saida


def contagem_por_grupo(itens):
    cont = {c: 0 for c in estatisticas.CHAVES}
    for i in itens:
        cont[i.get("grupo", "outros")] = cont.get(i.get("grupo", "outros"), 0) + 1
    return cont


def _pessoa(jid, nick):
    jid, nick = str(jid or "").strip(), str(nick or "").strip()
    return f"{nick} ({jid})" if nick and jid else (nick or jid)


def campos_do_detalhe(item):
    """[(rótulo, valor)] do painel de detalhe, só o que existe."""
    r = item.get("registro") or {}
    campos = [("Data do report", item.get("data_report")), ("Resultado", item.get("resultado")), ("Tratado por", item.get("staff")),
              ("Tipo de report", r.get("tipo_report")), ("Modo de jogo", r.get("modo_jogo")), ("Partida", r.get("partida")),
              ("Reportante", r.get("reportante")),
              ("Reportado(s)", ", ".join(_pessoa(j.get("id"), j.get("nick")) for j in r.get("jogadores", [])) or None),
              ("Critério do duplicado", r.get("duplicado_motivo")),
              ("Motivo / tags", item.get("motivo")), ("Salvo em", (r.get("salvo_em") or "").replace("T", " ") or None)]
    return [(k, str(v)) for k, v in campos if v not in (None, "", "None")]


def principal_de(item):
    """Número do report principal (original) de um duplicado, ou '' se não for duplicado."""
    return str((item.get("registro") or {}).get("duplicado_de") or "").strip()


def duplicados_do(item, itens):
    """Números dos reports salvos que foram marcados como duplicados deste (do mais antigo ao mais novo)."""
    rid = str(item.get("id", ""))
    achados = [i["id"] for i in itens if i is not item and principal_de(i) == rid]
    return sorted(achados, key=lambda x: int(x) if str(x).isdigit() else 0)


def _links_do_detalhe(item):
    r = item.get("registro") or {}
    vistos, saida = set(), []
    for l in list(item.get("links") or []) + ar.extrair_links(r.get("provas", "")):
        if l not in vistos:
            vistos.add(l)
            saida.append(l)
    return saida


def construir(page, config_data, cores, abrir_report=None, copiar_url=None, abrir_link=None, copiar=None, carregar_dados=None):
    """Seção da página Histórico. `carregar_dados()` devolve a lista de itens (injetável nos testes)."""
    abrir_report = abrir_report or (lambda rid: None)
    copiar_url = copiar_url or (lambda rid: None)
    abrir_link = abrir_link or (lambda url: page.launch_url(url))
    copiar = copiar or (lambda texto: page.set_clipboard(texto))

    def _carregar():
        try:
            base = estatisticas.carregar(config_data)
            return arquivo_reports.combinar(base.unicos, arquivo_reports.carregar(config_data))
        except Exception:
            return []

    carregar_dados = carregar_dados or _carregar
    estado = {"itens": [], "grupo": "todos", "periodo": "tudo", "mostrar": PASSO}
    busca = ft.TextField(hint_text="Buscar por nº do report, jogador, reportante, partida, descrição, link…", expand=True,
                         bgcolor=BG_INPUT, border_color="transparent", border_radius=10, content_padding=14, text_size=13)
    lista = ft.ListView(spacing=8, height=460, padding=ft.padding.only(right=6))
    titulo = ft.Text("Reports salvos", size=15, weight=ft.FontWeight.BOLD, color=TEXT_MAIN)
    resumo = ft.Text("", size=12, color=TEXT_MUTED)
    chips = {}
    chips_periodo = {}
    mais = ft.TextButton("Mostrar mais", visible=False)

    def _chip(chave, rotulo, cor, ao_clicar):
        txt = ft.Text(rotulo, size=12, weight=ft.FontWeight.W_600)
        c = ft.Container(content=txt, border_radius=999, padding=ft.padding.symmetric(horizontal=12, vertical=5), ink=True,
                         on_click=lambda e: ao_clicar(chave), border=ft.border.all(1, BORDER_COLOR))
        chips[chave] = (c, txt, cor, rotulo)
        return c

    def _pintar_chips():
        cont = contagem_por_grupo(estado["itens"])
        for chave, (c, txt, cor, rotulo) in chips.items():
            ativo = chave == estado["grupo"]
            n = len(estado["itens"]) if chave == "todos" else cont.get(chave, 0)
            txt.value = f"{rotulo} {n}"
            c.bgcolor = cor if ativo else BG_INPUT
            txt.color = BG_SURFACE if ativo else TEXT_MAIN

    def _linha(item):
        """Card do report: clicar nele abre o report na GC (no navegador); o ícone (i) abre o que foi salvo."""
        r = item.get("registro") or {}
        cor = cores.get(item.get("grupo"), TEXT_MUTED)
        alvo = ", ".join(_pessoa(j.get("id"), j.get("nick")) for j in r.get("jogadores", [])[:2])
        n_links = len(item.get("links") or [])
        extra = "" if item.get("detalhes") else (f"  ·  resumo antigo{f' · {n_links} link(s)' if n_links else ''}")
        detalhe = item.get("motivo") or item.get("resultado") or "Sem detalhes"
        if principal_de(item):
            detalhe = f"Duplicado do #{principal_de(item)}"
        return ft.Container(
            content=ft.Row([
                ft.Container(width=4, height=40, bgcolor=cor, border_radius=2),
                ft.Text(f"#{item['id']}", size=15, weight=ft.FontWeight.BOLD, color=TEXT_MAIN, width=90),
                ft.Container(ft.Container(content=ft.Text(ROTULOS.get(item.get("grupo"), "Outros"), size=11, weight=ft.FontWeight.BOLD, color=BG_SURFACE),
                                          bgcolor=cor, border_radius=999, padding=ft.padding.symmetric(horizontal=10, vertical=2)),
                             width=150, alignment=ft.alignment.center_left),
                # colunas alinhadas e espalhadas pela largura: motivo | data | quem tratou | jogadores (cada coisa no seu lugar)
                ft.Text(detalhe + extra, size=13, color=TEXT_MAIN, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS, expand=4),
                ft.Text(item.get("data_report") or "—", size=12, color=TEXT_MUTED, width=100, no_wrap=True),
                ft.Text(item.get("staff") or "—", size=12, color=TEXT_MUTED, width=110, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
                ft.Text(alvo or "—", size=12, color=TEXT_MUTED, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS, expand=3,
                        tooltip="Jogadores reportados"),
                ft.IconButton(ft.Icons.INFO_OUTLINE_ROUNDED, icon_size=18, width=34, height=34, icon_color=TEXT_MUTED,
                              tooltip="Ver o que foi salvo deste report", on_click=lambda e, it=item: abrir_detalhe(it)),
                ft.Icon(ft.Icons.OPEN_IN_NEW_ROUNDED, size=18, color=TEXT_MUTED),
            ], spacing=12, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            bgcolor=BG_CARD, border_radius=10, padding=ft.padding.symmetric(horizontal=12, vertical=9), ink=True,
            on_click=lambda e, rid=item["id"]: abrir_report(rid), tooltip="Abrir este report na GC")

    def renderizar(*_, sem_update=False):
        achados = filtrar(estado["itens"], estado["grupo"], busca.value, estado["periodo"])
        _pintar_chips()
        for chave, (c, t) in chips_periodo.items():
            c.bgcolor = BG_INPUT if chave != estado["periodo"] else COLOR_BRAND
            t.color = TEXT_MAIN if chave != estado["periodo"] else BG_SURFACE
        visiveis = achados[:estado["mostrar"]]
        lista.controls = [_linha(i) for i in visiveis] or [
            ft.Container(content=ft.Text("Nenhum report salvo com esse filtro." if estado["itens"] else
                                         "Ainda não há reports salvos. Eles aparecem aqui conforme o robô limpa.",
                                         size=13, color=TEXT_MUTED), padding=16)]
        resumo.value = f"{len(achados)} de {len(estado['itens'])} reports" + (f" · mostrando {len(visiveis)}" if len(achados) > len(visiveis) else "")
        mais.visible = len(achados) > len(visiveis)
        if sem_update:      # quem chamou já atualiza a página (ex.: o Histórico, depois de redesenhar o gráfico)
            return
        try:
            page.update()
        except Exception:
            pass

    def _filtro_grupo(chave):
        estado["grupo"], estado["mostrar"] = chave, PASSO
        renderizar()

    def definir_grupo(chave):
        """Escolhe o tipo a ver (usado pelo seletor 'Ver reports' do topo do Histórico)."""
        _filtro_grupo(chave if chave in ROTULOS else "todos")

    def _filtro_periodo(chave):
        estado["periodo"], estado["mostrar"] = chave, PASSO
        renderizar()

    def _mais(e):
        estado["mostrar"] += PASSO
        renderizar()

    mais.on_click = _mais
    busca.on_change = lambda e: (estado.__setitem__("mostrar", PASSO), renderizar())

    chips_grupo_row = ft.Row([_chip("todos", "Todos", COLOR_BRAND, _filtro_grupo)] +
                             [_chip(c, r, cores.get(c, TEXT_MUTED), _filtro_grupo) for c, r, _d in estatisticas.GRUPOS],
                             spacing=8, run_spacing=8, wrap=True)
    periodo_row = []
    for chave, rotulo in PERIODOS:
        t = ft.Text(rotulo, size=12, weight=ft.FontWeight.W_600, color=TEXT_MAIN)
        c = ft.Container(content=t, border_radius=999, padding=ft.padding.symmetric(horizontal=12, vertical=5), ink=True,
                         bgcolor=BG_INPUT, on_click=lambda e, k=chave: _filtro_periodo(k))
        chips_periodo[chave] = (c, t)
        periodo_row.append(c)

    # ---------------- detalhe ----------------
    def abrir_detalhe(item):
        r = item.get("registro") or {}
        cor = cores.get(item.get("grupo"), TEXT_MUTED)
        linhas = [ft.Row([ft.Text(f"#{item['id']}", size=22, weight=ft.FontWeight.BOLD, color=TEXT_MAIN, selectable=True),
                          ft.Container(content=ft.Text(ROTULOS.get(item.get("grupo"), "Outros"), size=12, weight=ft.FontWeight.BOLD,
                                                       color=BG_SURFACE), bgcolor=cor, border_radius=999,
                                       padding=ft.padding.symmetric(horizontal=12, vertical=3))], spacing=12)]
        if not item.get("detalhes"):
            linhas.append(ft.Container(content=ft.Text("Este report foi limpo antes do arquivo de reports existir: só há o "
                                                       "resumo (resultado, data, motivo e links).", size=12, color=TEXT_MUTED),
                                       bgcolor=BG_INPUT, border_radius=8, padding=10))
        principal = principal_de(item)
        if principal:
            achado = next((i for i in estado["itens"] if i["id"] == principal), None)
            botoes = [ft.TextButton("Abrir na GC", icon=ft.Icons.OPEN_IN_NEW_ROUNDED, on_click=lambda e, p=principal: abrir_report(p))]
            if achado is not None:
                botoes.append(ft.TextButton("Ver aqui", on_click=lambda e, a=achado: (_fechar_atual(), abrir_detalhe(a))))
            situacao = (f"{ROTULOS.get(achado.get('grupo'), 'Outros')} · {achado.get('data_report') or '—'}" if achado is not None
                        else "ainda não está nos reports salvos")
            linhas.append(ft.Container(bgcolor=BG_INPUT, border_radius=8, padding=10, content=ft.Column([
                ft.Text("Duplicado do report principal", size=11, color=TEXT_MUTED),
                ft.Row([ft.Text(f"#{principal}", size=16, weight=ft.FontWeight.BOLD, color=TEXT_MAIN, selectable=True),
                        ft.Text(situacao, size=12, color=TEXT_MUTED, expand=True), *botoes], spacing=8,
                       vertical_alignment=ft.CrossAxisAlignment.CENTER),
            ], spacing=4)))
        filhos = duplicados_do(item, estado["itens"])
        if filhos:
            linhas.append(ft.Column([ft.Text("Reports marcados como duplicados deste", size=11, color=TEXT_MUTED),
                                     ft.Row([ft.TextButton(f"#{f}", on_click=lambda e, f=f: abrir_report(f),
                                                           tooltip="Abrir este duplicado na GC") for f in filhos],
                                            wrap=True, spacing=4)], spacing=1))
        for rotulo, valor in campos_do_detalhe(item):
            linhas.append(ft.Column([ft.Text(rotulo, size=11, color=TEXT_MUTED),
                                     ft.Text(valor, size=13, color=TEXT_MAIN, selectable=True)], spacing=1))
        if r.get("descricao"):
            linhas.append(ft.Column([ft.Text("Descrição do report", size=11, color=TEXT_MUTED),
                                     ft.Text(r["descricao"], size=13, color=TEXT_MAIN, selectable=True)], spacing=1))
        links = _links_do_detalhe(item)
        if links:
            linhas.append(ft.Text("Provas", size=11, color=TEXT_MUTED))
            for l in links:
                linhas.append(ft.Row([
                    ft.Container(content=ft.Text(l, size=13, color=COLOR_BRAND, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS,
                                                 style=ft.TextStyle(decoration=ft.TextDecoration.UNDERLINE)),
                                 on_click=lambda e, u=l: abrir_link(ar.url_abrivel(u)), ink=True, expand=True,
                                 tooltip="Abrir no navegador"),
                    ft.IconButton(ft.Icons.CONTENT_COPY_ROUNDED, icon_size=16, width=32, height=32, tooltip="Copiar o link",
                                  on_click=lambda e, u=l: copiar(u))], spacing=4))
        elif r.get("provas"):
            linhas.append(ft.Column([ft.Text("Provas", size=11, color=TEXT_MUTED),
                                     ft.Text(r["provas"], size=13, color=TEXT_MAIN, selectable=True)], spacing=1))
        if r.get("corpo"):
            linhas.append(ft.ExpansionTile(
                title=ft.Text("Texto completo da página do report", size=12, color=TEXT_MUTED),
                controls=[ft.Container(content=ft.Text(r["corpo"], size=11, color=TEXT_MUTED, selectable=True,
                                                       font_family="Consolas"), padding=ft.padding.only(left=8, right=8, bottom=8))],
                tile_padding=0, collapsed_icon_color=TEXT_MUTED, icon_color=TEXT_MUTED))

        def _fechar(e=None):
            dlg.open = False
            page.update()

        def _fechar_atual():
            dlg.open = False

        dlg = ft.AlertDialog(
            modal=False, bgcolor=BG_SURFACE, shape=ft.RoundedRectangleBorder(radius=14),
            title=ft.Text("Report salvo", size=13, color=TEXT_MUTED),
            content=ft.Column(linhas, spacing=12, tight=True, width=620, scroll=ft.ScrollMode.AUTO),
            actions=[ft.TextButton("Abrir na GC", icon=ft.Icons.OPEN_IN_NEW_ROUNDED, on_click=lambda e: abrir_report(item["id"])),
                     ft.TextButton("Copiar link", icon=ft.Icons.LINK_ROUNDED, on_click=lambda e: copiar_url(item["id"])),
                     ft.TextButton("Fechar", on_click=_fechar)])
        page.open(dlg)
        return dlg

    def atualizar(*_, sem_update=False):
        estado["itens"] = carregar_dados()
        renderizar(sem_update=sem_update)

    controle = ft.Container(
        key="reports-salvos",
        content=ft.Column([
            ft.Row([titulo, resumo], alignment=ft.MainAxisAlignment.SPACE_BETWEEN, vertical_alignment=ft.CrossAxisAlignment.END),
            ft.Row([busca, ft.Row(periodo_row, spacing=6)], spacing=12, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            chips_grupo_row,
            lista,
            ft.Row([mais], alignment=ft.MainAxisAlignment.CENTER),
        ], spacing=12),
        bgcolor=BG_SURFACE, padding=22, border_radius=14)
    return SimpleNamespace(controle=controle, atualizar=atualizar, renderizar=renderizar, abrir_detalhe=abrir_detalhe,
                           definir_grupo=definir_grupo, contagem=lambda: contagem_por_grupo(estado["itens"]),
                           lista=lista, busca=busca, estado=estado, resumo=resumo, chips=chips, mais=mais)
