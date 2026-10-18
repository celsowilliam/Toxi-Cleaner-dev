"""Painel "Análise" do Limpar Toxi (um por report), em três áreas: TOPO fixo (id, tipo, contador), CORPO que rola
(Report · Resultado e Comentário da Staff, que atualizam ao vivo · Jogadores, um cartão recolhível por jogador que
começa "Pendente") e RODAPÉ fixo (motivo do bloqueio, erros e o botão "Revisar e simular envio", só com TODOS os
jogadores julgados). `controle` junta as três áreas (compatibilidade); a tela usa `topo`, `corpo` e `rodape`.

Só monta controles e calcula textos (via analise_report). NÃO envia nada à plataforma: o botão final só
chama `ao_simular(payload)`, que na primeira versão abre a tela de confirmação em modo simulação.
"""
from types import SimpleNamespace

import flet as ft

from app.tema import BTN_OFF_BG, BTN_OFF_FG, COLOR_ACCENT, DANGER_BG, WARN_BG
from modulos.toxi import analise_report as ar
from modulos.toxi import antecedentes as ant
from modulos.toxi.toxi_flet import (
    BG_BASE, BG_CARD, BG_INPUT, BORDER_COLOR, BORDER_HOVER, COLOR_DANGER, COLOR_SUCCESS, COLOR_WARN, TEXT_MAIN,
    TEXT_MUTED,
)

ACOES = [("nada", "Nada"), ("alerta", "Alerta"), ("1", "C1"), ("2", "C2"), ("3", "C3"), ("4", "C4"), ("5", "C5"), ("ban", "Ban")]
OPCOES_RESULTADO = ["Inválido", "Insuficiente", "Alerta", "Cartão 1", "Cartão 2", "Cartão 3", "Banido"]
PROVA_REPORT = "report"
PROVA_NOVA = "nova"


def _acao_de(valor):
    return int(valor) if str(valor).isdigit() else valor


def _selo_acao(acao):
    """Texto curto da decisão para a linha fina do cartão."""
    if acao is None:
        return "Sem decisão"
    if acao == "nada":
        return "Nada"
    if acao == "alerta":
        return "Alerta"
    if acao == "ban":
        return "Ban"
    return f"C{acao}"


def _segmentado(opcoes, selecionado, ao_mudar):
    """`selecionado=None` = nada escolhido ainda (o jogador começa pendente)."""
    return ft.SegmentedButton(
        segments=[ft.Segment(value=v, label=ft.Text(t, size=13)) for v, t in opcoes],
        selected=set() if selecionado is None else {selecionado},
        allow_multiple_selection=False, allow_empty_selection=selecionado is None,
        show_selected_icon=False, on_change=ao_mudar,
        style=ft.ButtonStyle(side=ft.BorderSide(1, BORDER_HOVER), shape=ft.RoundedRectangleBorder(radius=8)),
    )


def _selecionado(e):
    sel = list(getattr(e.control, "selected", None) or [])
    return sel[0] if sel else None


def _bloco(titulo, filhos, direita=None):
    """Bloco do painel: título de 12 px em maiúsculas (muted) e o conteúdo logo abaixo, sem cartão nem número."""
    cabeca = [ft.Text(titulo.upper(), size=12, weight=ft.FontWeight.BOLD, color=TEXT_MUTED,
                      style=ft.TextStyle(letter_spacing=1.2))]
    if direita is not None:
        cabeca.append(direita)
    return ft.Column([ft.Row(cabeca, alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                             vertical_alignment=ft.CrossAxisAlignment.CENTER)] + filhos, spacing=8)


def _chip_neutro(texto):
    return ft.Container(content=ft.Text(str(texto), size=12, weight=ft.FontWeight.BOLD, color=TEXT_MAIN),
                        bgcolor=BG_INPUT, border_radius=999, padding=ft.padding.symmetric(horizontal=10, vertical=3))


def _dado(rotulo, valor):
    return ft.Column([
        ft.Text(rotulo, size=12, color=TEXT_MUTED),
        ft.Text(str(valor) if valor else "—", size=14, color=TEXT_MAIN, selectable=True),
    ], spacing=2)


