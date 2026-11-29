"""Visões do módulo ToxiCleaner para a janela única (Triagem, Devolver RP, Histórico GC, Config).

O código da interface é o mesmo que vivia em toxi_flet.main(); aqui ele só DEVOLVE controles.
Quem é dono de janela, tema, título e fechamento é app/shell.py (ou toxi_flet.main(), no modo
standalone de rollback). Este módulo não toca em page.title/window/theme/bgcolor nem faz page.add.
"""
import os
import queue
import re
import threading
import time
import traceback
import webbrowser
from datetime import datetime
from types import SimpleNamespace

import flet as ft

from app.contexto import Visao
from app.tema import COLOR_ACCENT
from toxigarga_core.acoes import classico
from toxigarga_core.history import conexao
from toxigarga_core.seguranca import mascarar
from modulos.toxi import reports_equipe
from modulos.toxi import aplicar_punicoes, execucoes_equipe, leitor_nick, caminhos, analise_painel, analise_report, antecedentes, historico_visoes, leitor_membro, punicoes_aplicadas, rp_visoes
from modulos.toxi import toxi_flet as _tf
from modulos.toxi.bot import rp
from modulos.toxi.bot.runlog import ultima_limpeza_completa
from modulos.toxi.toxi_flet import (
    BG_BASE, BG_CARD, BG_INPUT, BG_SURFACE, BORDER_COLOR, BORDER_HOVER, COLOR_BRAND, COLOR_DANGER,
    COLOR_PRIMARY_BTN, COLOR_SMURF, COLOR_SUCCESS, COLOR_WARN, COR_HOVER, TEXT_MAIN, TEXT_MUTED,
    BotWorker, carregar_config, carregar_preferencias_usuario, disparar_notificacao,
    salvar_preferencias_usuario, relatorio,
)


MSG_NOME_OBRIGATORIO = "Informe seu nome para iniciar"


from modulos.toxi.resumo import categoria_do_status, eh_revisao_manual, linha_resumo, texto_invalidos_detalhe, texto_parada, totais


