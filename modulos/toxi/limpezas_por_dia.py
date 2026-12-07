"""Histórico GC > "Limpezas por dia": um botão por dia reportado; clicar abre os reports daquele dia na mesma forma da
lista "Reports da sessão" do Limpar Toxi (filtros, cor e texto do status, motivo embaixo).

Só lê o que o robô já guardou (os itens de `reports_salvos`). `status_do_item`, `dias` e `do_dia` são puras.
"""
from datetime import datetime

import flet as ft

from modulos.toxi.reports_salvos import principal_de
from modulos.toxi.resumo import categoria_do_status
from modulos.toxi.toxi_flet import (
    BG_CARD, BG_INPUT, BG_SURFACE, BORDER_COLOR, COLOR_DANGER, COLOR_SMURF, COLOR_SUCCESS, COLOR_WARN, TEXT_MAIN, TEXT_MUTED,
)

DIAS_VISIVEIS = 14
CATEGORIAS = [("todos", "Todos"), ("valido", "Válidos"), ("hack", "Hack"), ("smurf", "Smurf"), ("hacksmurf", "Hack/Smurf"),
              ("invalido", "Outros inválidos"), ("revisao", "Revisão"), ("erro", "Erros")]
CORES_CATEGORIA = {"valido": COLOR_SUCCESS, "invalido": "#f0a0a0", "hack": COLOR_DANGER, "smurf": COLOR_SMURF,
                   "hacksmurf": COLOR_DANGER, "revisao": COLOR_WARN, "erro": COLOR_DANGER}


def _data(texto):
    try:
        return datetime.strptime(str(texto or "")[:10], "%d/%m/%Y").date()
    except ValueError:
        return None


def status_do_item(item):
    """(texto do status, motivo da linha de baixo) como o card da sessão mostra."""
    grupo = item.get("grupo")
    resultado = str(item.get("resultado") or "")
    motivo = str(item.get("motivo") or "")
    if grupo == "aprovados":
        return "válido ✅", motivo
    if grupo == "hack":
        return ("Inválido - Hack/Smurf ❌" if "smurf" in resultado.lower() else "Inválido - Hack ❌"), motivo
    if grupo == "smurf":
        return "Inválido - Smurf ❌", motivo
    if grupo == "revisao":
        return "Revisão Manual ⚠️", motivo
    if "erro de leitura" in resultado.lower():
        return "Erro de leitura", motivo
    if "cancelad" in resultado.lower():
        return "Cancelado 🛑", motivo
    original = principal_de(item) or str(item.get("duplicado_de") or "")
    detalhe = f"Duplicado do #{original}" if original else resultado
    return "inválido ❌", " · ".join(x for x in (detalhe, motivo) if x)


def dias(itens, limite=DIAS_VISIVEIS):
    """[(data 'dd/mm/aaaa', quantidade)] dos dias reportados, do mais recente para o mais antigo."""
    contagem = {}
    for item in itens:
        d = _data(item.get("data_report"))
        if d:
            contagem[d] = contagem.get(d, 0) + 1
    return [(d.strftime("%d/%m/%Y"), n) for d, n in sorted(contagem.items(), reverse=True)[:limite]]


def do_dia(itens, data):
    """Reports do dia reportado, na ordem em que foram limpos (número do report)."""
    escolhidos = [i for i in itens if str(i.get("data_report") or "")[:10] == data]
    return sorted(escolhidos, key=lambda i: int(i["id"]) if str(i.get("id", "")).isdigit() else 0)