def construir_painel(report_id, dados, nome_admin, estilo_campo, ao_simular, aviso_dia="", copiar=None, abrir=None,
                     consultar=None, hoje=None, abrir_report=None, copiar_url=None):
    """`dados` = extrair_dados_report(...). `nome_admin()` devolve o nome atual (primeiro nome do staff).
    `copiar(link)` e `abrir(url)` são dos botões dos links de prova (a página real faz a cópia e abre o navegador).
    `consultar(jid, entregar)` lê nick e antecedentes em segundo plano (antecedentes.LeitorAntecedentes).
    `abrir_report()` abre o report na GC e `copiar_url()` copia o link dele (botões de ícone no topo)."""
    copiar = copiar or (lambda texto: None)
    abrir = abrir or (lambda url: None)
    abrir_report = abrir_report or (lambda: None)
    copiar_url = copiar_url or (lambda: None)
    jogadores = []  # um por jogador: ver `adicionar`
    cartoes_jogadores = ft.Column(spacing=10)
    msg = ft.Text("", size=13, color=COLOR_DANGER, selectable=True)
    faixa_erro = ft.Container(
        content=ft.Row([ft.Icon(ft.Icons.ERROR_OUTLINE_ROUNDED, size=18, color=COLOR_DANGER), msg], spacing=8,
                       vertical_alignment=ft.CrossAxisAlignment.START),
        visible=False, bgcolor=DANGER_BG, border=ft.border.only(left=ft.BorderSide(4, COLOR_DANGER)), border_radius=8,
        padding=ft.padding.symmetric(horizontal=12, vertical=8))
    links_report = ar.extrair_links(dados.get("provas", ""))
    comentario_modo = {"modo": ar.MODO_DETALHADO}

    # Observação e Comentário da Staff usam o MESMO estilo: caixa de texto simples, sem rótulo flutuante.
    estilo_texto = dict(estilo_campo, multiline=True, min_lines=3, max_lines=6)
    tf_comentario = ft.TextField(**dict(estilo_texto, hint_text="Preenchido automaticamente quando você julgar os jogadores"))
    dd_resultado = ft.Dropdown(options=[ft.dropdown.Option(o) for o in OPCOES_RESULTADO], width=200, **estilo_campo)
    chip_sugerido = ft.Container(content=ft.Text("", size=12, color=TEXT_MUTED), bgcolor=BG_INPUT, border_radius=999,
                                 padding=ft.padding.symmetric(horizontal=10, vertical=3), visible=False,
                                 tooltip="Resultado sugerido pelas decisões; você pode trocar")
    aviso_nivel = ft.Container(
        content=ft.Row([ft.Icon(ft.Icons.WARNING_AMBER_ROUNDED, size=16, color=COLOR_WARN),
                        ft.Text("Cartão 3 no dropdown: o comentário precisa citar C4/C5", size=12, color=COLOR_WARN)], spacing=6),
        bgcolor=WARN_BG, border_radius=8, padding=ft.padding.symmetric(horizontal=10, vertical=6), visible=False)
    tf_extra = ft.TextField(hint_text="ID do jogador", width=160, **estilo_campo)

    def _atualizar(*controles):
        for c in controles:
            try:
                c.update()
            except Exception:
                pass  # controle ainda fora da página (montagem/testes)

    def _definir_msg(texto):
        msg.value = texto
        faixa_erro.visible = bool(texto)
        _atualizar(msg, faixa_erro)

    def _pares():
        return [(j["id"], _acao_de(j["acao"])) for j in jogadores if j["acao"] is not None]

    def _botoes_link(link_fn):
        return ft.Row([
            ft.TextButton("Copiar", icon=ft.Icons.CONTENT_COPY_ROUNDED, tooltip="Copia o link",
                          on_click=lambda e: link_fn() and copiar(link_fn())),
            ft.TextButton("Abrir", icon=ft.Icons.OPEN_IN_NEW_ROUNDED, tooltip="Abre no navegador padrão",
                          on_click=lambda e: link_fn() and abrir(ar.url_abrivel(link_fn()))),
        ], spacing=0)

    def _link_clicavel(link):
        return ft.Container(
            content=ft.Text(link, size=13, color=COLOR_ACCENT, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS,
                            style=ft.TextStyle(decoration=ft.TextDecoration.UNDERLINE)),
            on_click=lambda e, l=link: abrir(ar.url_abrivel(l)), ink=True, tooltip="Abrir no navegador", expand=True)

    # ---- observação e prova de UM jogador ----
    def _obs_do_jogador(j):
        if j["prova"] == PROVA_REPORT:
            return ar.montar_observacao(dados.get("provas", ""), dados.get("descricao", ""),
                                        dados.get("perfil_reportante", ""), ar.OBS_PROVA_REPORT)
        return ar.montar_observacao(dados.get("provas", ""), dados.get("descricao", ""),
                                    dados.get("perfil_reportante", ""), ar.OBS_PROVA_OUTRA, j["tf_nova"].value)

    def _marcar_prova(j):
        for card, chave in ((j["card_report"], PROVA_REPORT), (j["card_nova"], PROVA_NOVA)):
            sel = j["prova"] == chave
            card.border = ft.border.all(2 if sel else 1, COLOR_ACCENT if sel else BORDER_COLOR)

    def recalcular_obs(j):
        try:
            j["tf_obs"].value = _obs_do_jogador(j)
        except ValueError:
            pass  # nova prova ainda sem link: mantém o texto atual
        _marcar_prova(j)
        _atualizar(j["tf_obs"], j["card_report"], j["card_nova"])

    def definir_prova(jid, modo):
        j = _jogador(jid)
        j["prova"] = modo
        recalcular_obs(j)

    def _jogador(jid):
        return next(x for x in jogadores if x["id"] == str(jid))

    def usar_nas_demais(jid):
        """Copia prova escolhida, link da nova prova e observação deste jogador para os outros com ação."""
        origem = _jogador(jid)
        for j in jogadores:
            if j is origem or j["acao"] in (None, "nada"):
                continue
            j["prova"] = origem["prova"]
            j["tf_nova"].value = origem["tf_nova"].value
            j["tf_obs"].value = origem["tf_obs"].value
            _marcar_prova(j)
            _atualizar(j["tf_obs"], j["tf_nova"], j["card_report"], j["card_nova"])

    # ---- passo 3: jogadores (pendente x julgado) ----
    def _faltas(j):
        """O que ainda falta para o jogador estar julgado (vazio = julgado)."""
        if j["acao"] is None:
            return [f"Escolha a ação do jogador {j['id']}"]
        if j["acao"] == "nada":
            return []
        faltas = []
        if isinstance(_acao_de(j["acao"]), int) and not str(j["rep"].value or "").strip():
            faltas.append(f"Informe o -REP do jogador {j['id']}")
        if j["prova"] == PROVA_NOVA and not (j["tf_nova"].value or "").strip():
            faltas.append(f"Informe o link da nova prova do jogador {j['id']} ou use a prova do report")
        if not (j["tf_obs"].value or "").strip():
            faltas.append(f"Informe a observação do jogador {j['id']}")
        return faltas

    def _julgado(j):
        return not _faltas(j)

    def _estado_do_jogador(j):
        """Linha fina do cartão: selo da decisão, pendente x julgado e borda."""
        julgado = _julgado(j)
        j["selo"].value = _selo_acao(j["acao"])
        j["selo"].color = TEXT_MAIN if j["acao"] is not None else TEXT_MUTED
        j["chip"].content.value = "Julgado" if julgado else "Pendente"
        j["chip"].bgcolor = COLOR_SUCCESS if julgado else COLOR_WARN
        j["cartao"].border = ft.border.all(1, COLOR_SUCCESS if julgado else BORDER_COLOR)
        j["btn_concluir"].visible = j["acao"] is not None and julgado

    def _atualizar_contador():
        """Fonte única do "N de M julgados" (topo e bloco Jogadores), da barra, do motivo e do botão final."""
        total = len(jogadores)
        pendentes = [j for j in jogadores if not _julgado(j)]
        feitos = total - len(pendentes)
        completo = not pendentes and total > 0
        cor = COLOR_SUCCESS if completo else COLOR_WARN
        for t in (txt_contador, txt_contador_topo):
            t.value = f"{feitos} de {total} jogadores julgados"
            t.color = cor
        barra_prog.value = (feitos / total) if total else 0
        barra_prog.color = cor
        if completo:
            txt_faltam.value = "Todos os jogadores julgados" if total == 1 else f"Todos os {total} jogadores julgados"
            txt_faltam.color = COLOR_SUCCESS
            icone_motivo.name, icone_motivo.color = ft.Icons.CHECK_CIRCLE_ROUNDED, COLOR_SUCCESS
        else:
            ids = ", ".join(j["id"] for j in pendentes)
            txt_faltam.value = (f"Faltam {len(pendentes)} jogador{'es' if len(pendentes) > 1 else ''}: {ids}"
                                if pendentes else "Informe ao menos um jogador")
            txt_faltam.color = COLOR_WARN
            icone_motivo.name, icone_motivo.color = ft.Icons.RADIO_BUTTON_UNCHECKED_ROUNDED, COLOR_WARN
        btn_final.disabled = not completo
        btn_final.tooltip = ("Modo simulação: mostra o que seria enviado. Nada é enviado à plataforma." if completo
                             else "Julgue todos os jogadores para liberar")
        _atualizar(txt_contador, txt_contador_topo, barra_prog, txt_faltam, icone_motivo, btn_final)

    def ir_ao_primeiro_pendente(e=None):
        j = next((x for x in jogadores if not _julgado(x)), None)
        if j is not None:
            recolher(j["id"], False)

    def recolher(jid, recolhido=True):
        j = _jogador(jid)
        j["recolhido"] = bool(recolhido)
        j["corpo"].visible = not j["recolhido"]
        j["btn_recolher"].icon = ft.Icons.EXPAND_MORE_ROUNDED if j["recolhido"] else ft.Icons.EXPAND_LESS_ROUNDED
        j["btn_recolher"].tooltip = "Expandir jogador" if j["recolhido"] else "Recolher jogador"
        _atualizar(j["cartao"])

    def concluir_jogador(jid):
        """Recolhe o cartão de um jogador já julgado (dá para reabrir pela seta)."""
        if _julgado(_jogador(jid)):
            recolher(jid, True)

    def recalcular(*_):
        for j in jogadores:
            nivel = _acao_de(j["acao"]) if j["acao"] is not None else None
            com_acao = j["acao"] not in (None, "nada")
            j["detalhes"].visible = com_acao      # prova, observação e -REP só aparecem com ação
            j["rep"].visible = isinstance(nivel, int)
            if isinstance(nivel, int) and not j["rep"].data:  # -REP automático até o admin editar
                j["rep"].value = str(ar.rep_automatico(nivel))
            _estado_do_jogador(j)
        sugerido = ar.resultado_sugerido([a for _, a in _pares()])
        if sugerido:
            dd_resultado.value = sugerido
        try:
            tf_comentario.value = ar.gerar_comentario(nome_admin() or "", _pares(), comentario_modo["modo"]) if _pares() else ""
        except ValueError:
            tf_comentario.value = ""
        _definir_msg("")
        aviso_nivel.visible = any(isinstance(a, int) and a > 3 for _, a in _pares())
        _atualizar_sugestao()
        _atualizar(cartoes_jogadores, dd_resultado, tf_comentario, aviso_nivel)
        _atualizar_contador()

    def _atualizar_sugestao(*_):
        sugerido = ar.resultado_sugerido([a for _, a in _pares()])
        chip_sugerido.visible = bool(sugerido) and dd_resultado.value == sugerido   # só enquanto vale a sugestão
        chip_sugerido.content.value = f"sugerido: {sugerido}" if sugerido else ""
        _atualizar(chip_sugerido)

    def definir_acao(jid, valor):
        j = _jogador(jid)
        j["acao"] = str(valor)
        j["seg"].selected = {str(valor)}
        recalcular()

    def aplicar_antecedentes(jid, info):
        """Preenche nick e antecedentes do card. `info` = dict da leitura, ou {"erro": ...} (fica só o ID)."""
        j = _jogador(jid)
        if info.get("erro"):
            j["ant_box"].content = ft.Text(f"Antecedentes indisponíveis ({info['erro']}). Confira na página do membro.",
                                           size=12, color=TEXT_MUTED)
            _atualizar(j["ant_box"])
            return
        if info.get("nick"):
            j["nick"] = info["nick"]
            j["tx_nick"].value = info["nick"]
            j["tx_id"].value = f"ID {jid}"
        punicoes, observacoes = info.get("punicoes", []), info.get("observacoes", [])
        r = ant.resumo(punicoes, observacoes, hoje)
        j["ant"] = r
        linhas = [ft.Container(  # punição ativa: em destaque e separada do histórico
            content=ft.Column([ft.Text(ant.texto_ativa(a), size=14, weight=ft.FontWeight.BOLD, color=COLOR_DANGER)] + (
                [ft.Text(ant.explicacao_divergencia(a), size=12, color=TEXT_MUTED)] if a["diverge"] else []), spacing=2),
            bgcolor=BG_BASE, border=ft.border.all(2, COLOR_DANGER), border_radius=10,
            padding=ft.padding.symmetric(horizontal=12, vertical=8),
        ) for a in r["ativas"]] or [ft.Text("Nenhuma punição ativa", size=13, weight=ft.FontWeight.BOLD, color=COLOR_SUCCESS)]
        historico = ft.Column([ft.Text(t, size=12, color=TEXT_MAIN, selectable=True)
                               for t in ant.linhas_historico(punicoes, observacoes)] or
                              [ft.Text("Sem registros.", size=12, color=TEXT_MUTED)], spacing=4, visible=False)

        def alternar(e):
            historico.visible = not historico.visible
            e.control.text = "Ocultar histórico" if historico.visible else "Ver histórico"
            _atualizar(historico, e.control)

        cor = COLOR_WARN if r["reincidente"] else COLOR_SUCCESS
        selo = [ft.Container(content=ft.Text(ant.texto_selo(r), size=12, weight=ft.FontWeight.BOLD, color=BG_BASE),
                             bgcolor=cor, border_radius=14, padding=ft.padding.symmetric(horizontal=10, vertical=3))]
        if r["reincidente"]:
            selo.append(ft.Container(content=ft.Text("reincidente", size=12, weight=ft.FontWeight.BOLD, color=BG_BASE),
                                     bgcolor=COLOR_DANGER, border_radius=14, padding=ft.padding.symmetric(horizontal=10, vertical=3),
                                     tooltip="Só uma sugestão: considere os antecedentes ao escolher o nível"))
            selo.append(ft.TextButton("Ver histórico", on_click=alternar))
        j["ant_box"].content = ft.Column(linhas + [ft.Row(selo, spacing=8, wrap=True), historico], spacing=8)
        _atualizar(j["ant_box"], j["tx_nick"], j["tx_id"])

    def adicionar(jid, nick=""):
        jid = str(jid).strip()
        if not jid or any(j["id"] == jid for j in jogadores):
            return False
        rep = ft.TextField(label="-REP %", value="", width=100, visible=False, data=False, **estilo_campo)
        rep.on_change = lambda e, r=rep: setattr(r, "data", True)  # editado à mão: não sobrescrever
        j = {"id": jid, "nick": nick, "acao": None, "rep": rep, "ant": None, "recolhido": False,
             "tx_nick": ft.Text(nick or jid, size=15, weight=ft.FontWeight.BOLD, color=TEXT_MAIN, selectable=True),
             "tx_id": ft.Text(f"ID {jid}" if nick else "", size=13, color=TEXT_MUTED, selectable=True),
             "ant_box": ft.Container(content=ft.Text("Carregando antecedentes…", size=12, color=TEXT_MUTED)), "prova": PROVA_REPORT if links_report else PROVA_NOVA,
             "tf_nova": ft.TextField(hint_text="Cole o link da nova prova", **estilo_campo),
             "tf_obs": ft.TextField(**estilo_texto)}

        def _mudou(e, it=j):
            v = _selecionado(e)
            if v is not None:
                it["acao"] = v
                recalcular()
            elif it["acao"] is not None:   # clicar de novo na ação escolhida não a desfaz
                it["seg"].selected = {str(it["acao"])}
                _atualizar(it["seg"])

        j["seg"] = _segmentado(ACOES, None, _mudou)
        linhas_report = [ft.Row([_link_clicavel(l), _botoes_link(lambda l=l: l)], spacing=4) for l in links_report] or \
            [ft.Text("O report não trouxe prova.", size=13, color=TEXT_MUTED)]
        j["card_report"] = ft.Container(
            content=ft.Column([ft.Text("Prova do report", size=14, weight=ft.FontWeight.BOLD, color=TEXT_MAIN)] + linhas_report, spacing=6),
            expand=1, padding=14, border_radius=12, bgcolor=BG_INPUT, on_click=lambda e, i=jid: definir_prova(i, PROVA_REPORT))
        j["card_nova"] = ft.Container(
            content=ft.Column([
                ft.Text("Nova prova", size=14, weight=ft.FontWeight.BOLD, color=TEXT_MAIN), j["tf_nova"],
                _botoes_link(lambda it=j: (it["tf_nova"].value or "").strip()),
            ], spacing=6),
            expand=1, padding=14, border_radius=12, bgcolor=BG_INPUT, on_click=lambda e, i=jid: definir_prova(i, PROVA_NOVA))
        j["tf_nova"].on_change = lambda e, it=j: recalcular_obs(it)
        j["tf_nova"].on_focus = lambda e, it=j: definir_prova(it["id"], PROVA_NOVA) if it["prova"] != PROVA_NOVA else None
        j["detalhes"] = ft.Column([
            ft.Text("Prova", size=13, weight=ft.FontWeight.BOLD, color=TEXT_MAIN),
            ft.Row([j["card_report"], j["card_nova"]], spacing=12, vertical_alignment=ft.CrossAxisAlignment.START),
            ft.Text("Observação interna", size=13, weight=ft.FontWeight.BOLD, color=TEXT_MAIN),
            j["tf_obs"],
            ft.TextButton("Usar a mesma nos demais", icon=ft.Icons.CONTENT_PASTE_GO_ROUNDED,
                          tooltip="Copia a prova e a observação deste jogador para os outros com ação",
                          on_click=lambda e, i=jid: usar_nas_demais(i)),
        ], spacing=10, visible=False)
        j["selo"] = ft.Text("Sem decisão", size=13, weight=ft.FontWeight.BOLD, color=TEXT_MUTED)
        j["chip"] = ft.Container(content=ft.Text("Pendente", size=12, weight=ft.FontWeight.BOLD, color=BG_BASE),
                                 bgcolor=COLOR_WARN, border_radius=14, padding=ft.padding.symmetric(horizontal=10, vertical=2))
        j["btn_recolher"] = ft.IconButton(ft.Icons.EXPAND_LESS_ROUNDED, tooltip="Recolher jogador", icon_size=20,
                                          on_click=lambda e, i=jid: recolher(i, not _jogador(i)["recolhido"]))
        j["btn_concluir"] = ft.FilledTonalButton("Concluir jogador", icon=ft.Icons.CHECK_ROUNDED, visible=False,
                                                 tooltip="Recolhe este jogador (dá para reabrir)",
                                                 on_click=lambda e, i=jid: concluir_jogador(i))
        j["corpo"] = ft.Column([j["ant_box"], j["seg"], rep, j["detalhes"], j["btn_concluir"]], spacing=10)
        j["cartao"] = ft.Container(
            content=ft.Column([
                ft.Row([j["btn_recolher"], j["tx_nick"], ft.Container(j["tx_id"], expand=True), j["selo"], j["chip"]],
                       spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                j["corpo"],
            ], spacing=6),
            bgcolor=BG_INPUT, border_radius=12, padding=ft.padding.symmetric(horizontal=16, vertical=12),
            border=ft.border.all(1, BORDER_COLOR),
        )
        jogadores.append(j)
        cartoes_jogadores.controls.append(j["cartao"])
        recalcular_obs(j)
        _estado_do_jogador(j)
        if consultar is not None:   # nick e antecedentes chegam em segundo plano; o painel não espera
            consultar(jid, lambda info, i=jid: aplicar_antecedentes(i, info))
        return True

    def ao_adicionar_extra(e):
        if adicionar(tf_extra.value):
            tf_extra.value = ""
            recalcular()

    txt_contador = ft.Text("", size=12, weight=ft.FontWeight.BOLD, color=COLOR_WARN)
    txt_contador_topo = ft.Text("", size=12, weight=ft.FontWeight.BOLD, color=COLOR_WARN)
    barra_prog = ft.ProgressBar(value=0, width=160, height=4, color=COLOR_WARN, bgcolor=BG_INPUT, border_radius=2)
    txt_faltam = ft.Text("", size=13, color=COLOR_WARN)
    icone_motivo = ft.Icon(ft.Icons.RADIO_BUTTON_UNCHECKED_ROUNDED, size=18, color=COLOR_WARN)
    btn_final = ft.FilledButton(
        "Revisar e simular envio", icon=ft.Icons.FACT_CHECK_ROUNDED, height=48, width=260, disabled=True,
        tooltip="Julgue todos os jogadores para liberar",
        style=ft.ButtonStyle(
            bgcolor={ft.ControlState.DISABLED: BTN_OFF_BG, ft.ControlState.DEFAULT: COLOR_ACCENT},
            color={ft.ControlState.DISABLED: BTN_OFF_FG, ft.ControlState.DEFAULT: BG_BASE},
            shape=ft.RoundedRectangleBorder(radius=12)))

    for jog in dados.get("jogadores", []):
        adicionar(jog["id"], jog.get("nick", ""))

    # ---- passo 2: resultado e comentário ----
    def definir_modo_comentario(modo):
        comentario_modo["modo"] = modo
        seg_modo.selected = {modo}
        recalcular()

    def _mudou_modo(e):
        v = _selecionado(e)
        if v:
            definir_modo_comentario(v)

    seg_modo = _segmentado([(ar.MODO_DETALHADO, "Detalhado"), (ar.MODO_COMPACTO, "Compacto")], ar.MODO_DETALHADO, _mudou_modo)

    # ---- passo 4: ação final ----
    def payload():
        itens = []
        for j in jogadores:
            nivel = _acao_de(j["acao"]) if j["acao"] is not None else None
            com_acao = j["acao"] not in (None, "nada")
            itens.append({
                "id": j["id"], "acao": nivel,
                "rep": int(j["rep"].value) if isinstance(nivel, int) and str(j["rep"].value).isdigit() else None,
                "prova": j["prova"] if com_acao else "", "nova_prova": (j["tf_nova"].value or "").strip() if com_acao else "",
                "observacao": (j["tf_obs"].value or "") if com_acao else "",
            })
        return {
            "report_id": report_id, "nome": (nome_admin() or "").strip(), "motivo": dados.get("tipo_report", ""),
            "partida": dados.get("id_partida", ""), "jogadores": itens,
            "resultado": dd_resultado.value, "comentario": tf_comentario.value or "",
        }

    def simular(e):
        pendentes = [j for j in jogadores if not _julgado(j)]
        if pendentes:   # só finaliza com todos julgados
            _definir_msg(f"Faltam {len(pendentes)} jogador(es) para julgar:\n" + "\n".join(f for j in pendentes for f in _faltas(j)))
            return
        p = payload()
        erros = ar.validar_envio(p["nome"], p["comentario"], report_id, [(j["id"], j["acao"]) for j in p["jogadores"]])
        if not p["resultado"]:
            erros.append("Escolha o resultado da análise")
        for j in p["jogadores"]:
            if j["acao"] == "nada":
                continue
            if isinstance(j["acao"], int) and not j["rep"]:
                erros.append(f"Informe o -REP do jogador {j['id']}")
            if j["prova"] == PROVA_NOVA and not j["nova_prova"]:
                erros.append(f"Informe o link da nova prova do jogador {j['id']} ou use a prova do report")
            if not j["observacao"].strip():
                erros.append(f"Informe a observação do jogador {j['id']}")
        if erros:
            _definir_msg("\n".join(erros))
            return
        _definir_msg("")
        ao_simular(p)

    recalcular()

    # ---- bloco Report: resumo compacto (partida e reportante com copiar, descrição em 3 linhas, provas) ----
    def _icone(icone, dica, ao_clicar):
        return ft.IconButton(icon=icone, icon_size=16, tooltip=dica, on_click=ao_clicar, width=32, height=32,
                             icon_color=TEXT_MUTED, style=ft.ButtonStyle(padding=0))

    def _dado_copiavel(rotulo, valor, dica=None):
        texto = ft.Text(str(valor) if valor else "—", size=14, color=TEXT_MAIN, selectable=True, tooltip=dica)
        return ft.Column([ft.Text(rotulo, size=12, color=TEXT_MUTED),
                          ft.Row([texto] + ([_icone(ft.Icons.CONTENT_COPY_ROUNDED, f"Copiar {rotulo.lower()}",
                                                    lambda e, v=str(valor): copiar(v))] if valor else []), spacing=0)], spacing=2)

    descricao = ft.Text(dados.get("descricao") or "Sem descrição.", size=14, color=TEXT_MAIN, selectable=True,
                        max_lines=3, overflow=ft.TextOverflow.ELLIPSIS)
    ver_mais = ft.TextButton("ver mais", visible=len(dados.get("descricao") or "") > 160)

    desc_aberta = {"sim": False}   # o Flet devolve '' no lugar de None em max_lines: o estado fica aqui

    def _alternar_descricao(e):
        desc_aberta["sim"] = not desc_aberta["sim"]
        descricao.max_lines = None if desc_aberta["sim"] else 3
        ver_mais.text = "ver menos" if desc_aberta["sim"] else "ver mais"
        _atualizar(descricao, ver_mais)

    ver_mais.on_click = _alternar_descricao
    linhas_provas = [ft.Row([_link_clicavel(l),
                             _icone(ft.Icons.CONTENT_COPY_ROUNDED, "Copiar o link", lambda e, l=l: copiar(l)),
                             _icone(ft.Icons.OPEN_IN_NEW_ROUNDED, "Abrir no navegador padrão", lambda e, l=l: abrir(ar.url_abrivel(l)))],
                            spacing=0) for l in links_report]
    resumo = ft.Column([
        ft.Row([_dado_copiavel("Partida", dados.get("id_partida")),
                _dado_copiavel("Reportante", dados.get("perfil_reportante"), dica=dados.get("email_reportante") or None)],
               wrap=True, spacing=32, run_spacing=8),
        descricao, ver_mais,
        ft.Column(linhas_provas, spacing=0) if linhas_provas else ft.Text("O report não trouxe prova.", size=13, color=TEXT_MUTED),
    ], spacing=8)

    btn_final.on_click = simular
    dd_resultado.on_change = _atualizar_sugestao
    _atualizar_contador()

    # ---- áreas do painel: topo fixo, corpo que rola, rodapé fixo ----
    topo = ft.Container(
        content=ft.Row([
            ft.Row([
                ft.Text(f"#{report_id}", size=24, weight=ft.FontWeight.BOLD, color=TEXT_MAIN, selectable=True),
                *([_chip_neutro(dados["tipo_report"])] if dados.get("tipo_report") else []),
                *([_chip_neutro(dados["modo_jogo"])] if dados.get("modo_jogo") else []),
            ], spacing=12, run_spacing=4, wrap=True, expand=True, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            ft.Column([txt_contador_topo, barra_prog], spacing=4, horizontal_alignment=ft.CrossAxisAlignment.END),
            _icone(ft.Icons.OPEN_IN_NEW_ROUNDED, "Abrir este report na GC", lambda e: abrir_report()),
            _icone(ft.Icons.LINK_ROUNDED, "Copiar o link deste report", lambda e: copiar_url()),
        ], spacing=12, vertical_alignment=ft.CrossAxisAlignment.CENTER),
        padding=ft.padding.symmetric(horizontal=24, vertical=16))

    corpo = ft.Column([
        ft.Container(visible=bool(aviso_dia), content=ft.Text(aviso_dia, size=13, color=COLOR_WARN),
                     bgcolor=WARN_BG, border_radius=8, padding=ft.padding.symmetric(horizontal=12, vertical=8)),
        _bloco("Report", [resumo]),
        _bloco("Resultado e Comentário da Staff", [
            ft.Row([
                ft.Row([dd_resultado, chip_sugerido], spacing=12, wrap=True, expand=True,
                       vertical_alignment=ft.CrossAxisAlignment.CENTER),
                ft.Text("Comentário", size=12, color=TEXT_MUTED), seg_modo,
            ], spacing=12, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            tf_comentario, aviso_nivel,
        ], direita=ft.Text("automático · atualiza com as decisões", size=12, color=TEXT_MUTED)),
        _bloco("Jogadores", [
            cartoes_jogadores,
            ft.Row([tf_extra, ft.OutlinedButton("Adicionar jogador", icon=ft.Icons.PERSON_ADD_ROUNDED, on_click=ao_adicionar_extra,
                                                tooltip="Infrator que não estava no report")], spacing=10),
        ], direita=txt_contador),
    ], spacing=24)
    tf_extra.on_submit = ao_adicionar_extra

    chip_simulacao = ft.Container(content=ft.Text("SIMULAÇÃO", size=11, weight=ft.FontWeight.BOLD, color=COLOR_WARN),
                                  bgcolor=WARN_BG, border_radius=999, padding=ft.padding.symmetric(horizontal=10, vertical=3),
                                  tooltip="Nada é enviado à plataforma")
    rodape = ft.Container(
        content=ft.Column([
            faixa_erro,
            ft.Row([
                ft.Container(content=ft.Row([icone_motivo, txt_faltam], spacing=8), on_click=ir_ao_primeiro_pendente, ink=True,
                             border_radius=8, expand=True, tooltip="Ir ao primeiro jogador pendente",
                             padding=ft.padding.symmetric(horizontal=4, vertical=6)),
                chip_simulacao, btn_final,
            ], spacing=12, vertical_alignment=ft.CrossAxisAlignment.CENTER),
        ], spacing=12),
        bgcolor=BG_CARD, padding=ft.padding.symmetric(horizontal=24, vertical=16),
        shadow=ft.BoxShadow(blur_radius=16, offset=ft.Offset(0, -4), color="#00000040"))

    controle = ft.Column([topo, corpo, rodape], spacing=0)
    return SimpleNamespace(controle=controle, payload=payload, simular=simular, adicionar=adicionar,
                           dd_resultado=dd_resultado, tf_comentario=tf_comentario, jogadores=jogadores, msg=msg,
                           recalcular=recalcular, definir_acao=definir_acao, recolher=recolher, concluir_jogador=concluir_jogador,
                           topo=topo, corpo=corpo, rodape=rodape, faixa_erro=faixa_erro, barra_prog=barra_prog,
                           txt_contador_topo=txt_contador_topo, ir_ao_primeiro_pendente=ir_ao_primeiro_pendente,
                           chip_sugerido=chip_sugerido, aviso_nivel=aviso_nivel, icone_motivo=icone_motivo,
                           btn_final=btn_final, txt_contador=txt_contador, txt_faltam=txt_faltam, definir_prova=definir_prova,
                           usar_nas_demais=usar_nas_demais, definir_modo_comentario=definir_modo_comentario,
                           aplicar_antecedentes=aplicar_antecedentes)
