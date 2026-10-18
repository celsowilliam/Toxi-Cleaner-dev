"""Painel "Análise" do Limpar Toxi (um por report), em passos numerados:

1 Resumo do report · 2 Jogadores (um cartão por jogador) · 3 Prova (escolha exclusiva) ·
4 Observação interna · 5 Resultado e Comentário da Staff · 6 Revisar e simular envio.

Só monta controles e calcula textos (via analise_report). NÃO envia nada à plataforma: o botão final só
chama `ao_simular(payload)`, que na primeira versão abre a tela de confirmação em modo simulação.
"""
from types import SimpleNamespace

import flet as ft

from app.tema import COLOR_ACCENT
from modulos.toxi import analise_report as ar
from modulos.toxi.toxi_flet import (
    BG_BASE, BG_CARD, BG_INPUT, BORDER_COLOR, BORDER_HOVER, COLOR_DANGER, COLOR_WARN, TEXT_MAIN, TEXT_MUTED,
)

ACOES = [("nada", "Nada"), ("alerta", "Alerta"), ("1", "C1"), ("2", "C2"), ("3", "C3"), ("4", "C4"), ("5", "C5"), ("ban", "Ban")]
OPCOES_RESULTADO = ["Inválido", "Insuficiente", "Alerta", "Cartão 1", "Cartão 2", "Cartão 3", "Banido"]
PROVA_REPORT = "report"
PROVA_NOVA = "nova"


def _acao_de(valor):
    return int(valor) if str(valor).isdigit() else valor


def _segmentado(opcoes, selecionado, ao_mudar):
    return ft.SegmentedButton(
        segments=[ft.Segment(value=v, label=ft.Text(t, size=13)) for v, t in opcoes],
        selected={selecionado}, allow_multiple_selection=False, allow_empty_selection=False,
        show_selected_icon=False, on_change=ao_mudar,
        style=ft.ButtonStyle(side=ft.BorderSide(1, BORDER_HOVER), shape=ft.RoundedRectangleBorder(radius=8)),
    )


def _selecionado(e):
    sel = list(getattr(e.control, "selected", None) or [])
    return sel[0] if sel else None


def _passo(numero, titulo, filhos, dica=None):
    """Cartão de um passo: número em destaque, título legível e o conteúdo logo abaixo."""
    cabeca = [
        ft.Container(content=ft.Text(str(numero), size=13, weight=ft.FontWeight.BOLD, color=BG_BASE),
                     width=26, height=26, border_radius=13, bgcolor=COLOR_ACCENT, alignment=ft.alignment.center),
        ft.Text(titulo, size=16, weight=ft.FontWeight.BOLD, color=TEXT_MAIN),
    ]
    if dica:
        cabeca.append(ft.Text(dica, size=12, color=TEXT_MUTED))
    return ft.Container(
        content=ft.Column([ft.Row(cabeca, spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER)] + filhos, spacing=14),
        bgcolor=BG_CARD, border_radius=14, padding=ft.padding.symmetric(horizontal=20, vertical=18),
    )


def _dado(rotulo, valor):
    return ft.Column([
        ft.Text(rotulo, size=11, color=TEXT_MUTED),
        ft.Text(str(valor) if valor else "—", size=14, color=TEXT_MAIN, selectable=True),
    ], spacing=2)