def construir(page: ft.Page, ctx=None):
    """Monta todos os controles do Toxi e devolve um SimpleNamespace com os handles."""
    fila_eventos = queue.Queue()
    config_data = carregar_config(fila_eventos)
    prefs = carregar_preferencias_usuario()
    worker_ativo = None
    execucao_ativa = {"dados": None}      # limpeza em andamento (registrada na nuvem da equipe)
    dados_analise = {}   # report_id -> dados lidos da página do report (modo Analisar)
    paineis = {}         # report_id -> painel de análise já montado (não perde o que foi digitado)
    # Nick e antecedentes (punições, alertas, punição ativa): leitura em segundo plano, só leitura, cache por ID.
    # A leitura (leitor_membro.buscar) usa o navegador do Garga, nunca o do robô; se estiver ocupado ou a
    # sessão expirar, o card mostra só o ID com aviso.
    leitor_antecedentes = antecedentes.LeitorAntecedentes(buscar=lambda jid: leitor_membro.buscar(jid))
    processando = {"id": None}   # report que o robô está limpando agora (aparece embaixo, ainda sem clique)
    aviso_dia = {"texto": ""}
    resultados_globais = []
    total_encontrados_sessao = 0
    filtro = {"atual": "todos"}

    # ==========================================
    # UTILITÁRIOS
    # ==========================================
    def mostrar_aviso(msg, cor=COLOR_SUCCESS):
        page.snack_bar = ft.SnackBar(content=ft.Text(msg, color=ft.Colors.WHITE), bgcolor=cor)
        page.snack_bar.open = True
        page.update()

    def _atualizar_tela_triagem():
        """Atualiza só a página da triagem. O page.update() compara a árvore INTEIRA do app (todas as telas ficam
        montadas) e, repetido a cada lote de eventos do robô, trava a fila de atualizações: o clique para trocar de
        report ficava esperando. Fora da página (testes) cai no page.update()."""
        try:
            pagina_triagem.update()
        except Exception:
            page.update()

    def add_log(msg):
        cor_txt = COLOR_DANGER if "❌" in msg else COLOR_WARN if "⚠" in msg else COLOR_SUCCESS if "✅" in msg else TEXT_MUTED
        txt_logs.controls.append(ft.Text(f"{datetime.now().strftime('%H:%M:%S')}  {msg}", color=cor_txt, size=12, font_family="Consolas", selectable=True))
        lbl_log_ultimo.value = msg
        for c in (txt_logs, lbl_log_ultimo):
            try:
                c.update()
            except Exception:
                page.update()
                break

    def auto_salvar(*args):
        if (val_nome.value or "").strip() and val_nome.error_text:
            val_nome.error_text = None  # nome preenchido: limpa o erro de "obrigatório"
            val_nome.border_color = "transparent"
        dados = {
            "nome": val_nome.value, "inicial": val_inicial.value, "modo": val_modo.value,
            "exibir_terminal": cfg_logs.value,
            "modo_fantasma": cfg_fantasma.value,
            "navegador": val_nav.value,
            "rp_limite": cfg_rp_limite.value,
        }
        # Inicial sai do nome (primeiro nome), para o comentário da GC.
        val_inicial.value = (val_nome.value or "").strip().split(" ")[0]
        salvar_preferencias_usuario(dados)
        atualizar_layout_colunas()

    def campo(rotulo, controle, expand=1):
        controle.label = rotulo
        controle.expand = expand
        return controle

    # ==========================================
    # CAMPOS (identificação e execução)
    # ==========================================
    SOMBRA = ft.BoxShadow(blur_radius=12, spread_radius=0, color="#00000033", offset=ft.Offset(0, 2))

    def _rotulo_secao(titulo):
        return ft.Text(titulo.upper(), size=11, weight=ft.FontWeight.BOLD, color=TEXT_MUTED, style=ft.TextStyle(letter_spacing=1.4))

    estilo_campo = dict(bgcolor=BG_INPUT, border_width=1, border_color="transparent", focused_border_color="#a3a3a3", border_radius=10, text_size=14, content_padding=ft.padding.symmetric(horizontal=14, vertical=12), label_style=ft.TextStyle(color=TEXT_MUTED, size=13))

    def _nome_da_equipe():
        """Nome que o staff digitou ao conectar este PC à equipe ('' se não conectado): é o nome dele no software."""
        try:
            cfg = conexao.config_equipe()
            return (getattr(cfg, "nome", "") or "").strip() if cfg else ""
        except Exception:
            return ""

    nome_equipe = _nome_da_equipe()
    val_nome = ft.TextField(value=nome_equipe or prefs.get("nome", ""), on_change=auto_salvar, **estilo_campo)
    val_inicial = ft.TextField(value=(nome_equipe.split(" ")[0] if nome_equipe else prefs.get("inicial", "")),
                               on_change=auto_salvar, **estilo_campo)
    val_data = ft.TextField(value=datetime.now().strftime("%d/%m/%Y"), on_change=lambda e: _limpar_erro_data(e), **estilo_campo)
    nav_salvo = prefs.get("navegador", "edge")
    val_nav = ft.Dropdown(options=[ft.dropdown.Option("edge"), ft.dropdown.Option("chrome")], value=nav_salvo if nav_salvo in ("edge", "chrome") else "edge", on_change=auto_salvar, **estilo_campo)
    # Rótulos curtos; o BotWorker recebe "auto" in valor.lower(), então "Automático" continua valendo.
    OPCOES_MODO = ["Automático", "Manual"]
    # O modo é sempre Automático: o campo saiu da tela (o controle fica só para o BotWorker e as preferências).
    val_modo = ft.Dropdown(
        options=[ft.dropdown.Option(o) for o in OPCOES_MODO],
        value="Automático",
        tooltip="Automático: o robô clica em Notificar sozinho. Manual: você confirma cada invalidação.",
        on_change=auto_salvar, **estilo_campo)
    val_qtd = ft.TextField(hint_text="Todos", **estilo_campo)
    val_qtd.label = "Quantidade máxima (vazio = todos)"
    val_nav.label = "Navegador"

    campos_setup = [val_nome, val_inicial, val_data, val_nav, val_modo, val_qtd]

    # ==========================================
    # CONFIGURAÇÕES (página própria)
    # ==========================================
    cfg_fantasma = ft.Switch(value=prefs.get("modo_fantasma", True), active_color=COLOR_BRAND, on_change=auto_salvar)
    cfg_logs = ft.Switch(label="Mostrar painel de atividade", value=prefs.get("exibir_terminal", True), active_color=COLOR_BRAND, on_change=auto_salvar)
    cfg_rp_limite = ft.TextField(value=str(rp.normalizar_limite(prefs.get("rp_limite", rp.LIMITE_PADRAO))), width=120,
                                 input_filter=ft.InputFilter(allow=True, regex_string=r"^[0-9]*$", replacement_string=""),
                                 on_change=auto_salvar, **estilo_campo)

    # ==========================================
    # ESTADO DA TRIAGEM
    # ==========================================
    estado_cab = {"recolhido": False}       # cabeçalho do Limpar Toxi recolhido?
    estado_prog = {"feitos": 0, "total": 0}   # progresso da execução (para a linha compacta)
    lbl_estado = ft.Text("Pronto para iniciar", size=16, weight=ft.FontWeight.BOLD, color=TEXT_MAIN)
    # Linha compacta do cartão de progresso (só aparece com o cabeçalho recolhido): "Triagem parcial 0/33".
    lbl_fino = ft.Text("", size=14, weight=ft.FontWeight.BOLD, color=TEXT_MAIN, expand=True, visible=False,
                       max_lines=1, overflow=ft.TextOverflow.ELLIPSIS)
    lbl_detalhe = ft.Text("Escolha a data e clique em Limpar ou Analisar.", size=12, color=TEXT_MUTED, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS)
    progresso = ft.ProgressBar(value=0, color=COLOR_BRAND, bgcolor=BG_INPUT, height=4, border_radius=2)
    icone_estado = ft.Icon(ft.Icons.PLAY_CIRCLE_OUTLINE_ROUNDED, size=22, color=TEXT_MUTED)

    ICONE_POR_COR = {
        COLOR_BRAND: ft.Icons.HOURGLASS_BOTTOM_ROUNDED,
        COLOR_WARN: ft.Icons.WARNING_AMBER_ROUNDED,
        COLOR_SUCCESS: ft.Icons.TASK_ALT_ROUNDED,
    }

    def definir_estado(titulo, cor, detalhe=None, icone=None):
        # Único ponto que muda texto, cor e ícone do estado da triagem.
        lbl_estado.value = titulo
        lbl_estado.color = cor
        icone_estado.name = icone or ICONE_POR_COR.get(cor, ft.Icons.PLAY_CIRCLE_OUTLINE_ROUNDED)
        icone_estado.color = cor
        progresso.color = cor if cor != TEXT_MAIN else COLOR_BRAND
        if detalhe is not None:
            lbl_detalhe.value = detalhe
            lbl_detalhe.visible = bool(detalhe)
        atualizar_fino()

    def atualizar_fino():
        lbl_fino.value = lbl_estado.value + (f" · {estado_prog['feitos']} de {estado_prog['total']}" if estado_prog["total"] else "")
        lbl_fino.color = lbl_estado.color

    txt_logs = ft.ListView(expand=True, spacing=6, padding=ft.padding.only(right=8))
    lbl_log_ultimo = ft.Text("Nenhuma atividade ainda", size=12, color=TEXT_MUTED, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS, font_family="Consolas")

    # ==========================================
    # LISTA DE RESULTADOS (uma só, com filtros)
    # ==========================================
    lista_resultados = ft.ListView(expand=True, spacing=8, padding=ft.padding.only(right=10))
    contagens = {"todos": 0, "analisar": 0, "valido": 0, "invalido": 0, "hack": 0, "smurf": 0, "hacksmurf": 0, "revisao": 0, "erro": 0,
                 "revisao_manual": 0}   # revisao_manual: parte de "revisao" que passou (sem os cancelados); não é chip
    estado_total = {"encontrados": 0}  # reports do dia achados na listagem (M)
    chips = {}
    analisados = set()   # reports cuja análise já foi revisada/simulada nesta sessão
    lbl_selo_total = ft.Text("0", size=20, weight=ft.FontWeight.BOLD, color=TEXT_MAIN)
    lbl_selo_analisados = ft.Text("0", size=20, weight=ft.FontWeight.BOLD, color=COLOR_ACCENT)

    CATEGORIAS = [
        ("todos", "Todos"),
        ("analisar", "Para analisar"),
        ("valido", "Válidos"),
        ("hack", "Hack"),
        ("smurf", "Smurf"),
        ("hacksmurf", "Hack/Smurf"),
        ("invalido", "Outros inválidos"),
        ("revisao", "Revisão"),
        ("erro", "Erros"),
    ]

    CORES_CATEGORIA = {"valido": COLOR_SUCCESS, "invalido": COLOR_DANGER, "hack": COLOR_DANGER, "smurf": COLOR_SMURF,
                       "hacksmurf": COLOR_DANGER, "revisao": COLOR_WARN, "erro": COLOR_DANGER}

    categoria = categoria_do_status

    def cor_do_status(status):
        st = status.lower()
        if "duplicado" in st: return COLOR_WARN
        if "smurf" in st and "hack" not in st: return COLOR_SMURF
        if "hack" in st or "xit" in st: return COLOR_DANGER
        if "inválido" in st: return "#f0a0a0"
        if "válido" in st: return COLOR_SUCCESS
        return COLOR_WARN

    def selecionar_filtro(chave):
        filtro["atual"] = chave
        atualizar_chips()
        renderizar_lista()

    def _chip(chave, rotulo):
        texto = ft.Text(rotulo, size=12, color=TEXT_MUTED)
        cont = ft.Container(
            content=texto, padding=ft.padding.symmetric(horizontal=12, vertical=6), border_radius=8,
            on_click=lambda e, k=chave: selecionar_filtro(k), ink=True,
            tooltip=f"Mostrar somente: {rotulo.lower()}",
        )
        chips[chave] = (cont, texto, rotulo)
        return cont

    linha_filtros = ft.Row([_chip(k, r) for k, r in CATEGORIAS], spacing=4, wrap=True)

    def _pct(parte, total):
        return f"{round(parte * 100 / total)}%" if total else "—"

    def atualizar_chips():
        total_processado = contagens["todos"]
        passou = totais(contagens, 0)["passou"]   # válidos + revisão manual: o robô não invalidou, segue para a staff
        nao_passou = totais(contagens, 0)["invalido_total"]  # hack + smurf + hack/smurf + outros; revisão e erro têm linha própria
        lbl_passou.value = str(passou)
        placar_validos.tooltip = "Reports que passaram" + (
            f" (inclui {contagens['revisao_manual']} em revisão manual)" if contagens["revisao_manual"] else "")
        lbl_nao_passou.value = str(nao_passou)
        for chave, (cont, texto, rotulo) in chips.items():
            qtd = contagens["todos"] if chave == "todos" else contagens[chave]
            texto.value = f"{rotulo}  {qtd}"
            ativo = filtro["atual"] == chave
            cont.bgcolor = BG_INPUT if ativo else None
            texto.color = TEXT_MAIN if ativo else TEXT_MUTED
            texto.weight = ft.FontWeight.BOLD if ativo else ft.FontWeight.NORMAL
            if chave != "todos":
                # só aparecem as categorias que têm report (ou a que está escolhida): menos chips zerados na tela
                cont.visible = contagens[chave] > 0 or ativo
        t = totais(contagens, estado_total["encontrados"])
        lbl_resumo.value = linha_resumo(t)
        placar_invalidos.tooltip = "Inválidos: " + texto_invalidos_detalhe(t)
        em_analise = contagens["analisar"] > 0
        placar_validos.visible = placar_invalidos.visible = not em_analise   # sem placar vazio no modo Analisar
        lbl_resumo.visible = False   # o resumo ("encontrados · para analisar") fica na dica da faixa, não em mais uma linha
        if em_analise:
            lbl_resumo.value = f"Encontrados no dia {max(estado_total['encontrados'], contagens['analisar'])} · Para analisar {contagens['analisar']}"
        faixa_estado.tooltip = lbl_resumo.value if em_analise else None
        feitos = len([r for r in resultados_globais if r[0] in analisados])
        lbl_selo_total.value = str(len(resultados_globais))
        lbl_selo_analisados.value = str(feitos)
        coluna_selo_analisados.visible = em_analise

    def _estado_vazio(titulo="Nenhum report nesta categoria ainda", texto="Os resultados aparecem aqui conforme a triagem avança.", icone=ft.Icons.INBOX_ROUNDED):
        return ft.Container(
            content=ft.Column([
                ft.Container(
                    content=ft.Icon(icone, size=26, color=TEXT_MUTED),
                    width=60, height=60, border_radius=30, bgcolor=BG_INPUT, alignment=ft.alignment.center,
                ),
                ft.Text(titulo, size=14, weight=ft.FontWeight.BOLD, color=TEXT_MAIN, text_align=ft.TextAlign.CENTER),
                ft.Text(texto, size=12, color=TEXT_MUTED, text_align=ft.TextAlign.CENTER),
            ], horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=8),
            alignment=ft.alignment.center, padding=ft.padding.symmetric(vertical=48, horizontal=16),
        )

    # Seleção da lista (padrão lista e detalhe). None = o detalhe acompanha o report mais recente.
    selecao = {"id": None}

    def _url_report(report_id):
        return config_data.get("url_analisar_template", "https://cx.gamersclub.com.br/admin/toxicidade/analisar/{id}").replace("{id}", str(report_id))

    def copiar_url(report_id):
        page.set_clipboard(_url_report(report_id))
        mostrar_aviso(f"URL do report #{report_id} copiada", COLOR_BRAND)

    def abrir_report(report_id):
        webbrowser.open(_url_report(report_id))

    # Cartões da lista guardados por report: selecionar NÃO reconstrói a lista nem atualiza a página inteira.
    cards = {}   # id -> {"sig": (...), "gesture": GestureDetector, "conteudo": Container}
    # Trava da seleção e do painel. O Flet roda cada clique em uma thread e o poller mexe no painel em outra:
    # sem a trava, um render antigo terminava depois do novo e o painel mostrava outro report que o selecionado.
    trava_painel = threading.RLock()

    def _marcar_selecao(conteudo, report_id):
        sel = selecao["id"] == report_id
        conteudo.bgcolor = COR_HOVER if sel else BG_CARD
        conteudo.border = ft.border.only(left=ft.border.BorderSide(3, COLOR_BRAND)) if sel else None

    def _atualizar_detalhe_local():
        """Troca só o painel da direita (topo, miolo e rodapé); a página e a lista ficam quietas."""
        with trava_painel:
            renderizar_detalhe()
            for c in (topo_slot, detalhe_corpo, rodape_slot):
                try:
                    c.update()
                except Exception:
                    pass  # fora da página (testes)

    def selecionar_report(report_id):
        with trava_painel:
            anterior = selecao["id"]
            if anterior == report_id:
                return   # clique repetido / segundo toque do duplo clique: nada a fazer
            selecao["id"] = report_id
            for rid in (anterior, report_id):   # só os dois cartões afetados mudam de aparência
                entrada = cards.get(rid)
                if entrada is not None:
                    _marcar_selecao(entrada["conteudo"], rid)
                    try:
                        entrada["conteudo"].update()
                    except Exception:
                        pass
            _atualizar_detalhe_local()

    def _motivo(resumo_desc):
        return resumo_desc if resumo_desc and resumo_desc.strip() not in ["", "Outros/Sem tags"] else ""

    def criar_card(resultado):
        report_id, status, resumo_desc = resultado[0], resultado[1], resultado[4]
        original = resultado[7] if len(resultado) > 7 else None
        sig = (status, resumo_desc, report_id in analisados, original)
        entrada = cards.get(report_id)
        if entrada is not None and entrada["sig"] == sig:   # nada mudou neste report: reaproveita o cartão
            _marcar_selecao(entrada["conteudo"], report_id)
            return entrada["gesture"]
        cor_st = cor_do_status(status)
        selecionado = selecao["id"] == report_id
        fundo = COR_HOVER if selecionado else BG_CARD

        def _hover(e):
            if selecao["id"] == report_id:
                return
            e.control.bgcolor = COR_HOVER if e.data == "true" else BG_CARD
            e.control.update()

        conteudo = ft.Container(
            content=ft.Row([
                ft.Container(width=8, height=8, border_radius=4, bgcolor=cor_st),
                ft.Column([
                    ft.Row([
                        ft.Text(f"#{report_id}", weight=ft.FontWeight.BOLD, size=14, color=TEXT_MAIN),
                        ft.Text(status + (" · analisado ✔" if report_id in analisados else ""), color=cor_st, size=12, weight=ft.FontWeight.W_500, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS, expand=True),
                    ], spacing=10),
                    *([ft.Text((f"Duplicado do #{original}" if original else "") + (" · " if original and _motivo(resumo_desc) else "")
                               + (_motivo(resumo_desc) if _motivo(resumo_desc) else ""),
                               size=12, color=TEXT_MUTED, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS)]
                      if (_motivo(resumo_desc) or original) else []),
                ], spacing=2, expand=True),
            ], spacing=12, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            bgcolor=fundo, padding=ft.padding.symmetric(horizontal=14, vertical=10), border_radius=10,
            border=ft.border.only(left=ft.border.BorderSide(3, COLOR_BRAND)) if selecionado else None,
            tooltip="Clique: ver detalhe · Botão direito: copiar URL",
            on_hover=_hover,
        )
        gesto = ft.GestureDetector(
            content=conteudo, mouse_cursor=ft.MouseCursor.CLICK,
            on_tap=lambda e: selecionar_report(report_id), key=f"card-{report_id}",
            # sem on_double_tap: com ele o Flutter segura o toque simples ~300 ms esperando o segundo (lag) e o descarta
            # se a lista for atualizada nesse intervalo (clique perdido). Abrir na GC fica no ícone do painel.
            on_secondary_tap=lambda e: copiar_url(report_id),
        )
        cards[report_id] = {"sig": sig, "gesture": gesto, "conteudo": conteudo}
        return gesto

    def atualizar_contadores(pagina=True):
        contagens["todos"] = len(resultados_globais)
        for chave in ("analisar", "valido", "invalido", "hack", "smurf", "hacksmurf", "revisao", "erro", "revisao_manual"):
            contagens[chave] = 0
        for res in resultados_globais:
            contagens[categoria(res[1])] += 1
            if eh_revisao_manual(res[1]):
                contagens["revisao_manual"] += 1
        atualizar_chips()
        if pagina:   # o poller junta várias atualizações e faz um único page.update() por lote
            page.update()

    def _itens_filtrados():
        chave = filtro["atual"]
        if chave == "todos":
            return list(resultados_globais)
        return [r for r in resultados_globais if categoria(r[1]) == chave]

    def _card_processando(report_id):
        return ft.Container(
            content=ft.Row([
                ft.ProgressRing(width=14, height=14, stroke_width=2, color=COLOR_BRAND),
                ft.Text(f"#{report_id}", weight=ft.FontWeight.BOLD, size=14, color=TEXT_MAIN),
                ft.Text("limpando…", size=12, color=TEXT_MUTED),
            ], spacing=12, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            bgcolor=BG_CARD, padding=ft.padding.symmetric(horizontal=14, vertical=10), border_radius=10, opacity=0.7,
            tooltip="Em processamento: fica disponível para análise assim que terminar de ser limpo",
        )

    def renderizar_lista(pagina=True):
        vivos = {r[0] for r in resultados_globais}
        for rid in [k for k in cards if k not in vivos]:   # nova rodada: descarta os cartões antigos
            del cards[rid]
        itens = _itens_filtrados()
        em_processo = processando["id"]
        if em_processo is not None and (filtro["atual"] != "todos" or any(r[0] == em_processo for r in resultados_globais)):
            em_processo = None
        if itens or em_processo is not None:
            # Ordem de chegada: os já limpos em cima, o que está sendo limpo entra embaixo (a rolagem não pula).
            lista_resultados.controls = [criar_card(r) for r in itens] + ([_card_processando(em_processo)] if em_processo is not None else [])
        elif resultados_globais:
            lista_resultados.controls = [_estado_vazio("Nenhum report nesta categoria ainda", "Escolha outro filtro para ver os demais reports.")]
        else:
            lista_resultados.controls = [_estado_vazio("Nenhum report ainda", "Os reports aparecem aqui conforme a triagem avança.")]
        renderizar_detalhe(forcar=False)
        if pagina:
            page.update()

    def renderizar_card(*args):
        # Novo resultado: refaz a lista (os cartões prontos são reaproveitados); o page.update() é do poller.
        renderizar_lista(pagina=False)

    def atualizar_layout_colunas(*args):
        txt_logs_visivel = cfg_logs.value
        log_tile.visible = txt_logs_visivel
        atualizar_contadores()
        renderizar_lista()

    # ==========================================
    # DIÁLOGOS
    # ==========================================
    def abrir_modal_login(mensagem, evento_btn, resposta_btn):
        def _ok(e): resposta_btn["ok"] = True; evento_btn.set(); dlg_log.open = False; page.update()
        def _cancel(e): resposta_btn["ok"] = False; evento_btn.set(); dlg_log.open = False; page.update()

        dlg_log = ft.AlertDialog(
            modal=True, title=ft.Text("Login necessário", color=COLOR_WARN, weight=ft.FontWeight.BOLD),
            content=ft.Text(mensagem, size=14),
            actions=[
                ft.TextButton("Cancelar", on_click=_cancel, style=ft.ButtonStyle(color=COLOR_DANGER)),
                ft.FilledButton("Já fiz login", bgcolor=COLOR_SUCCESS, color="white", on_click=_ok),
            ],
            bgcolor=BG_SURFACE, shape=ft.RoundedRectangleBorder(radius=12),
        )
        page.open(dlg_log)

    # ==========================================
    # CONTROLE DO MOTOR
    # ==========================================
    def _bloquear_setup(bloquear):
        for c in campos_setup:
            c.disabled = bloquear

    def exigir_nome():
        """O nome do staff é obrigatório (vai no comentário 'Bot - {inicial}' da GC).
        Vazio ou só espaços: marca o campo com erro, leva o foco até ele e devolve False."""
        if (val_nome.value or "").strip():
            return True
        val_nome.error_text = MSG_NOME_OBRIGATORIO
        val_nome.border_color = COLOR_DANGER
        try:
            val_nome.focus()
        except Exception:
            pass  # sem página montada (testes) o foco não se aplica
        mostrar_aviso(MSG_NOME_OBRIGATORIO, COLOR_DANGER)
        return False

    def exigir_data():
        """A data precisa ser um dia real no formato dd/mm/aaaa (o robô busca os reports por ela)."""
        texto = (val_data.value or "").strip()
        try:
            datetime.strptime(texto, "%d/%m/%Y")
            val_data.error_text = None
            return True
        except ValueError:
            val_data.error_text = "Use dd/mm/aaaa"
            mostrar_aviso("Data inválida: use o formato dd/mm/aaaa (ex.: 13/10/2026).", COLOR_DANGER)
            return False

    def _limpar_erro_data(e=None):
        if val_data.error_text:
            val_data.error_text = None
            _atualizar_campo(val_data)

    def _atualizar_campo(c):
        try:
            c.update()
        except Exception:
            pass  # fora da página (testes)

    def _pode_iniciar():
        if not exigir_nome():
            return False
        if not exigir_data():
            return False
        if not val_inicial.value:
            mostrar_aviso("Preencha o nome e a inicial do staff antes de iniciar.", COLOR_DANGER)
            return False
        if rp_ui.ocupado():
            mostrar_aviso("O Devolver RP está em uso. Aguarde terminar antes de iniciar a triagem.", COLOR_WARN)
            return False
        return True

    def _iniciar(modo):
        rp_ui.fechar_navegador()   # o navegador do RP usa o mesmo perfil da triagem

        resultados_globais.clear()
        dados_analise.clear()
        paineis.clear()
        estado_detalhe["chave"] = None
        txt_logs.controls.clear()
        atualizar_contadores()
        renderizar_lista()

        nonlocal total_encontrados_sessao
        total_encontrados_sessao = 0
        estado_total["encontrados"] = 0
        estado_prog.update(feitos=0, total=0)
        selecao["id"] = None
        mostrar_aviso_login(False)
        progresso.value = None
        definir_estado("Iniciando", COLOR_BRAND, "Abrindo o navegador e verificando seu login.")

        btn_init.text = "Em andamento"
        btn_init.tooltip = "A triagem está em andamento"
        btn_init.disabled = True
        btn_analisar.disabled = True
        btn_init.visible = btn_analisar.visible = False   # em execução só há Pausar e Parar, no mesmo lugar
        btn_pause.disabled = False
        btn_stop.disabled = False
        btn_pause.visible = btn_stop.visible = True     # só aparecem enquanto há execução
        faixa_estado.visible = True
        analisados.clear()
        placar_validos.visible = placar_invalidos.visible = modo != "analisar"
        _bloquear_setup(True)
        page.update()

        qtd = int(val_qtd.value.strip()) if val_qtd.value.strip().isdigit() else None

        nonlocal worker_ativo
        if modo != "analisar":      # quem limpou o dia: registra o início na nuvem da equipe (se este PC estiver conectado)
            execucao_ativa["dados"] = execucoes_equipe.iniciar(val_data.value.strip())
        worker_ativo = BotWorker(
            config_data, val_nome.value.strip(), val_inicial.value.strip(), val_data.value.strip(),
            val_nav.value, "auto" in val_modo.value.lower(), qtd, fila_eventos,
            headless=cfg_fantasma.value, zona_teste=False, **({"modo": "analisar"} if modo == "analisar" else {}),
        )
        worker_ativo.start()

    def iniciar_triagem(e):
        """Botão Limpar: o fluxo de sempre (invalida, notifica e lista)."""
        if _pode_iniciar():
            esconder_decisao_dia()
            _iniciar("limpar")

    def iniciar_analise(e, forcar=False):
        """Botão Analisar: só lê e lista os reports, sem invalidar nada. Antes avisa se o dia já foi limpo
        por este software; o aviso só informa ("Analisar mesmo assim" continua disponível)."""
        if not _pode_iniciar():
            return
        if not forcar:
            limpeza = ultima_limpeza_completa(_tf.BotWorker._pasta_logs(config_data), val_data.value.strip())
            mostrar_aviso_dia(limpeza)
            if limpeza is None:
                return   # espera a escolha: Limpar agora | Analisar mesmo assim
        esconder_decisao_dia()
        _iniciar("analisar")

    def toggle_pausa(e):
        if not worker_ativo: return
        if not worker_ativo._pausar.is_set():
            worker_ativo.retomar()
            btn_pause.text = "Pausar"
            btn_pause.icon = ft.Icons.PAUSE_ROUNDED
            definir_estado("Em execução", COLOR_BRAND)
        else:
            worker_ativo.pausar()
            btn_pause.text = "Retomar"
            btn_pause.icon = ft.Icons.PLAY_ARROW_ROUNDED
            definir_estado("Pausado", COLOR_WARN, "A triagem está pausada. Clique em Retomar para continuar.", ft.Icons.PAUSE_ROUNDED)
        page.update()

    def parar_triagem(e):
        if worker_ativo: worker_ativo.parar()
        btn_pause.disabled = True
        btn_stop.disabled = True
        definir_estado("Parando", COLOR_WARN, "Terminando o report atual.", ft.Icons.STOP_ROUNDED)
        page.update()

    parar_poll = threading.Event()      # só os testes usam: no app o laço roda até fechar (daemon)

    def _poll_backend():
        nonlocal total_encontrados_sessao
        ultimo_update = 0.0
        while not parar_poll.is_set():
            try:
                ev = fila_eventos.get_nowait()
                tipo = ev[0]

                if tipo == "log":
                    add_log(ev[1])
                elif tipo == "total_encontrado":
                    total_encontrados_sessao = ev[1]
                    estado_total["encontrados"] = ev[2] if len(ev) > 2 else ev[1]
                    estado_prog.update(feitos=0, total=ev[1])
                    atualizar_chips()
                    progresso.value = 0
                    definir_estado("Em execução", COLOR_BRAND, f"{total_encontrados_sessao} reports na fila")
                elif tipo == "contador":
                    if total_encontrados_sessao > 0:
                        progresso.value = ev[1] / total_encontrados_sessao
                    lbl_detalhe.value = f"{ev[1]} de {total_encontrados_sessao} processados"
                    lbl_detalhe.visible = True
                    estado_prog["feitos"] = ev[1]
                    atualizar_fino()
                elif tipo == "dados_report":
                    pagina_do = str((ev[2] or {}).get("report_id_pagina") or "")
                    if pagina_do and pagina_do != str(ev[1]):
                        # a página lida era de OUTRO report: esses jogadores/partida não são deste; não entram na Análise
                        add_log(f"⚠ Os dados lidos para o report #{ev[1]} são da página #{pagina_do}; não usei na Análise.")
                    else:
                        dados_analise[ev[1]] = ev[2]
                        # nick já na chegada do report (o mais recente é lido primeiro; cache por ID evita repetir)
                        for jid_sem_nick in analise_painel.ids_sem_nick(ev[2]):
                            leitor_nick.servico.pedir(jid_sem_nick, lambda info: None)
                elif tipo == "processando":
                    processando["id"] = ev[1]
                    renderizar_lista(pagina=False)   # o lote do poller atualiza a triagem; sem page.update no caminho quente
                elif tipo == "resultado":
                    rid, st, prv, desc = ev[1], ev[2], ev[3], ev[4]
                    if processando["id"] == rid:
                        processando["id"] = None
                    resultados_globais.append([rid, st, prv, "", desc, ev[5] if len(ev) > 5 else "", ev[6] if len(ev) > 6 else "", ev[7] if len(ev) > 7 else None])
                    atualizar_contadores(pagina=False)
                    renderizar_card()
                elif tipo == "fim":
                    processando["id"] = None
                    if execucao_ativa["dados"]:     # 'completo' só se o dia inteiro foi tratado (sem parada antes do fim)
                        execucoes_equipe.concluir(execucao_ativa["dados"], ev[1], not (len(ev) > 3 and ev[3]))
                        execucao_ativa["dados"] = None
                    btn_init.text = "Limpar"
                    btn_init.tooltip = "Limpa o dia: invalida duplicados, hack e smurf e lista os reports"
                    btn_init.disabled = False
                    btn_analisar.disabled = False
                    btn_init.visible = btn_analisar.visible = True
                    btn_pause.disabled = True
                    btn_stop.disabled = True
                    btn_pause.visible = btn_stop.visible = False
                    _bloquear_setup(False)
                    progresso.value = 1
                    mostrar_aviso_login(False)
                    encontrados_fim = ev[2] if len(ev) > 2 and ev[2] else estado_total["encontrados"]
                    estado_total["encontrados"] = max(estado_total["encontrados"], encontrados_fim or 0)
                    parcial = texto_parada(ev[1], estado_total["encontrados"], ev[3] if len(ev) > 3 else "")
                    estado_prog.update(feitos=ev[1], total=estado_total["encontrados"] or ev[1])
                    atualizar_chips()
                    if parcial:
                        definir_estado("Triagem parcial", COLOR_WARN, parcial, ft.Icons.WARNING_AMBER_ROUNDED)
                        add_log(f"⚠ {parcial}")
                        mostrar_aviso(parcial, COLOR_WARN)
                    else:
                        definir_estado("Triagem concluída", COLOR_SUCCESS, "")
                        mostrar_aviso("Triagem concluída")
                    atualizar_estatisticas()
                elif tipo == "notificar":
                    disparar_notificacao(ev[1], ev[2])
                elif tipo == "login_necessario":
                    definir_estado("Aguardando seu login", COLOR_WARN, "O robô continua sozinho assim que o login for concluído.", ft.Icons.LOGIN_ROUNDED)
                    mostrar_aviso_login(True)
                elif tipo == "login_ok":
                    definir_estado("Login confirmado", COLOR_BRAND, "Voltando ao modo fantasma.")
                    mostrar_aviso_login(False)
                elif tipo == "pedir_ok_manual":
                    abrir_modal_login(f"Valide o report #{ev[1]} manualmente no navegador e confirme aqui.", ev[2], ev[3])
                # lote: só atualiza a tela quando a fila esvaziou ou a cada 250 ms (nada de um update por evento)
                if fila_eventos.empty() or time.monotonic() - ultimo_update > 0.25:
                    if tipo == "fim":
                        page.update()            # fim da rodada: também as estatísticas do Histórico
                    else:
                        _atualizar_tela_triagem()
                    ultimo_update = time.monotonic()
            except queue.Empty:
                pass
            except Exception:
                # Um erro em um evento não pode parar a atualização da interface.
                traceback.print_exc()
            if fila_eventos.empty():
                parar_poll.wait(0.1)   # só espera quando não há nada pendente (antes: 0,1 s depois de CADA evento)

    _thread_poll = threading.Thread(target=_poll_backend, daemon=True)
    _thread_poll.start()

    def _encerrar_poll():
        """Só os testes usam: para o laço e espera ele sair (nenhum evento em andamento mexe na tela depois)."""
        parar_poll.set()
        if _thread_poll is not threading.current_thread():
            _thread_poll.join(5)

    # ==========================================
    # PÁGINA: TRIAGEM (barra de comando, estado, lista e detalhe)
    # ==========================================
    def _cabecalho_pagina(titulo, subtitulo, acoes=None):
        return ft.Row([
            ft.Column([
                ft.Text(titulo, size=22, weight=ft.FontWeight.BOLD, color=TEXT_MAIN),
                ft.Text(subtitulo, size=13, color=TEXT_MUTED),
            ], spacing=2),
            ft.Row(acoes or [], spacing=8),
        ], alignment=ft.MainAxisAlignment.SPACE_BETWEEN, vertical_alignment=ft.CrossAxisAlignment.START)

    def _estilo_contorno(cor):
        return ft.ButtonStyle(color=cor, shape=ft.RoundedRectangleBorder(radius=10), side=ft.BorderSide(1, BORDER_COLOR),
                              padding=ft.padding.symmetric(horizontal=16, vertical=12))

    # Duas ações principais, ambas preenchidas: Analisar (azul de destaque) e Limpar (claro).
    # Pausar/Parar só aparecem quando há execução.
    _forma_botao = ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=10), padding=ft.padding.symmetric(horizontal=20, vertical=12))
    btn_init = ft.ElevatedButton("Limpar", icon=ft.Icons.CLEANING_SERVICES_ROUNDED, on_click=iniciar_triagem,
                                 tooltip="Limpa o dia: invalida duplicados, hack e smurf e lista os reports",
                                 height=48, width=168, bgcolor=COLOR_PRIMARY_BTN, color=BG_BASE, style=_forma_botao)
    btn_analisar = ft.ElevatedButton("Analisar", icon=ft.Icons.FACT_CHECK_ROUNDED, on_click=iniciar_analise,
                                     tooltip="Só lê e lista os reports do dia, sem invalidar nada, e abre a análise",
                                     height=48, width=168, bgcolor=COLOR_ACCENT, color=BG_BASE, style=_forma_botao)
    btn_pause = ft.OutlinedButton("Pausar", icon=ft.Icons.PAUSE_ROUNDED, disabled=True, on_click=toggle_pausa, tooltip="Pausa ou retoma o robô",
                                  height=48, visible=False, style=_estilo_contorno(COLOR_WARN))
    btn_stop = ft.OutlinedButton("Parar", icon=ft.Icons.STOP_ROUNDED, disabled=True, on_click=parar_triagem, tooltip="Interrompe a triagem após o report atual",
                                 height=48, visible=False, style=_estilo_contorno(COLOR_DANGER))

    def _campo_linha(rotulo, controle, peso):
        controle.label = rotulo
        controle.expand = peso
        return controle

    # Cabeçalho recolhível: recolhido, os campos viram um resumo de uma linha, o aviso do dia vira um selo e a
    # faixa de progresso perde o texto de resumo; os botões Limpar/Analisar continuam à mão (formato compacto).
    resumo_fino = ft.Text("", size=13, color=TEXT_MAIN, expand=True, visible=False, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS)
    icone_selo_dia = ft.Icon(ft.Icons.EVENT_AVAILABLE_ROUNDED, size=18, color=COLOR_WARN)
    txt_selo_dia = ft.Text("", size=12, color=COLOR_WARN, no_wrap=True)
    # Situação do dia ao lado da data (no lugar da caixa amarela): "Ainda não limpo" / "Já limpo", só aparece depois de Analisar.
    selo_dia = ft.Container(content=ft.Row([icone_selo_dia, txt_selo_dia], spacing=6, tight=True), visible=False,
                            padding=ft.padding.symmetric(horizontal=6), tooltip="")
    # O cabeçalho já é enxuto (data + ações): sem botão de recolher na tela, a função continua existindo.
    btn_cabecalho = ft.IconButton(icon=ft.Icons.KEYBOARD_ARROW_UP_ROUNDED, icon_size=22, icon_color=TEXT_MUTED, visible=False,
                                  tooltip="Recolher o cabeçalho", on_click=lambda e: recolher_cabecalho(not estado_cab["recolhido"]))
    row_nome = _campo_linha("Nome", val_nome, 2)
    row_nome.visible = not nome_equipe          # o nome já veio da conexão com a equipe: só pergunta se ainda não se conhece
    val_modo.visible = False                    # modo é sempre Automático

    # 1) Barra de comando: os três campos da triagem e as ações, numa linha só.
    barra_comando = ft.Container(
        content=ft.Row([
            ft.Container(_campo_linha("Data para limpar", val_data, None), width=190),
            selo_dia,
            row_nome,
            resumo_fino,
            ft.Container(expand=True),
            btn_pause,
            btn_stop,
            btn_init,
            btn_analisar,
            btn_cabecalho,
        ], spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER),
        bgcolor=BG_SURFACE, padding=ft.padding.symmetric(horizontal=16, vertical=12), border_radius=14,
    )

    # 1b) Aviso de dia limpo (só informa): aparece ao clicar em Analisar.
    txt_aviso_dia = ft.Text("", size=13, color=TEXT_MAIN, expand=True)
    btn_limpar_agora = ft.FilledButton("Limpar agora", on_click=lambda e: iniciar_triagem(e), bgcolor=COLOR_PRIMARY_BTN, color=BG_BASE)
    btn_analisar_assim = ft.OutlinedButton("Analisar mesmo assim", on_click=lambda e: iniciar_analise(e, forcar=True),
                                           style=_estilo_contorno(TEXT_MAIN))
    icone_aviso_dia = ft.Icon(ft.Icons.EVENT_AVAILABLE_ROUNDED, size=22, color=COLOR_WARN)
    aviso_dia_box = ft.Container(
        visible=False,
        content=ft.Row([icone_aviso_dia, txt_aviso_dia, btn_limpar_agora, btn_analisar_assim],
                       spacing=12, vertical_alignment=ft.CrossAxisAlignment.CENTER),
        bgcolor=BG_CARD, border=ft.border.all(1, COLOR_WARN), border_radius=12, padding=ft.padding.symmetric(horizontal=18, vertical=12),
    )

    def mostrar_aviso_dia(limpeza):
        aviso_dia["texto"] = analise_report.texto_aviso_dia(limpeza, val_data.value.strip())
        txt_aviso_dia.value = aviso_dia["texto"]
        limpo = limpeza is not None
        aviso_dia_box.border = ft.border.all(1, COLOR_SUCCESS if limpo else COLOR_WARN)
        icone_aviso_dia.color = COLOR_SUCCESS if limpo else COLOR_WARN
        btn_limpar_agora.visible = btn_analisar_assim.visible = not limpo
        txt_selo_dia.value = "Dia já limpo" if limpo else "Dia ainda não limpo"
        txt_selo_dia.color = COLOR_SUCCESS if limpo else COLOR_WARN
        aplicar_cabecalho()

    def esconder_decisao_dia():
        btn_limpar_agora.visible = btn_analisar_assim.visible = False
        if not aviso_dia["texto"]:
            aviso_dia_box.visible = False
        aplicar_cabecalho()

    def aplicar_cabecalho():
        """Mostra o cabeçalho completo ou a barra fina, conforme `estado_cab`."""
        rec = estado_cab["recolhido"]
        for campo in (val_data,):
            campo.visible = not rec
        row_nome.visible = not rec and not _nome_da_equipe()
        resumo_fino.visible = rec
        resumo_fino.value = " · ".join(t for t in ((val_nome.value or "").strip(), (val_data.value or "").strip(), val_modo.value or "") if t)
        for b, larg in ((btn_init, 160), (btn_analisar, 160)):
            b.width = larg if rec else 168
            b.height = 36 if rec else 48
        tem_aviso = bool(aviso_dia["texto"])
        decisao_pendente = bool(btn_limpar_agora.visible)
        # o aviso é um selo ao lado da data; só vira caixa quando ainda há uma decisão (botões) a tomar
        aviso_dia_box.visible = tem_aviso and decisao_pendente
        selo_dia.visible = tem_aviso and not decisao_pendente
        selo_dia.tooltip = aviso_dia["texto"]
        icone_selo_dia.color = icone_aviso_dia.color
        # o cartão de progresso vira uma linha: ícone + "Triagem parcial 0/33" (sem detalhe, placares, barra nem resumo)
        atualizar_fino()
        coluna_estado.visible = False      # uma linha só: "Em execução · 4 de 43" + barra fina (o detalhe fica na dica)
        lbl_fino.visible = True
        progresso.visible = True
        lbl_resumo.visible = False
        em_analise = contagens["analisar"] > 0
        placar_validos.visible = placar_invalidos.visible = not em_analise
        faixa_estado.padding = ft.padding.symmetric(horizontal=18, vertical=8)
        btn_cabecalho.icon = ft.Icons.KEYBOARD_ARROW_DOWN_ROUNDED if rec else ft.Icons.KEYBOARD_ARROW_UP_ROUNDED
        btn_cabecalho.tooltip = "Expandir o cabeçalho" if rec else "Recolher o cabeçalho"
        try:
            page.update()
        except Exception:
            pass

    def recolher_cabecalho(recolher, salvar=True):
        estado_cab["recolhido"] = bool(recolher)
        aplicar_cabecalho()
        if salvar:
            try:
                page.client_storage.set("toxi.cabecalho", "recolhido" if recolher else "completo")
            except Exception:
                pass  # sem armazenamento (teste/primeira execução): só vale nesta sessão

    # 2) Aviso de login: só aparece quando o robô pede login.
    aviso_login = ft.Container(
        visible=False,
        content=ft.Row([
            ft.Icon(ft.Icons.LOGIN_ROUNDED, color=COLOR_WARN, size=24),
            ft.Column([
                ft.Text("Login necessário na GC", size=14, weight=ft.FontWeight.BOLD, color=COLOR_WARN),
                ft.Text("Faça o login na janela do navegador que acabou de abrir. O robô continua sozinho depois e, no modo fantasma, esconde a janela de novo.",
                        size=12, color=TEXT_MAIN),
            ], spacing=2, expand=True),
        ], spacing=14, vertical_alignment=ft.CrossAxisAlignment.CENTER),
        bgcolor=BG_CARD, border=ft.border.all(1, COLOR_WARN), border_radius=12,
        padding=ft.padding.symmetric(horizontal=18, vertical=12),
    )

    def mostrar_aviso_login(ativo):
        aviso_login.visible = ativo

    # 3) Faixa de estado: o que o robô está fazendo e o placar Válidos x Inválidos.
    lbl_passou = ft.Text("0", size=22, weight=ft.FontWeight.BOLD, color=COLOR_SUCCESS)
    lbl_nao_passou = ft.Text("0", size=22, weight=ft.FontWeight.BOLD, color=COLOR_DANGER)
    lbl_resumo = ft.Text("", size=11, color=TEXT_MUTED, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS, visible=False,
                         tooltip="Válidos + inválidos + revisão + erros + sem processar = encontrados no dia")

    def _placar(titulo, valor, cor, dica, largura=110):
        return ft.Container(
            content=ft.Column([
                ft.Row([ft.Container(width=8, height=8, border_radius=4, bgcolor=cor), ft.Text(titulo, size=12, color=TEXT_MUTED)], spacing=6),
                valor,
            ], spacing=2),
            width=largura, tooltip=dica, padding=ft.padding.symmetric(horizontal=10, vertical=2),
        )

    placar_validos = _placar("Válidos", lbl_passou, COLOR_SUCCESS, "Reports que passaram")
    placar_invalidos = _placar("Inválidos", lbl_nao_passou, COLOR_DANGER, "Todos os reports invalidados pelo robô")
    coluna_estado = ft.Column([lbl_estado, lbl_detalhe], spacing=2, expand=True)
    # Em repouso a faixa some (menos ruído); aparece quando uma execução começa.
    faixa_estado = ft.Container(
        visible=False,
        content=ft.Column([
            ft.Row([
                icone_estado,
                coluna_estado,
                lbl_fino,
                placar_validos,
                placar_invalidos,
            ], spacing=14, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            progresso,
            lbl_resumo,
        ], spacing=10),
        bgcolor=BG_SURFACE, padding=ft.padding.symmetric(horizontal=18, vertical=12), border_radius=14,
    )

    # 4) Lista (esquerda, largura fixa) e detalhe do report selecionado (direita).
    secao_resultados = ft.Container(
        content=ft.Column([
            ft.Row([
                _rotulo_secao("Reports da sessão"),
                ft.IconButton(icon=ft.Icons.CHEVRON_LEFT_ROUNDED, icon_size=20, icon_color=TEXT_MUTED,
                              tooltip="Recolher a lista", on_click=lambda e: recolher_lista(True)),
            ], alignment=ft.MainAxisAlignment.SPACE_BETWEEN, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            linha_filtros,
            lista_resultados,
        ], spacing=12),
        width=400, bgcolor=BG_SURFACE, border_radius=14,
        padding=ft.padding.only(left=14, right=6, top=16, bottom=12),
    )

    # A lista desliza para a esquerda (largura animada); recolhida, sobra um selo fino com os números.
    LARGURA_LISTA = 400
    lista_wrap = ft.Container(content=secao_resultados, width=LARGURA_LISTA, clip_behavior=ft.ClipBehavior.HARD_EDGE,
                              animate=ft.Animation(240, ft.AnimationCurve.EASE_OUT))
    coluna_selo_analisados = ft.Column([
        ft.Divider(height=1, color=BORDER_COLOR), lbl_selo_analisados, ft.Text("analisados", size=10, color=TEXT_MUTED),
    ], spacing=2, horizontal_alignment=ft.CrossAxisAlignment.CENTER, visible=False)
    selo_lista = ft.Container(
        visible=False, width=72, bgcolor=BG_SURFACE, border_radius=14, ink=True, on_click=lambda e: recolher_lista(False),
        tooltip="Reabrir a lista de reports", padding=ft.padding.symmetric(horizontal=6, vertical=14),
        content=ft.Column([
            ft.Icon(ft.Icons.CHEVRON_RIGHT_ROUNDED, size=20, color=TEXT_MUTED),
            lbl_selo_total, ft.Text("reports", size=10, color=TEXT_MUTED), coluna_selo_analisados,
        ], spacing=2, horizontal_alignment=ft.CrossAxisAlignment.CENTER),
    )

    def recolher_lista(recolher):
        lista_wrap.width = 0 if recolher else LARGURA_LISTA
        selo_lista.visible = recolher
        page.update()

    detalhe_corpo = ft.ListView(expand=True, spacing=24, padding=ft.padding.symmetric(horizontal=24, vertical=16))

    def _bloco_info(rotulo, valor, cor=TEXT_MAIN):
        return ft.Column([
            _rotulo_secao(rotulo),
            ft.Text(str(valor) if valor not in (None, "") else "—", size=14, color=cor, selectable=True),
        ], spacing=6)

    def _consultar_nick(jid, entregar):
        """Nick pelo serviço em tempo real (navegador oculto reutilizado, cache, mais recente primeiro); falha vai ao log."""
        def _entregar(info):
            if info and info.get("erro"):
                add_log(f"⚠️ Não consegui ler o nick do jogador {jid} ({info['erro']}: {mascarar(str(info.get('detalhe') or ''))}). "
                        f"O ID fica na tela e eu tento de novo.")
            entregar(info)
        leitor_nick.servico.pedir(jid, _entregar)

    def _consultar_antecedentes(jid, entregar):
        """Punições e observações do jogador pelo MESMO navegador oculto do nick (cache, nick primeiro). Se falhar, o chip do
        cartão avisa ("Antecedentes indisponíveis: confira no admin"): sem linha de log, para não pesar o lote de reports."""
        leitor_nick.servico.pedir_antecedentes(jid, entregar)

    def _consultar_com_log(jid, entregar):
        """Leitura do nick/antecedentes com o motivo da falha no log da tela (antes a falha era silenciosa)."""
        def _entregar(info):
            if info and info.get("erro"):
                add_log(f"⚠️ Não consegui ler o jogador {jid} ({info['erro']}: {mascarar(str(info.get('detalhe') or ''))}). "
                        f"O ID fica na tela e eu tento de novo.")
            entregar(info)
        leitor_antecedentes.consultar(jid, _entregar)

    def _painel_analise(rid, res):
        """Painel (um por report) com as áreas `topo`, `corpo` e `rodape`."""
        if rid not in paineis:
            dados = dados_analise.get(rid) or {"provas": res[2], "id_partida": res[5] if len(res) > 5 else "", "jogadores": []}
            paineis[rid] = analise_painel.construir_painel(
                rid, dados, lambda: (val_inicial.value or "").strip(), estilo_campo, concluir_analise, aviso_dia["texto"],
                copiar=copiar_link, abrir=abrir_link, consultar=_consultar_com_log, consultar_nick=_consultar_nick,
                consultar_antecedentes=_consultar_antecedentes,
                abrir_report=lambda r=rid: abrir_report(r), copiar_url=lambda r=rid: copiar_url(r),
                ao_rolar=lambda chave: detalhe_corpo.scroll_to(key=chave, duration=240, curve=ft.AnimationCurve.EASE_OUT),
                simplificado=analise_painel.ANALISE_SIMPLIFICADA)
        return paineis[rid]

    def _detalhe_erro_seguro(exc):
        texto = mascarar(f"{type(exc).__name__}: {exc}")
        texto = re.sub(r"[\w.+-]+@[\w-]+(\.[\w-]+)+", "***", texto)     # e-mails
        return texto[:200]

    def _montar_painel_seguro(rid, res):
        """Monta o painel; se algo falhar, mostra o erro de forma legível (nunca uma área vazia) e devolve None."""
        try:
            return _painel_analise(rid, res)
        except Exception as exc:
            paineis.pop(rid, None)
            # a exceção pode trazer dados do report (e-mail, link, token) ou caminhos locais: mascara e limita antes de
            # mostrar na tela e no painel de atividade (que não passam pela máscara do log de arquivo)
            detalhe = _detalhe_erro_seguro(exc)
            add_log(f"❌ Não foi possível montar a análise do report #{rid}: {detalhe}")
            _fixar_painel(None)
            detalhe_corpo.controls = [_estado_vazio(
                "Não foi possível montar a análise deste report",
                f"{detalhe}. Selecione outro report ou tente de novo.", ft.Icons.ERROR_OUTLINE_ROUNDED)]
            return None

    def _fixar_painel(painel):
        """Topo e rodapé do painel ficam fora da rolagem (o botão final e o motivo sempre à vista)."""
        topo_slot.content, topo_slot.visible = (painel.topo, True) if painel is not None else (None, False)
        rodape_slot.content, rodape_slot.visible = (painel.rodape, True) if painel is not None else (None, False)

    def copiar_link(texto):
        page.set_clipboard(texto)
        mostrar_aviso("Link copiado", COLOR_BRAND)

    def abrir_link(url):
        page.launch_url(url)   # navegador padrão do PC

    def _avancar_para_proximo(report_id):
        """Report concluído: o detalhe passa sozinho para o próximo de baixo ainda não analisado (sem clique).
        Só avança se o concluído ainda é o que está na tela (se o staff já abriu outro, não o tira dali)."""
        itens = _itens_filtrados()
        ids = [r[0] for r in itens]
        na_tela = selecao["id"] if selecao["id"] is not None else (resultados_globais[-1][0] if resultados_globais else None)
        if report_id not in ids or na_tela != report_id:
            return
        proximo = next((r[0] for r in itens[ids.index(report_id) + 1:] if r[0] not in analisados), None)
        if proximo is None:
            return
        selecionar_report(proximo)
        entrada = cards.get(proximo)
        if entrada is not None:
            try:
                lista_resultados.scroll_to(key=f"card-{proximo}", duration=250)
            except Exception:
                pass   # rolagem é só conforto (fora da página, testes)

    aplicando = set()                   # sem confirmação antes, é isto que impede o duplo clique de punir duas vezes
    trava_aplicando = threading.Lock()

    def _resolver_incertas(p, pendentes):
        """Trava G3: há ação deste report sem resultado confirmado (uma aplicação parou no meio). O staff confere no site e
        diz se foi aplicada; só depois disso o Concluir volta a aplicar. Pede confirmação antes de gravar a decisão."""
        nomes = p.get("nomes") or {}

        def _rotulo(conta):
            """Quem é a ação, para o staff: o nick do jogador; sem nick, o ID. Só para a TELA: nunca vai para log."""
            if conta == classico.CONTA_REPORT:
                return "Resultado do report"
            nick = str((nomes.get(str(conta)) or {}).get("nick") or "").strip()
            return nick or f"ID {conta}"

        def _fechar(e=None):
            dlg.open = False
            page.update()

        def _reabrir():
            """Depois de cada decisão, o diálogo mostra só o que ainda está pendente."""
            try:
                restantes = classico.incertas(p["report_id"])
            except classico.Recusado as exc:
                add_log(f"❌ Report #{p['report_id']}: {exc}")
                return
            if restantes:
                _resolver_incertas(p, restantes)
            else:
                add_log(f"✅ Report #{p['report_id']}: nenhuma ação pendente. Clique em Concluir de novo.")

        def _decidir(pend, aplicada):
            """Uma ação, uma decisão, com confirmação. Nunca libera outra junto."""
            texto = "foi aplicada" if aplicada else "não foi aplicada"

            def _gravar(e=None):
                conf.open = False
                try:
                    classico.resolver(p["report_id"], pend["id"], aplicada)
                    if aplicada and pend["conta"] != classico.CONTA_REPORT:
                        # já aplicada: o Concluir não pode puni-la de novo (quem já recebeu neste report não repete)
                        acao = next((j.get("acao") for j in p.get("jogadores", [])
                                     if str(j.get("id")) == str(pend["conta"])), None)
                        punicoes_aplicadas.registrar(p["report_id"], str(pend["conta"]),
                                                     aplicar_punicoes._rotulo_acao(acao) if acao is not None else "Aplicada",
                                                     quem=(val_nome.value or "").strip())
                    add_log(f"✅ Report #{p['report_id']}: uma ação resolvida pelo staff.")
                except classico.Recusado as exc:
                    add_log(f"❌ Report #{p['report_id']}: {exc}")
                _fechar()
                _reabrir()

            conf = ft.AlertDialog(modal=True, bgcolor=BG_SURFACE, shape=ft.RoundedRectangleBorder(radius=12),
                                  title=ft.Text("Confirma?", weight=ft.FontWeight.BOLD),
                                  content=ft.Text(f"{_rotulo(pend['conta'])}: você conferiu no site que {texto}?",
                                                  size=13, color=TEXT_MAIN),
                                  actions=[ft.TextButton("Voltar", on_click=lambda e: (setattr(conf, "open", False), page.update())),
                                           ft.FilledButton("Confirmar", on_click=_gravar)])
            page.open(conf)

        linhas = []
        for pend in pendentes:
            if pend.get("do_classico"):
                linhas.append(ft.Row([
                    ft.Text(f"{_rotulo(pend['conta'])}: sem resultado confirmado", size=13, color=TEXT_MAIN, expand=True),
                    ft.TextButton("foi aplicada", on_click=lambda e, x=pend: _decidir(x, True)),
                    ft.TextButton("não foi", on_click=lambda e, x=pend: _decidir(x, False)),
                ], spacing=4))
            else:   # feita pelo app novo: este Clássico não decide; o staff resolve lá
                linhas.append(ft.Text(f"{_rotulo(pend['conta'])}: resolva no app novo", size=13, color=COLOR_DANGER))
        dlg = ft.AlertDialog(modal=True, bgcolor=BG_SURFACE, shape=ft.RoundedRectangleBorder(radius=12),
                             title=ft.Text("Conferir no site", weight=ft.FontWeight.BOLD),
                             content=ft.Column([ft.Text("Uma aplicação anterior parou no meio. Confira cada ação no site. "
                                                        "Nada será aplicado antes disso.", size=13, color=TEXT_MAIN)]
                                               + linhas, spacing=8, tight=True, width=520),
                             actions=[ft.TextButton("Fechar", on_click=_fechar)])
        page.open(dlg)

    def concluir_analise(p):
        """Concluir: aplica direto, sem perguntar, e mostra só o andamento. Quem já recebeu neste report não é punido de
        novo e, se a etapa anterior falhou, concluir outra vez grava só o que faltou. Sem nada a aplicar, só marca analisado."""
        id_report = str(p["report_id"])

        def _fechar(e=None):
            dlg.open = False
            page.update()

        def _marcar_analisado():
            analisados.add(p["report_id"])
            atualizar_contadores()
            renderizar_lista()
            _avancar_para_proximo(p["report_id"])

        def _liberar():
            with trava_aplicando:
                aplicando.discard(id_report)

        aplicavel = bool(p.get("aplicavel"))
        # Inválido/Insuficiente não tem alvo, mas tem resultado a gravar no report: segue para a aplicação
        if not aplicavel or (not aplicar_punicoes.alvos_da_aplicacao(p) and not p.get("resultado_sem_punicao")):
            add_log(f"✅ Report #{p['report_id']} concluído: nada a aplicar.")
            _marcar_analisado()
            return
        try:
            pendentes = classico.incertas(p["report_id"])
        except classico.Recusado:
            pendentes = []   # registro ilegível: a própria aplicação recusa logo abaixo, com a mesma mensagem
        if pendentes:
            _resolver_incertas(p, pendentes)
            return
        with trava_aplicando:
            if id_report in aplicando:
                return
            aplicando.add(id_report)

        dlg = ft.AlertDialog(modal=True, bgcolor=BG_SURFACE, shape=ft.RoundedRectangleBorder(radius=12),
                             title=ft.Text(f"Gravando «{p['resultado_sem_punicao']}» no report…"
                                           if p.get("resultado_sem_punicao") else "Aplicando punições…",
                                           weight=ft.FontWeight.BOLD))
        cabeca = ft.Text("", size=13, color=TEXT_MAIN, weight=ft.FontWeight.BOLD)
        erro_resultado = False
        try:
            grava = aplicar_punicoes.resultado_do_report(p)
        except aplicar_punicoes.ErroAplicacao:
            grava = None        # `executar` recusa o mesmo erro logo abaixo e a mensagem aparece na tela
            erro_resultado = True
        ja_aplicados = aplicar_punicoes.repetidos(p)
        p_aplicar = aplicar_punicoes.marcar_ja_aplicados(p)
        if not grava and not erro_resultado and not aplicar_punicoes.alvos_da_aplicacao(p_aplicar):
            # todos já receberam neste report e não há resultado a gravar: antes o Concluir dava erro e o report nunca
            # saía da lista
            _liberar()
            add_log(f"✅ Report #{p['report_id']} concluído: todos já receberam a punição neste report.")
            _marcar_analisado()
            return
        ids_alerta = set(aplicar_punicoes.jogadores_alerta(p_aplicar))
        status = {jid: ft.Text(f"Jogador {jid}: aguardando", size=13, color=TEXT_MUTED)
                  for jid, _ in aplicar_punicoes.alvos_da_aplicacao(p_aplicar)}
        if grava and id_report not in status:
            status[id_report] = ft.Text(f"Resultado e comentário do report #{id_report}: aguardando", size=13, color=TEXT_MUTED)
        avisos = [ft.Text(f"Jogador {jid}: já recebeu {info['acao']} neste report ({info['quando']}). Não será punido de novo.",
                          size=13, color=TEXT_MUTED) for jid, info in ja_aplicados.items()]
        admin_id = ""
        try:
            from modulos.garga.core import load_local_prefs
            admin_id = str((load_local_prefs() or {}).get("admin_id", ""))
        except Exception:
            pass

        def _ao_evento(ev):
            tipo = ev[0]
            if tipo == "alvo" and ev[1] in status:
                _, jid, estado, detalhe = ev
                if jid == id_report and jid not in ids_alerta and grava:
                    nome_item, ok = f"Resultado e comentário do report #{jid}", "salvos na GC ✅"
                else:
                    eh_denunciante = aplicar_punicoes.reportante_a_avisar(p_aplicar) == jid
                    nome_item = f"Denunciante {jid}" if eh_denunciante else f"Jogador {jid}"
                    ok = "alerta enviado ✅" if jid in ids_alerta else "punição aplicada ✅"
                rotulo = {"pendente": "aguardando", "executando": "aplicando…",
                          "concluido": ok,
                          "ignorado": f"ignorado ({detalhe})", "falhou": f"FALHOU ({detalhe})",
                          "interrompido": "interrompido"}.get(estado, estado)
                status[jid].value = f"{nome_item}: {rotulo}"
                status[jid].color = {"concluido": COLOR_SUCCESS, "falhou": COLOR_DANGER, "ignorado": COLOR_WARN}.get(estado, TEXT_MAIN)
            elif tipo == "pedir_login":
                cabeca.value = "A sessão expirou: faça o login no navegador que abriu. A aplicação continua sozinha depois."
            elif tipo == "registro_salvo":
                try:
                    pass   # a nuvem é gravada pelo motor (com report, partida, reportante, nível e quem operou)
                except Exception:
                    pass
            elif tipo == "erro":
                cabeca.value = f"Erro: {ev[1]}"
                cabeca.color = COLOR_DANGER
                add_log(f"❌ Erro na aplicação do report #{p['report_id']}: {ev[1]}")
                _terminou()
            elif tipo == "fim_ban":
                _terminou()
            page.update()

        def _abrir_devolver_rp(pid):
            _fechar()
            ctx.navegar("toxi.rp_partida")
            rp_ui.abrir_partida(pid, p.get("nomes") or {})

        def _terminou():
            _liberar()
            if all(("✅" in t.value) for t in status.values()):
                cabeca.value = "Tudo foi aplicado."
                cabeca.color = COLOR_SUCCESS
                add_log(f"⚖️ Análise do report #{p['report_id']}: punições aplicadas.")
                _marcar_analisado()
                partida_rp = aplicar_punicoes.partida_para_devolver_rp(p)
                if partida_rp and ctx is not None and getattr(ctx, "navegar", None):
                    # antijogo: oferece devolver os pontos da partida (abre o Devolver RP já nela, com nick e ID de cada um)
                    cabeca.value = f"Tudo foi aplicado. Antijogo na partida #{partida_rp}: quer devolver os pontos dela?"
                    dlg.actions = [ft.TextButton("Agora não", on_click=_fechar),
                                   ft.FilledButton("Devolver pontos da partida", icon=ft.Icons.UNDO_ROUNDED,
                                                   on_click=lambda e, pid=partida_rp: _abrir_devolver_rp(pid))]
                    return
                # deu tudo certo: o aviso fecha sozinho para o fluxo seguir sem clique (se falhar, fica aberto)
                threading.Timer(1.2, _fechar).start()
            else:
                cabeca.color = COLOR_DANGER
                cabeca.value = cabeca.value or "Algumas punições não foram aplicadas. Confira no site antes de repetir."
                add_log(f"⚠️ Análise do report #{p['report_id']}: aplicação incompleta.")
            dlg.actions = [ft.TextButton("Ver logs", on_click=lambda e: abrir_log_garga()),
                           ft.TextButton("Fechar", on_click=_fechar)]

        def _cartao_status(t):
            return ft.Container(t, bgcolor=BG_CARD, border_radius=8, border=ft.border.all(1, BORDER_COLOR),
                                padding=ft.padding.symmetric(horizontal=12, vertical=8))

        dlg.content = ft.Column([cabeca] + avisos + [_cartao_status(t) for t in status.values()], spacing=8, tight=True, width=520)
        dlg.actions = []
        page.open(dlg)
        add_log(f"⚖️ Aplicando as punições do report #{p['report_id']} (cartão/ban de verdade).")
        try:
            p_aplicar["url_report"] = _url_report(p["report_id"])
            aplicar_punicoes.executar(p_aplicar, _ao_evento, admin_id=admin_id, invisivel=bool(cfg_fantasma.value),
                                      staff=(val_nome.value or "").strip())
        except Exception as exc:    # qualquer erro aqui precisa aparecer: o diálogo é modal e sem isso ficaria sem botão
            _liberar()
            cabeca.value, cabeca.color = str(exc) or type(exc).__name__, COLOR_DANGER
            add_log(f"❌ Report #{p['report_id']}: nada foi aplicado ({cabeca.value}).")
            dlg.actions = [ft.TextButton("Ver logs", on_click=lambda e: abrir_log_garga()),
                           ft.TextButton("Fechar", on_click=_fechar)]
            page.update()

    estado_detalhe = {"chave": None}

    def _alvo_do_detalhe():
        """Report que o painel deve mostrar e a chave que diz se o painel mudou (leitura só, sem trava)."""
        res = None
        if selecao["id"] is not None:
            res = next((r for r in resultados_globais if r[0] == selecao["id"]), None)
        if res is None and resultados_globais:
            res = resultados_globais[-1]
        # Cada report novo que o robô lê refazia o painel que o staff estava usando: o clique numa punição caía no meio
        # da troca e se perdia ("às vezes muda, às vezes não"). Quando nada do report mostrado mudou, não se mexe nele.
        chave = (res[0], str(res[1]), res[0] in dados_analise) if res is not None else None
        return res, chave

    def renderizar_detalhe(forcar=True):
        if not forcar:
            _, chave = _alvo_do_detalhe()
            if chave is not None and chave == estado_detalhe["chave"]:
                return                     # caminho quente do poller: nada mudou, nem espera a trava
        with trava_painel:
            _renderizar_detalhe(forcar)

    def _renderizar_detalhe(forcar):
        res, chave = _alvo_do_detalhe()
        if not forcar and chave is not None and chave == estado_detalhe["chave"]:
            return
        estado_detalhe["chave"] = chave
        _fixar_painel(None)
        if res is None:
            detalhe_corpo.controls = [_estado_vazio(
                "Nenhum report selecionado",
                "Clique em um report na lista para ver resultado, motivo e provas.",
                ft.Icons.TOUCH_APP_ROUNDED,
            )]
            return
        rid, status, provas, desc = res[0], res[1], res[2], res[4]
        if str(status).startswith("Para analisar"):
            painel = _montar_painel_seguro(rid, res)
            if painel is None:
                return
            _fixar_painel(painel)
            detalhe_corpo.controls = [painel.corpo]
            return
        def _linha_principal(original):
            """Duplicado: mostra qual é o report principal e deixa abrir/ver para conferir."""
            if not original:
                return []
            na_lista = any(str(r[0]) == str(original) for r in resultados_globais)
            return [ft.Container(bgcolor=BG_INPUT, border_radius=8, padding=ft.padding.symmetric(horizontal=12, vertical=8),
                                 content=ft.Row([
                ft.Text("Duplicado do principal", size=12, color=TEXT_MUTED),
                ft.Text(f"#{original}", size=15, weight=ft.FontWeight.BOLD, color=TEXT_MAIN, selectable=True, expand=True),
                *([ft.TextButton("Ver aqui", on_click=lambda e: selecionar_report(str(original)),
                                 tooltip="Mostra o principal na lista desta limpeza")] if na_lista else []),
                ft.TextButton("Abrir na GC", icon=ft.Icons.OPEN_IN_NEW_ROUNDED, on_click=lambda e: abrir_report(original),
                              tooltip="Abre o report principal no navegador para conferir"),
            ], spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER))]

        analisavel = rid in dados_analise   # já limpo e lido: a Análise usa só os dados em memória
        partida = res[5] if len(res) > 5 else ""
        nick = res[6] if len(res) > 6 else ""
        original = res[7] if len(res) > 7 else None
        passou = categoria(status) == "valido"
        cor_grupo = COLOR_SUCCESS if passou else COLOR_DANGER

        cabeca = ft.Row([
            ft.Text(f"#{rid}", size=26, weight=ft.FontWeight.BOLD, color=TEXT_MAIN, selectable=True, expand=True),
        ], vertical_alignment=ft.CrossAxisAlignment.CENTER)

        acoes = ft.Row([
            ft.OutlinedButton("Abrir na GC", icon=ft.Icons.OPEN_IN_NEW_ROUNDED, on_click=lambda e: abrir_report(rid),
                              tooltip="Abre este report no navegador", style=_estilo_contorno(COLOR_BRAND)),
            ft.OutlinedButton("Copiar URL", icon=ft.Icons.CONTENT_COPY_ROUNDED, on_click=lambda e: copiar_url(rid),
                              tooltip="Copia o link deste report", style=_estilo_contorno(TEXT_MAIN)),
        ], spacing=8, wrap=True)

        resultado = ft.Column([
            _bloco_info("Resultado do robô", status + (f" · de #{original}" if original else ""), cor_do_status(status)),
            *([_bloco_info("Motivo", _motivo(desc))] if _motivo(desc) else []),
        ], spacing=16)
        # Na análise o resultado e o motivo cabem numa linha só, sem títulos nem divisor (menos caixas e rótulos)
        resumo_linha = ft.Row([
            ft.Text(status + (f" · de #{original}" if original else ""), size=13, weight=ft.FontWeight.W_600, color=cor_do_status(status)),
            *([ft.Text("·", size=13, color=TEXT_MUTED), ft.Text(_motivo(desc), size=13, color=TEXT_MUTED, expand=True,
                                                            max_lines=2, overflow=ft.TextOverflow.ELLIPSIS)] if _motivo(desc) else []),
        ], spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER)
        if analisavel:
            # Sem navegador do robô: lê dados da memória; Copiar/Abrir usam o navegador padrão do PC; nada é enviado.
            # O topo do painel já traz #id, partida, reportados e os atalhos da GC: aqui só o resultado do robô.
            painel = _montar_painel_seguro(rid, res)
            if painel is None:
                return
            _fixar_painel(painel)
            detalhe_corpo.controls = [resumo_linha, *_linha_principal(original), painel.corpo]
            return
        blocos = [
            cabeca,
            ft.Divider(height=1, color=BORDER_COLOR),
            resultado,
            *_linha_principal(original),
            ft.Row([
                ft.Container(content=_bloco_info("Jogador reportado", nick), expand=True),
                ft.Container(content=_bloco_info("Partida", partida), expand=True),
            ], spacing=16, vertical_alignment=ft.CrossAxisAlignment.START),
        ]
        if provas:
            blocos.append(_bloco_info("Provas", provas))
        blocos.append(acoes)
        detalhe_corpo.controls = blocos

    # Três áreas: topo fixo, miolo que rola (único ListView) e rodapé fixo; sem rolagem na coluna externa.
    topo_slot = ft.Container(visible=False)
    rodape_slot = ft.Container(visible=False)
    painel_detalhe = ft.Container(
        content=ft.Column([topo_slot, detalhe_corpo, rodape_slot], spacing=0, expand=True),
        expand=True, bgcolor=BG_SURFACE, border_radius=16, padding=0, clip_behavior=ft.ClipBehavior.HARD_EDGE,
    )

    # Sem rolagem na coluna da página: só a linha lista/detalhe tem expand vertical.
    corpo_triagem = ft.Row([lista_wrap, selo_lista, painel_detalhe], spacing=14, expand=True,
                           vertical_alignment=ft.CrossAxisAlignment.START)

    log_tile = ft.ExpansionTile(
        title=ft.Text("Atividade do robô", size=13, color=TEXT_MAIN),
        subtitle=lbl_log_ultimo,
        controls=[ft.Container(content=txt_logs, bgcolor=BG_BASE, padding=12, border_radius=8, height=150)],
        initially_expanded=False,
        bgcolor=BG_SURFACE, collapsed_bgcolor=BG_SURFACE,
        shape=ft.RoundedRectangleBorder(radius=14), collapsed_shape=ft.RoundedRectangleBorder(radius=14),
    )

    # O cabeçalho (barra de comando, aviso do dia, login e progresso) desliza para cima ao recolher.
    cabecalho_wrap = ft.Container(
        content=ft.Column([barra_comando, aviso_dia_box, aviso_login, faixa_estado], spacing=12),
        animate_size=ft.Animation(240, ft.AnimationCurve.EASE_OUT), clip_behavior=ft.ClipBehavior.HARD_EDGE)

    pagina_triagem = ft.Column([
        cabecalho_wrap,
        corpo_triagem,
        log_tile,
    ], spacing=12, expand=True)

    def _pagina_em_breve(icone, titulo, descricao):
        return ft.Column([
            _cabecalho_pagina(titulo, descricao),
            ft.Container(
                content=ft.Column([
                    ft.Icon(icone, size=48, color=TEXT_MUTED),
                    ft.Text("Em desenvolvimento", size=16, weight=ft.FontWeight.BOLD, color=TEXT_MAIN),
                    ft.Text("Esta seção ainda não está disponível nesta versão.", size=13, color=TEXT_MUTED),
                ], horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=10),
                alignment=ft.alignment.center, expand=True,
            ),
        ], spacing=16, expand=True)


    # ==========================================
    # PÁGINA: HISTÓRICO GC (dashboard; código em historico_visoes.py)
    # ==========================================
    hist_ui = historico_visoes.construir_historico(page, config_data, abrir_report=abrir_report, copiar_url=copiar_url)
    pagina_estatisticas = hist_ui.pagina
    atualizar_estatisticas = hist_ui.atualizar
    # "Limpezas por dia" fica numa aba própria da página Histórico, para não poluir a aba Reports GC
    pagina_limpezas = ft.Column([hist_ui.dias.controle], scroll=ft.ScrollMode.AUTO, expand=True)

    def atualizar_limpezas():
        hist_ui.reports.atualizar(sem_update=True)    # lê de novo o que o robô guardou (inclui a limpeza de agora)
        hist_ui.dias.renderizar()
        reports_equipe.avisar()                        # e busca já o que a equipe limpou

    def _chegou_da_equipe():
        """Volta da sincronização (em segundo plano): os dias se refazem com o que os outros PCs limparam."""
        try:
            hist_ui.dias.renderizar()
            hist_ui.dias.controle.update()
        except Exception:
            pass   # aba ainda não montada na página: aparece ao abrir

    reports_equipe.iniciar(config_data, ao_atualizar=_chegou_da_equipe)

    def reports_hoje():
        """Reports limpos hoje (contador discreto da aba 'Reports GC')."""
        from datetime import date
        hoje = date.today().strftime("%d/%m/%Y")
        return sum(1 for i in hist_ui.reports.estado["itens"] if i.get("data_report") == hoje)

    # ==========================================
    # PÁGINA: CONFIGURAÇÕES
    # ==========================================
    def abrir_log_garga(e=None):
        """Janela com o fim do log das automações de punição (Garga e aplicação da Análise)."""
        from modulos.garga import logs_ui
        logs_ui.abrir_dialogo_log(page)

    def abrir_logs(qual):
        """Abre a pasta de logs do Toxi (a mesma onde o robô grava) ou a do Garga (~/GargaIntelData)."""
        if qual == "garga":
            from modulos.garga import core as _gcore
            pasta = os.path.dirname(_gcore.LOG_PATH)
        else:
            pasta = _tf.BotWorker._pasta_logs(config_data)
        ok, texto = caminhos.abrir_pasta(pasta)
        mostrar_aviso(f"Pasta de logs aberta: {texto}" if ok else f"Não consegui abrir a pasta: {texto}",
                      COLOR_SUCCESS if ok else COLOR_DANGER)

    def _linha_config(titulo, descricao, controle):
        return ft.Row([
            ft.Column([
                ft.Text(titulo, size=14, color=TEXT_MAIN),
                ft.Text(descricao, size=12, color=TEXT_MUTED),
            ], spacing=2, expand=True),
            controle,
        ], spacing=16, vertical_alignment=ft.CrossAxisAlignment.CENTER)

    def _secao_config(titulo, filhos):
        return ft.Container(
            content=ft.Column([_rotulo_secao(titulo)] + filhos, spacing=16),
            bgcolor=BG_SURFACE, padding=22, border_radius=14,
        )

    val_nav.width = 220
    val_qtd.width = 220
    pagina_config = ft.Column([
        _cabecalho_pagina("Configurações", "Execução do robô e interface"),
        _secao_config("Execução", [
            _linha_config("Modo fantasma", "Roda sem janela. Se faltar login, a janela abre sozinha e volta ao fantasma depois.", cfg_fantasma),
            _linha_config("Navegador", "Navegador usado pelo robô.", val_nav),
            _linha_config("Quantidade máxima", "Deixe vazio para tratar todos os reports da data.", val_qtd),
        ]),
        _secao_config("Devolver RP", [
            _linha_config("Limite de pontos por jogador", "Valor máximo (em módulo) aceito em cada devolução ou retirada. Padrão 100.", cfg_rp_limite),
        ]),
        _secao_config("Interface", [cfg_logs]),
        _secao_config("Logs", [
            _linha_config("Logs do Limpar Toxi", "Uma execução por arquivo (execucao_*.log), com o erro completo quando o robô para.",
                          ft.OutlinedButton("Abrir pasta", icon=ft.Icons.FOLDER_OPEN_ROUNDED, on_click=lambda e: abrir_logs("toxi"))),
            _linha_config("Logs das punições e do Garga", "garga_system.log: punição, alerta, inversão e resultado do report.",
                          ft.Row([ft.OutlinedButton("Ver log", icon=ft.Icons.ARTICLE_OUTLINED, on_click=abrir_log_garga),
                                  ft.OutlinedButton("Abrir pasta", icon=ft.Icons.FOLDER_OPEN_ROUNDED, on_click=lambda e: abrir_logs("garga"))],
                                 spacing=8)),
        ]),
    ], spacing=16, expand=True, scroll=ft.ScrollMode.AUTO)


    rp_ui = rp_visoes.construir_rp(page, ctx, SimpleNamespace(
        config_data=config_data,
        navegador=lambda: val_nav.value or "edge",
        headless=lambda: bool(cfg_fantasma.value),
        limite=lambda: cfg_rp_limite.value,
        triagem_ocupada=lambda: worker_ativo is not None and worker_ativo.is_alive(),
        admin=lambda: (val_inicial.value or "").strip(),
        aviso=mostrar_aviso,
        pedir_nick=lambda jid, entregar: leitor_nick.servico.pedir(jid, entregar),
    ))

    # A inicial vem do primeiro nome; garante que exista já na abertura.
    if not (val_inicial.value or "").strip():
        val_inicial.value = (val_nome.value or "").strip().split(" ")[0]

    def robo_ocupado():
        return worker_ativo is not None and worker_ativo.is_alive()

    def ao_fechar():
        """Para o robô com segurança (o fechamento da janela é do shell)."""
        try:
            leitor_nick.servico.encerrar(esperar=3)   # fecha o navegador oculto do nick
        except Exception:
            traceback.print_exc()
        w = worker_ativo
        if w is not None and w.is_alive():
            try:
                w.parar()
                w.join(timeout=8)
            except Exception:
                traceback.print_exc()

    try:   # lembra a escolha do cabeçalho entre aberturas
        if page.client_storage.get("toxi.cabecalho") == "recolhido":
            recolher_cabecalho(True, salvar=False)
    except Exception:
        pass
    return SimpleNamespace(
        parar_poll=_encerrar_poll,
        txt_logs=txt_logs, pagina_triagem=pagina_triagem, pagina_rp_partida=rp_ui.pagina_partida, rp=rp_ui, pagina_rp_jogador=rp_ui.pagina_jogador,
        rp_ocupado=rp_ui.ocupado, rp_ao_fechar=rp_ui.ao_fechar, pagina_estatisticas=pagina_estatisticas,
        pagina_config=pagina_config,
        atualizar_estatisticas=atualizar_estatisticas, pagina_limpezas=pagina_limpezas, atualizar_limpezas=atualizar_limpezas,
        reports_hoje=reports_hoje, atualizar_layout_colunas=atualizar_layout_colunas,
        robo_ocupado=robo_ocupado, ao_fechar=ao_fechar,
        iniciar_triagem=iniciar_triagem, iniciar_analise=iniciar_analise, val_nome=val_nome,
        btn_init=btn_init, btn_analisar=btn_analisar, txt_aviso_dia=txt_aviso_dia, txt_selo_dia=txt_selo_dia,
        btn_limpar_agora=btn_limpar_agora, btn_analisar_assim=btn_analisar_assim,
        btn_pause=btn_pause, btn_stop=btn_stop, faixa_estado=faixa_estado, placar_validos=placar_validos,
        cabecalho_wrap=cabecalho_wrap, recolher_cabecalho=recolher_cabecalho, estado_cab=estado_cab,
        btn_cabecalho=btn_cabecalho, resumo_fino=resumo_fino, selo_dia=selo_dia, aviso_dia_box=aviso_dia_box,
        val_data=val_data, val_modo=val_modo, lbl_estado=lbl_estado, lbl_fino=lbl_fino, coluna_estado=coluna_estado,
        progresso=progresso, estado_prog=estado_prog, lbl_detalhe=lbl_detalhe, definir_estado=definir_estado,
        placar_invalidos=placar_invalidos,
        lista_wrap=lista_wrap, selo_lista=selo_lista, recolher_lista=recolher_lista, lbl_selo_total=lbl_selo_total,
        lbl_selo_analisados=lbl_selo_analisados, analisados=analisados, paineis=paineis,
        lista_resultados=lista_resultados, detalhe_corpo=detalhe_corpo, topo_slot=topo_slot, rodape_slot=rodape_slot,
        painel_detalhe=painel_detalhe, renderizar_detalhe=renderizar_detalhe, selecao=selecao,
        renderizar_lista=renderizar_lista, selecionar_report=selecionar_report, cards=cards, criar_card=criar_card, dados_analise=dados_analise, resultados_globais=resultados_globais,
        fila_eventos=fila_eventos, chips=chips, lbl_resumo=lbl_resumo, lbl_passou=lbl_passou,
    )


def criar_visoes(page: ft.Page, ctx=None):
    """Contrato do shell: lista de Visao do módulo ToxiCleaner."""
    h = construir(page, ctx)
    # Embutida na página Configurações do shell: sem rolagem/expand próprios (evita rolagem aninhada)
    # e sem o cabeçalho "Configurações", que o shell já mostra.
    h.pagina_config.expand = False
    h.pagina_config.scroll = None
    h.pagina_config.controls.pop(0)
    return [
        Visao(id="toxi.triagem", rotulo="Limpar Toxi", icone=ft.Icons.FACT_CHECK_ROUNDED,
              controle=h.pagina_triagem, ao_mostrar=h.atualizar_layout_colunas,
              ao_fechar=h.ao_fechar, ocupado=h.robo_ocupado,
              dica="Limpar Toxi: reports do dia"),
        # Devolver RP: um item de menu com duas sub-opções (flyout ao passar o mouse; clique expande).
        Visao(id="toxi.rp_partida", rotulo="Por partida", icone=ft.Icons.SPORTS_ESPORTS_ROUNDED,
              controle=h.pagina_rp_partida, ao_fechar=h.rp_ao_fechar, ocupado=h.rp_ocupado,
              grupo_menu="Devolver RP", icone_grupo=ft.Icons.PAID_ROUNDED,
              dica="Devolver RP por partida: veja quanto cada jogador perdeu"),
        Visao(id="toxi.rp_jogador", rotulo="Por jogador", icone=ft.Icons.PERSON_ROUNDED,
              controle=h.pagina_rp_jogador, grupo_menu="Devolver RP", icone_grupo=ft.Icons.PAID_ROUNDED,
              dica="Devolver ou retirar RP no perfil de um jogador"),
        Visao(id="toxi.historico", rotulo="Histórico GC", icone=ft.Icons.BAR_CHART_ROUNDED,
              controle=h.pagina_estatisticas, ao_mostrar=h.atualizar_estatisticas,
              dica="Histórico GC: resultados e motivos de invalidação",
              aba_de="historico", rotulo_aba="Reports GC", icone_aba=ft.Icons.FLAG_ROUNDED, ordem_aba=1,
              badge=h.reports_hoje),
        Visao(id="toxi.limpezas", rotulo="Limpezas por dia", icone=ft.Icons.CALENDAR_MONTH_ROUNDED,
              controle=h.pagina_limpezas, ao_mostrar=h.atualizar_limpezas,
              dica="Os reports de cada dia limpo, como na lista da sessão",
              aba_de="historico", rotulo_aba="Limpezas por dia", icone_aba=ft.Icons.CALENDAR_MONTH_ROUNDED, ordem_aba=2),
        # Seção de configuração: o shell a coloca na página Configurações (não aparece no menu).
        Visao(id="toxi.config", rotulo="ToxiCleaner", icone=ft.Icons.SETTINGS_ROUNDED,
              controle=h.pagina_config, secao_config=True,
              dica="Modo fantasma, navegador, quantidade e interface"),
    ]