def construir(page, carregar_itens, abrir_report=None, abrir_detalhe=None):
    """`carregar_itens()` devolve os itens já lidos pelo Histórico; clicar num report abre o report na GC."""
    abrir_report = abrir_report or (lambda rid: None)
    linha_dias = ft.Row(spacing=8, wrap=True)
    vazio = ft.Text("Nenhuma limpeza salva ainda.", size=13, color=TEXT_MUTED)

    def _card(item):
        status, motivo = status_do_item(item)
        cat = categoria_do_status(status)
        cor = CORES_CATEGORIA.get(cat, COLOR_WARN)
        linhas = [ft.Row([ft.Text(f"#{item['id']}", size=14, weight=ft.FontWeight.BOLD, color=TEXT_MAIN),
                          ft.Text(status, size=13, weight=ft.FontWeight.W_600, color=cor)], spacing=10)]
        if motivo:
            linhas.append(ft.Text(motivo, size=12, color=TEXT_MUTED, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS))
        acoes = ([] if item.get("nuvem") else [ft.IconButton(ft.Icons.INFO_OUTLINE_ROUNDED, icon_size=18, width=34, height=34, icon_color=TEXT_MUTED,
                                tooltip="Ver o que foi salvo deste report",
                                on_click=lambda e, it=item: abrir_detalhe(it))] if abrir_detalhe else [])
        if item.get("nuvem") and item.get("staff"):
            linhas.append(ft.Text(f"Limpo por {item['staff']}", size=11, color=TEXT_MUTED))
        return ft.Container(
            content=ft.Row([ft.Container(width=8, height=8, border_radius=4, bgcolor=cor),
                            ft.Column(linhas, spacing=2, expand=True), *acoes],
                           spacing=12, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            bgcolor=BG_CARD, border_radius=10, padding=ft.padding.symmetric(horizontal=14, vertical=10), ink=True,
            on_click=lambda e, rid=item["id"]: abrir_report(rid), tooltip="Abrir este report na GC")

    def abrir_dia(data):
        itens = do_dia(carregar_itens(), data)
        por_cat = {}
        for item in itens:
            por_cat.setdefault(categoria_do_status(status_do_item(item)[0]), []).append(item)
        filtro = {"atual": "todos"}
        lista = ft.ListView(spacing=8, height=520)
        chips = {}

        def _pintar():
            for chave, (cont, texto) in chips.items():
                cont.bgcolor = BG_INPUT if chave == filtro["atual"] else None
                texto.color = TEXT_MAIN if chave == filtro["atual"] else TEXT_MUTED
            mostrar = itens if filtro["atual"] == "todos" else por_cat.get(filtro["atual"], [])
            lista.controls = [_card(i) for i in mostrar] or [ft.Text("Nenhum report nesta categoria.", size=13, color=TEXT_MUTED)]

        def _filtrar(chave):
            filtro["atual"] = chave
            _pintar()
            page.update()

        for chave, rotulo in CATEGORIAS:
            n = len(itens) if chave == "todos" else len(por_cat.get(chave, []))
            if chave == "erro" and not n:
                continue
            texto = ft.Text(f"{rotulo}  {n}", size=12)
            chips[chave] = (ft.Container(content=texto, padding=ft.padding.symmetric(horizontal=12, vertical=6),
                                         border_radius=8, ink=True, on_click=lambda e, k=chave: _filtrar(k)), texto)
        _pintar()
        dlg = ft.AlertDialog(
            title=ft.Text(f"Reports do dia {data}", size=16, weight=ft.FontWeight.BOLD),
            content=ft.Column([ft.Row([c for c, _ in chips.values()], spacing=4, wrap=True), lista],
                              spacing=12, width=460, tight=True),
            actions=[ft.TextButton("Fechar", on_click=lambda e: page.close(dlg))],
            bgcolor=BG_SURFACE, shape=ft.RoundedRectangleBorder(radius=12))
        page.open(dlg)
        return dlg

    def renderizar():
        lista_dias = dias(carregar_itens())
        linha_dias.controls = [
            ft.Container(content=ft.Text(f"{data[:5]}  ·  {n}", size=13, weight=ft.FontWeight.W_600, color=TEXT_MAIN),
                         padding=ft.padding.symmetric(horizontal=14, vertical=8), border_radius=999, bgcolor=BG_INPUT,
                         border=ft.border.all(1, BORDER_COLOR), ink=True, tooltip=f"Ver os {n} reports do dia {data}",
                         on_click=lambda e, d=data: abrir_dia(d))
            for data, n in lista_dias]
        vazio.visible = not lista_dias

    controle = ft.Container(
        content=ft.Column([
            ft.Text("Limpezas por dia", size=15, weight=ft.FontWeight.BOLD, color=TEXT_MAIN),
            ft.Text("Clique no dia reportado para ver os reports dele, como na lista da sessão.", size=12, color=TEXT_MUTED),
            linha_dias, vazio,
        ], spacing=10),
        bgcolor=BG_SURFACE, padding=22, border_radius=14)
    return type("LimpezasPorDia", (), {"controle": controle, "renderizar": staticmethod(renderizar),
                                       "abrir_dia": staticmethod(abrir_dia), "linha_dias": linha_dias})()