def construir_painel(report_id, dados, nome_admin, estilo_campo, ao_simular, aviso_dia="", copiar=None, abrir=None):
    """`dados` = extrair_dados_report(...). `nome_admin()` devolve o nome atual (primeiro nome do staff).
    `copiar(link)` e `abrir(url)` são dos botões dos links de prova (a página real faz a cópia e abre o navegador)."""
    copiar = copiar or (lambda texto: None)
    abrir = abrir or (lambda url: None)
    jogadores = []  # {"id","nick","acao","seg","rep","cartao"}
    cartoes_jogadores = ft.Column(spacing=10)
    msg = ft.Text("", size=13, color=COLOR_DANGER)
    links_report = ar.extrair_links(dados.get("provas", ""))
    prova = {"modo": PROVA_REPORT if links_report else PROVA_NOVA}
    comentario_modo = {"modo": ar.MODO_DETALHADO}

    # Observação e Comentário da Staff usam o MESMO estilo: caixa de texto simples, sem rótulo flutuante.
    estilo_texto = dict(estilo_campo, multiline=True, min_lines=3, max_lines=6)
    tf_obs = ft.TextField(**estilo_texto)
    tf_comentario = ft.TextField(**estilo_texto)
    dd_resultado = ft.Dropdown(options=[ft.dropdown.Option(o) for o in OPCOES_RESULTADO], width=240, **estilo_campo)
    tf_extra = ft.TextField(hint_text="ID do jogador", width=200, **estilo_campo)
    tf_nova_prova = ft.TextField(hint_text="Cole o link da nova prova", **estilo_campo)

    def _atualizar(*controles):
        for c in controles:
            try:
                c.update()
            except Exception:
                pass  # controle ainda fora da página (montagem/testes)

    def _pares():
        return [(j["id"], _acao_de(j["acao"])) for j in jogadores]

    # ---- passo 2: jogadores ----
    def recalcular(*_):
        for j in jogadores:
            nivel = _acao_de(j["acao"])
            j["rep"].visible = isinstance(nivel, int)
            if isinstance(nivel, int) and not j["rep"].data:  # -REP automático até o admin editar
                j["rep"].value = str(ar.rep_automatico(nivel))
            j["cartao"].border = ft.border.all(1, COLOR_ACCENT if nivel not in ("nada",) else BORDER_COLOR)
        sugerido = ar.resultado_sugerido([a for _, a in _pares()])
        if sugerido:
            dd_resultado.value = sugerido
        try:
            tf_comentario.value = ar.gerar_comentario(nome_admin() or "", _pares(), comentario_modo["modo"])
        except ValueError:
            tf_comentario.value = ""
        msg.value = ""
        _atualizar(cartoes_jogadores, dd_resultado, tf_comentario, msg)

    def definir_acao(jid, valor):
        j = next(x for x in jogadores if x["id"] == str(jid))
        j["acao"] = str(valor)
        j["seg"].selected = {str(valor)}
        recalcular()

    def adicionar(jid, nick=""):
        jid = str(jid).strip()
        if not jid or any(j["id"] == jid for j in jogadores):
            return False
        rep = ft.TextField(label="-REP %", value="", width=100, visible=False, data=False, **estilo_campo)
        rep.on_change = lambda e, r=rep: setattr(r, "data", True)  # editado à mão: não sobrescrever
        item = {"id": jid, "nick": nick, "acao": "nada", "rep": rep}

        def _mudou(e, it=item):
            v = _selecionado(e)
            if v is not None:
                it["acao"] = v
                recalcular()

        item["seg"] = _segmentado(ACOES, "nada", _mudou)
        item["cartao"] = ft.Container(
            content=ft.Column([
                ft.Row([ft.Text(jid, size=15, weight=ft.FontWeight.BOLD, color=TEXT_MAIN, selectable=True),
                        ft.Text(nick, size=13, color=TEXT_MUTED, expand=True), rep],
                       spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                item["seg"],
            ], spacing=10),
            bgcolor=BG_INPUT, border_radius=12, padding=ft.padding.symmetric(horizontal=16, vertical=12),
            border=ft.border.all(1, BORDER_COLOR),
        )
        jogadores.append(item)
        cartoes_jogadores.controls.append(item["cartao"])
        return True

    def ao_adicionar_extra(e):
        if adicionar(tf_extra.value):
            tf_extra.value = ""
            recalcular()

    for j in dados.get("jogadores", []):
        adicionar(j["id"], j.get("nick", ""))

    # ---- passo 3: prova (exposta e exclusiva) ----
    def _botoes_link(link_fn, habilitado_fn=lambda: True):
        return ft.Row([
            ft.TextButton("Copiar", icon=ft.Icons.CONTENT_COPY_ROUNDED, tooltip="Copia o link",
                          on_click=lambda e: link_fn() and copiar(link_fn())),
            ft.TextButton("Abrir", icon=ft.Icons.OPEN_IN_NEW_ROUNDED, tooltip="Abre no navegador padrão",
                          on_click=lambda e: link_fn() and abrir(ar.url_abrivel(link_fn()))),
        ], spacing=0)

    def _link_clicavel(link):
        return ft.Container(
            content=ft.Text(link, size=13, color=COLOR_ACCENT, selectable=False, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS,
                            style=ft.TextStyle(decoration=ft.TextDecoration.UNDERLINE)),
            on_click=lambda e, l=link: abrir(ar.url_abrivel(l)), ink=True, tooltip="Abrir no navegador", expand=True)

    linhas_report = [ft.Row([_link_clicavel(l), _botoes_link(lambda l=l: l)], spacing=4) for l in links_report] or \
        [ft.Text("O report não trouxe prova.", size=13, color=TEXT_MUTED)]
    card_report = ft.Container(
        content=ft.Column([ft.Text("Prova do report", size=14, weight=ft.FontWeight.BOLD, color=TEXT_MAIN)] + linhas_report, spacing=6),
        expand=1, padding=14, border_radius=12, bgcolor=BG_INPUT,
        on_click=lambda e: definir_prova(PROVA_REPORT))
    card_nova = ft.Container(
        content=ft.Column([
            ft.Text("Nova prova", size=14, weight=ft.FontWeight.BOLD, color=TEXT_MAIN), tf_nova_prova,
            _botoes_link(lambda: (tf_nova_prova.value or "").strip()),
        ], spacing=6),
        expand=1, padding=14, border_radius=12, bgcolor=BG_INPUT, on_click=lambda e: definir_prova(PROVA_NOVA))

    def _marcar_prova():
        for card, chave in ((card_report, PROVA_REPORT), (card_nova, PROVA_NOVA)):
            sel = prova["modo"] == chave
            card.border = ft.border.all(2 if sel else 1, COLOR_ACCENT if sel else BORDER_COLOR)

    def recalcular_obs(*_):
        try:
            if prova["modo"] == PROVA_REPORT:
                tf_obs.value = ar.montar_observacao(dados.get("provas", ""), dados.get("descricao", ""),
                                                    dados.get("perfil_reportante", ""), ar.OBS_PROVA_REPORT)
            else:
                tf_obs.value = ar.montar_observacao(dados.get("provas", ""), dados.get("descricao", ""),
                                                    dados.get("perfil_reportante", ""), ar.OBS_PROVA_OUTRA, tf_nova_prova.value)
        except ValueError:
            pass  # nova prova ainda sem link: mantém o texto atual
        _marcar_prova()
        _atualizar(tf_obs, card_report, card_nova)

    def definir_prova(modo):
        prova["modo"] = modo
        recalcular_obs()

    tf_nova_prova.on_change = recalcular_obs
    tf_nova_prova.on_focus = lambda e: definir_prova(PROVA_NOVA) if prova["modo"] != PROVA_NOVA else None

    # ---- passo 5: resultado e comentário ----
    def definir_modo_comentario(modo):
        comentario_modo["modo"] = modo
        seg_modo.selected = {modo}
        recalcular()

    def _mudou_modo(e):
        v = _selecionado(e)
        if v:
            definir_modo_comentario(v)

    seg_modo = _segmentado([(ar.MODO_DETALHADO, "Detalhado"), (ar.MODO_COMPACTO, "Compacto")], ar.MODO_DETALHADO, _mudou_modo)

    # ---- passo 6: ação final ----
    def payload():
        reps = {}
        for j in jogadores:
            nivel = _acao_de(j["acao"])
            reps[j["id"]] = int(j["rep"].value) if isinstance(nivel, int) and str(j["rep"].value).isdigit() else None
        return {
            "report_id": report_id, "nome": (nome_admin() or "").strip(), "motivo": dados.get("tipo_report", ""),
            "partida": dados.get("id_partida", ""),
            "jogadores": [{"id": j["id"], "acao": _acao_de(j["acao"]), "rep": reps[j["id"]]} for j in jogadores],
            "prova": prova["modo"], "nova_prova": (tf_nova_prova.value or "").strip(),
            "observacao": tf_obs.value or "", "resultado": dd_resultado.value,
            "comentario": tf_comentario.value or "",
        }

    def simular(e):
        p = payload()
        erros = ar.validar_envio(p["nome"], p["comentario"], report_id, [(j["id"], j["acao"]) for j in p["jogadores"]])
        if not p["resultado"]:
            erros.append("Escolha o resultado da análise")
        if any(isinstance(j["acao"], int) and not j["rep"] for j in p["jogadores"]):
            erros.append("Informe o -REP de cada jogador punido")
        if p["prova"] == PROVA_NOVA and not p["nova_prova"]:
            erros.append("Informe o link da nova prova ou escolha a prova do report")
        if erros:
            msg.value = " · ".join(erros)
            _atualizar(msg)
            return
        msg.value = ""
        ao_simular(p)

    recalcular_obs()
    recalcular()

    resumo = ft.Column([
        ft.Row([_dado("Tipo de report", dados.get("tipo_report")), _dado("Modo de jogo", dados.get("modo_jogo")),
                _dado("Partida", dados.get("id_partida")), _dado("Reportante", dados.get("perfil_reportante")),
                _dado("Email do reportante", dados.get("email_reportante"))], wrap=True, spacing=28, run_spacing=10),
        ft.Container(content=ft.Text(dados.get("descricao") or "Sem descrição.", size=13, color=TEXT_MAIN, selectable=True),
                     bgcolor=BG_INPUT, border_radius=10, padding=ft.padding.symmetric(horizontal=14, vertical=10)),
    ], spacing=12)

    controle = ft.Column([
        ft.Container(visible=bool(aviso_dia), content=ft.Text(aviso_dia, size=13, color=COLOR_WARN),
                     bgcolor=BG_CARD, border_radius=12, padding=ft.padding.symmetric(horizontal=16, vertical=10)),
        _passo(1, "Resumo do report", [resumo]),
        _passo(2, "Jogadores", [
            cartoes_jogadores,
            ft.Row([tf_extra, ft.OutlinedButton("Adicionar jogador", icon=ft.Icons.PERSON_ADD_ROUNDED, on_click=ao_adicionar_extra,
                                                tooltip="Infrator que não estava no report")], spacing=10),
        ], dica="escolha a ação de cada um"),
        _passo(3, "Prova", [ft.Row([card_report, card_nova], spacing=12, vertical_alignment=ft.CrossAxisAlignment.START)],
               dica="use só uma"),
        _passo(4, "Observação interna", [tf_obs]),
        _passo(5, "Resultado e Comentário da Staff", [
            dd_resultado,
            ft.Row([ft.Text("Comentário", size=13, color=TEXT_MUTED), seg_modo], spacing=12, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            tf_comentario, msg,
        ]),
        ft.FilledButton("Revisar e simular envio", icon=ft.Icons.FACT_CHECK_ROUNDED, on_click=simular, height=50,
                        bgcolor=COLOR_ACCENT, color=BG_BASE,
                        tooltip="Modo simulação: mostra o que seria enviado. Nada é enviado à plataforma."),
    ], spacing=16)
    return SimpleNamespace(controle=controle, payload=payload, simular=simular, adicionar=adicionar,
                           dd_resultado=dd_resultado, tf_comentario=tf_comentario, tf_obs=tf_obs,
                           tf_nova_prova=tf_nova_prova, jogadores=jogadores, msg=msg, recalcular=recalcular,
                           definir_acao=definir_acao, definir_prova=definir_prova, prova=prova,
                           definir_modo_comentario=definir_modo_comentario, card_report=card_report, card_nova=card_nova)
