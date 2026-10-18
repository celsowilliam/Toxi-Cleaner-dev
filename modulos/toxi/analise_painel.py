"""Painel "Análise" do Limpar Toxi (um por report), em passos numerados:

1 Resumo do report · 2 Resultado e Comentário da Staff (únicos do report, atualizam ao vivo) · 3 Jogadores
(um cartão recolhível por jogador, começa "Pendente"; com prova, observação e -REP próprios quando há ação) ·
4 Revisar e simular envio (só com TODOS os jogadores julgados).

Só monta controles e calcula textos (via analise_report). NÃO envia nada à plataforma: o botão final só
chama `ao_simular(payload)`, que na primeira versão abre a tela de confirmação em modo simulação.
"""
from types import SimpleNamespace

import flet as ft

from app.tema import COLOR_ACCENT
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


def construir_painel(report_id, dados, nome_admin, estilo_campo, ao_simular, aviso_dia="", copiar=None, abrir=None,
                     consultar=None, hoje=None):
    """`dados` = extrair_dados_report(...). `nome_admin()` devolve o nome atual (primeiro nome do staff).
    `copiar(link)` e `abrir(url)` são dos botões dos links de prova (a página real faz a cópia e abre o navegador).
    `consultar(jid, entregar)` lê nick e antecedentes em segundo plano (antecedentes.LeitorAntecedentes)."""
    copiar = copiar or (lambda texto: None)
    abrir = abrir or (lambda url: None)
    jogadores = []  # um por jogador: ver `adicionar`
    cartoes_jogadores = ft.Column(spacing=10)
    msg = ft.Text("", size=13, color=COLOR_DANGER)
    links_report = ar.extrair_links(dados.get("provas", ""))
    comentario_modo = {"modo": ar.MODO_DETALHADO}

    # Observação e Comentário da Staff usam o MESMO estilo: caixa de texto simples, sem rótulo flutuante.
    estilo_texto = dict(estilo_campo, multiline=True, min_lines=3, max_lines=6)
    tf_comentario = ft.TextField(**estilo_texto)
    dd_resultado = ft.Dropdown(options=[ft.dropdown.Option(o) for o in OPCOES_RESULTADO], width=240, **estilo_campo)
    tf_extra = ft.TextField(hint_text="ID do jogador", width=200, **estilo_campo)

    def _atualizar(*controles):
        for c in controles:
            try:
                c.update()
            except Exception:
                pass  # controle ainda fora da página (montagem/testes)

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
        total = len(jogadores)
        feitos = sum(1 for j in jogadores if _julgado(j))
        faltam = total - feitos
        txt_contador.value = f"{feitos} de {total} jogadores julgados"
        txt_contador.color = COLOR_SUCCESS if faltam == 0 and total else COLOR_WARN
        txt_faltam.value = "" if faltam == 0 else f"Faltam {faltam} jogador{'es' if faltam > 1 else ''} para finalizar a análise"
        btn_final.disabled = faltam > 0 or total == 0
        _atualizar(txt_contador, txt_faltam, btn_final)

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
        msg.value = ""
        _atualizar(cartoes_jogadores, dd_resultado, tf_comentario, msg)
        _atualizar_contador()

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

    txt_contador = ft.Text("", size=13, weight=ft.FontWeight.BOLD, color=COLOR_WARN)
    txt_faltam = ft.Text("", size=13, color=COLOR_WARN)
    btn_final = ft.FilledButton("Revisar e simular envio", icon=ft.Icons.FACT_CHECK_ROUNDED, height=50,
                                bgcolor=COLOR_ACCENT, color=BG_BASE, disabled=True,
                                tooltip="Modo simulação: mostra o que seria enviado. Nada é enviado à plataforma.")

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
            msg.value = f"Faltam {len(pendentes)} jogador(es) para julgar: " + " · ".join(f for j in pendentes for f in _faltas(j))
            _atualizar(msg)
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
            msg.value = " · ".join(erros)
            _atualizar(msg)
            return
        msg.value = ""
        ao_simular(p)

    recalcular()

    resumo = ft.Column([
        ft.Row([_dado("Tipo de report", dados.get("tipo_report")), _dado("Modo de jogo", dados.get("modo_jogo")),
                _dado("Partida", dados.get("id_partida")), _dado("Reportante", dados.get("perfil_reportante")),
                _dado("Email do reportante", dados.get("email_reportante"))], wrap=True, spacing=28, run_spacing=10),
        ft.Container(content=ft.Text(dados.get("descricao") or "Sem descrição.", size=13, color=TEXT_MAIN, selectable=True),
                     bgcolor=BG_INPUT, border_radius=10, padding=ft.padding.symmetric(horizontal=14, vertical=10)),
    ], spacing=12)

    btn_final.on_click = simular
    _atualizar_contador()

    controle = ft.Column([
        ft.Container(visible=bool(aviso_dia), content=ft.Text(aviso_dia, size=13, color=COLOR_WARN),
                     bgcolor=BG_CARD, border_radius=12, padding=ft.padding.symmetric(horizontal=16, vertical=10)),
        _passo(1, "Resumo do report", [resumo]),
        _passo(2, "Resultado e Comentário da Staff", [
            dd_resultado,
            ft.Row([ft.Text("Comentário", size=13, color=TEXT_MUTED), seg_modo], spacing=12, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            tf_comentario, msg,
        ], dica="um só por report · atualiza conforme as decisões dos jogadores"),
        _passo(3, "Jogadores", [
            txt_contador,
            cartoes_jogadores,
            ft.Row([tf_extra, ft.OutlinedButton("Adicionar jogador", icon=ft.Icons.PERSON_ADD_ROUNDED, on_click=ao_adicionar_extra,
                                                tooltip="Infrator que não estava no report")], spacing=10),
        ], dica="escolha a ação de cada jogador; prova e observação são de cada um"),
        txt_faltam,
        btn_final,
    ], spacing=16)
    return SimpleNamespace(controle=controle, payload=payload, simular=simular, adicionar=adicionar,
                           dd_resultado=dd_resultado, tf_comentario=tf_comentario, jogadores=jogadores, msg=msg,
                           recalcular=recalcular, definir_acao=definir_acao, recolher=recolher, concluir_jogador=concluir_jogador,
                           btn_final=btn_final, txt_contador=txt_contador, txt_faltam=txt_faltam, definir_prova=definir_prova,
                           usar_nas_demais=usar_nas_demais, definir_modo_comentario=definir_modo_comentario,
                           aplicar_antecedentes=aplicar_antecedentes)
