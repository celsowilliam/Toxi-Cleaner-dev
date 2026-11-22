"""Painel "Análise" do Limpar Toxi (um por report), em três áreas: TOPO fixo (id, tipo, contador), CORPO que rola
(Report · Resultado e Comentário da Staff, que atualizam ao vivo · Jogadores, um cartão recolhível por jogador que
começa "Pendente") e RODAPÉ fixo (motivo do bloqueio, erros e o botão "Revisar e simular envio", só com TODOS os
jogadores julgados). `controle` junta as três áreas (compatibilidade); a tela usa `topo`, `corpo` e `rodape`.

Só monta controles e calcula textos (via analise_report). NÃO envia nada à plataforma: o botão final só
chama `ao_simular(payload)`, que aplica direto o que foi decidido.
"""
import math
import re
import threading
import unicodedata
from types import SimpleNamespace

import flet as ft

from app.tema import (ACCENT_BG, BG_HOVER_CAMPO, BTN_OFF_BG, BTN_OFF_FG, COLOR_ACCENT, COLOR_BAN, COLOR_NADA, DANGER_BG,
                      SUCCESS_BG, WARN_BG)
from modulos.toxi import analise_report as ar
from modulos.toxi import antecedentes as ant
from modulos.toxi.toxi_flet import (
    BG_BASE, BG_CARD, BG_INPUT, BORDER_COLOR, BORDER_HOVER, COLOR_DANGER, COLOR_SUCCESS, COLOR_WARN, TEXT_MAIN,
    TEXT_MUTED,
)

ACOES = [("nada", "Nada"), ("alerta", "Alerta"), ("1", "C1"), ("2", "C2"), ("3", "C3"), ("4", "C4"), ("5", "C5"), ("ban", "Ban")]
OPCOES_RESULTADO = ["Inválido", "Insuficiente", "Alerta", "Cartão 1", "Cartão 2", "Cartão 3", "Banido"]
# Report concluído sem punir ninguém: o resultado gravado na GC (mesmo texto do dropdown "Resultado da análise")
RESULTADOS_SEM_PUNICAO = ("Inválido", "Insuficiente")
LIMITE_OBS_RESULTADO = 300
PROVA_REPORT = "report"
PROVA_NOVA = "nova"

# Tela enxuta da Análise (decisão do Celso): a validação é feita fora do software e aqui só se registra a punição.
# True = a tela monta o painel simplificado; False volta ao painel completo (segmentos, antecedentes,
# resultado/comentário, checklist), que continua no código sem alteração. Os testes do painel completo o pedem
# com `simplificado=False` (o padrão de `construir_painel`).
ANALISE_SIMPLIFICADA = True


def _acao_de(valor):
    return int(valor) if str(valor).isdigit() else valor


def papel_no_devolver(acao):
    """Papel do jogador no Devolver RP, pela decisão da Análise. Sem decisão ainda: não recebe devolução sugerida
    (pode virar punido depois). 'nada': Reportado, recebe a devolução. Alerta, cartão ou ban: Punido, nunca recebe."""
    if acao is None:
        return "Sem decisão"
    if acao == "nada":
        return "Reportado"
    return "Punido"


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


def _cores_acao(valor):
    """(fundo, texto) do segmento selecionado: Nada cinza, Alerta amarelo, C1..C5 vermelho, Ban vermelho escuro."""
    if valor == "nada":
        return COLOR_NADA, TEXT_MAIN
    if valor == "alerta":
        return COLOR_WARN, BG_BASE
    if valor == "ban":
        return COLOR_BAN, "#ffffff"
    if valor in RESULTADOS_SEM_PUNICAO:
        return COLOR_ACCENT, BG_BASE
    return COLOR_DANGER, BG_BASE


class Segmentos(ft.Row):
    """Botões de decisão (um Container por ação, cada um com a sua cor quando selecionado).
    Compatível com o SegmentedButton usado antes: `.selected` (conjunto de 1 valor), `.segments` e `.on_change(e)`."""

    def __init__(self, opcoes, selecionado, ao_mudar):
        super().__init__(spacing=6)
        self.segments = [SimpleNamespace(value=v, label=t) for v, t in opcoes]
        self.on_change = ao_mudar
        self._selected = set() if selecionado is None else {selecionado}
        self._caixas = {}
        for v, t in opcoes:
            self._caixas[v] = ft.Container(
                content=ft.Text(t, size=14, weight=ft.FontWeight.W_600, color=TEXT_MAIN, text_align=ft.TextAlign.CENTER),
                expand=1, height=40, alignment=ft.alignment.center, border_radius=8, bgcolor=BG_INPUT, tooltip=t,
                animate=ft.Animation(120, ft.AnimationCurve.EASE_OUT), ink=False,
                on_click=lambda e, val=v: self._clicou(val), on_hover=lambda e, val=v: self._hover(e, val))
        self.controls = list(self._caixas.values())
        self._pintar()

    @property
    def selected(self):
        return self._selected

    @selected.setter
    def selected(self, valor):
        self._selected = set(valor or ())
        self._pintar()

    def _pintar(self):
        for v, caixa in self._caixas.items():
            if v in self._selected:
                caixa.bgcolor, caixa.content.color = _cores_acao(v)
            else:
                caixa.bgcolor, caixa.content.color = BG_INPUT, TEXT_MAIN

    def _hover(self, e, valor):
        if valor in self._selected:
            return
        self._caixas[valor].bgcolor = BG_HOVER_CAMPO if e.data == "true" else BG_INPUT
        try:
            self._caixas[valor].update()
        except Exception:
            pass

    def _clicou(self, valor):
        self._selected = {valor}
        self._pintar()
        try:
            self.update()
        except Exception:
            pass
        if self.on_change:
            self.on_change(SimpleNamespace(control=self))


def _segmentado(opcoes, selecionado, ao_mudar):
    """`selecionado=None` = nada escolhido ainda (o jogador começa pendente). Usado só pelo seletor Detalhado/Compacto."""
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


ESPERA_NOVA_TENTATIVA = (5.0, 15.0, 45.0)   # segundos até cada nova tentativa de buscar um nick que falhou


def ids_sem_nick(dados):
    """IDs do report que ainda não têm nick (reportante e reportados), sem repetir. Usado para buscar já na chegada."""
    ids = []
    reportante = str(dados.get("perfil_reportante") or "").strip()
    if reportante and not str(dados.get("nick_reportante") or "").strip():
        ids.append(reportante)
    ids += [str(j["id"]).strip() for j in dados.get("jogadores", []) if j.get("id") and not str(j.get("nick") or "").strip()]
    return list(dict.fromkeys(ids))


def identificacao_report(dados, consultar=None, ao_nick=None):
    """Identificação discreta do report, na ordem Reportante · Partida · Reportados. Cada pessoa é o NICK em cima e o
    ID pequeno embaixo; sem nick (carregando ou falhou) mostra só o ID. Partida: só o ID, nunca o link. Some o que faltar.
    O nick que faltar é pedido a `consultar(jid, entregar)` por `carregar()` (uma vez) e entra quando chegar; se a busca
    falhar, fica o ID e tenta de novo (ESPERA_NOVA_TENTATIVA). `ao_nick(jid, nick)` avisa quem mais mostra o jogador.
    Devolve SimpleNamespace(controle=Row|None, definir_nick=fn, carregar=fn)."""
    pessoas = {}    # jid -> [registro, ...] (o mesmo ID pode aparecer em dois grupos)

    def _pessoa(jid, nick, largura=112):
        # nome grande demais é cortado com "…" (o nome inteiro fica na dica ao passar o mouse)
        t_nick = ft.Text(nick or jid, size=14, weight=ft.FontWeight.W_600, color=TEXT_MAIN, selectable=True, width=largura,
                         max_lines=1, overflow=ft.TextOverflow.ELLIPSIS, tooltip=nick or jid)
        t_id = ft.Text(jid, size=10, color=TEXT_MUTED, selectable=True, visible=bool(nick))
        pessoas.setdefault(jid, []).append({"nick": nick, "t_nick": t_nick, "t_id": t_id})
        return ft.Column([t_nick, t_id], spacing=0)

    def _rotulo(texto):
        return ft.Text(f"{texto}:", size=12, color=TEXT_MUTED)

    grupos = []   # (peso na linha, alinhamento, conteúdo): lado a lado, esquerda · centro · direita
    reportante = str(dados.get("perfil_reportante") or "").strip()
    if reportante:
        grupos.append((3, ft.alignment.top_left, ft.Column(
            [_rotulo("Reportante"), _pessoa(reportante, str(dados.get("nick_reportante") or "").strip())],
            spacing=2, tight=True)))
    m_partida = re.search(r"\d+", str(dados.get("id_partida") or ""))
    if m_partida:
        grupos.append((2, ft.alignment.top_center, ft.Row(
            [_rotulo("Partida"), ft.Text(m_partida.group(0), size=13, color=TEXT_MAIN, selectable=True)],
            spacing=6, tight=True, vertical_alignment=ft.CrossAxisAlignment.START)))
    reportados = [(str(j["id"]).strip(), str(j.get("nick") or "").strip()) for j in dados.get("jogadores", []) if j.get("id")]
    if reportados:
        grupos.append((4, ft.alignment.top_right, ft.Column(
            [_rotulo("Reportados" if len(reportados) > 1 else "Reportado"),
             ft.Column([_pessoa(jid, nick) for jid, nick in reportados], spacing=6, tight=True)],
            spacing=2, tight=True)))
    if not grupos:
        return SimpleNamespace(controle=None, definir_nick=lambda jid, nick: None, carregar=lambda: None)

    def definir_nick(jid, nick):
        nick = str(nick or "").strip()
        if not nick:
            return
        for reg in pessoas.get(str(jid), []):
            if reg["nick"] != nick:
                reg["nick"] = nick
                reg["t_nick"].value = nick
                reg["t_nick"].tooltip = nick
                reg["t_id"].visible = True
                for t in (reg["t_nick"], reg["t_id"]):
                    try:
                        t.update()
                    except Exception:
                        pass  # ainda fora da página (montagem/testes)
        if ao_nick is not None:
            ao_nick(str(jid), nick)

    def _pedir(jid, tentativa=0):
        def _chegou(info):
            info = info or {}
            if info.get("nick"):
                definir_nick(jid, info["nick"])
            elif info.get("erro") and tentativa < len(ESPERA_NOVA_TENTATIVA):
                # falha de rede/sessão/navegador ocupado: mantém o ID e tenta de novo depois (o erro não fica no cache)
                timer = threading.Timer(ESPERA_NOVA_TENTATIVA[tentativa], _pedir, args=(jid, tentativa + 1))
                timer.daemon = True
                timer.start()
        consultar(jid, _chegou)

    iniciado = {"sim": False}

    def carregar():
        if consultar is None or iniciado["sim"]:
            return
        iniciado["sim"] = True
        for jid in [jid for jid, regs in pessoas.items() if not any(r["nick"] for r in regs)]:
            _pedir(jid)

    # cada pessoa/partida é uma pastilha (peso 3 = reportante, 2 = partida, 4 = reportados)
    pastilhas = {peso: ft.Container(content=g, bgcolor=BG_CARD, border_radius=10,
                                    padding=ft.padding.symmetric(horizontal=12, vertical=6)) for peso, alinh, g in grupos}
    partes = SimpleNamespace(reportante=pastilhas.get(3), partida=pastilhas.get(2), reportados=pastilhas.get(4))
    return SimpleNamespace(controle=ft.Row(list(pastilhas.values()), spacing=10, run_spacing=8, wrap=True,
                                           vertical_alignment=ft.CrossAxisAlignment.START), partes=partes,
                           definir_nick=definir_nick, carregar=carregar)


def _link_curto(url):
    """Link sem https, sem utm e sem lixo depois do ?, para caber numa linha (o completo fica na dica do campo)."""
    texto = re.sub(r"^https?://(www\.)?", "", str(url or "")).split("?")[0].rstrip("/")
    return texto if len(texto) <= 60 else texto[:57] + "…"


def _chip_neutro(texto):
    return ft.Container(content=ft.Text(str(texto), size=12, weight=ft.FontWeight.BOLD, color=TEXT_MAIN),
                        bgcolor=BG_INPUT, border_radius=999, padding=ft.padding.symmetric(horizontal=10, vertical=3))


def _dado(rotulo, valor):
    return ft.Column([
        ft.Text(rotulo, size=12, color=TEXT_MUTED),
        ft.Text(str(valor) if valor else "—", size=14, color=TEXT_MAIN, selectable=True),
    ], spacing=2)


def construir_painel(report_id, dados, nome_admin, estilo_campo, ao_simular, aviso_dia="", copiar=None, abrir=None,
                     consultar=None, hoje=None, abrir_report=None, copiar_url=None, ao_rolar=None, simplificado=False, consultar_nick=None,
                     consultar_antecedentes=None):
    """`dados` = extrair_dados_report(...). `nome_admin()` devolve o nome atual (primeiro nome do staff).
    `copiar(link)` e `abrir(url)` são dos botões dos links de prova (a página real faz a cópia e abre o navegador).
    `consultar(jid, entregar)` lê nick e antecedentes em segundo plano (antecedentes.LeitorAntecedentes).
    `abrir_report()` abre o report na GC e `copiar_url()` copia o link dele (botões de ícone no topo).
    `ao_rolar(chave)` rola a lista até o cartão com essa `key` (ex.: o próximo jogador pendente).
    `simplificado=True` monta só punição por jogador, prova, descrição opcional e o botão de concluir."""
    if simplificado:
        return construir_painel_simples(report_id, dados, nome_admin, estilo_campo, ao_simular, copiar=copiar, abrir=abrir,
                                        abrir_report=abrir_report, copiar_url=copiar_url, ao_rolar=ao_rolar,
                                        consultar_nick=consultar_nick, consultar_antecedentes=consultar_antecedentes)
    copiar = copiar or (lambda texto: None)
    abrir = abrir or (lambda url: None)
    abrir_report = abrir_report or (lambda: None)
    ao_rolar = ao_rolar or (lambda chave: None)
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

    def _botoes_link_icones(link_fn):
        return ft.Row([
            ft.IconButton(ft.Icons.CONTENT_COPY_ROUNDED, icon_size=16, width=32, height=32, tooltip="Copiar o link",
                          icon_color=TEXT_MUTED, on_click=lambda e: link_fn() and copiar(link_fn())),
            ft.IconButton(ft.Icons.OPEN_IN_NEW_ROUNDED, icon_size=16, width=32, height=32, tooltip="Abrir no navegador padrão",
                          icon_color=TEXT_MUTED, on_click=lambda e: link_fn() and abrir(ar.url_abrivel(link_fn()))),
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
        for card, radio, chave in ((j["card_report"], j["radio_report"], PROVA_REPORT), (j["card_nova"], j["radio_nova"], PROVA_NOVA)):
            sel = j["prova"] == chave
            card.border = ft.border.all(2 if sel else 1, COLOR_ACCENT if sel else "transparent")
            card.bgcolor = ACCENT_BG if sel else BG_INPUT
            radio.name = ft.Icons.RADIO_BUTTON_CHECKED_ROUNDED if sel else ft.Icons.RADIO_BUTTON_UNCHECKED_ROUNDED
            radio.color = COLOR_ACCENT if sel else TEXT_MUTED

    def recalcular_obs(j):
        try:
            j["tf_obs"].value = _obs_do_jogador(j)
        except ValueError:
            pass  # nova prova ainda sem link: mantém o texto atual
        _marcar_prova(j)
        _atualizar(j["tf_obs"], j["card_report"], j["card_nova"], j["radio_report"], j["radio_nova"])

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
        """Linha do cartão: barra lateral de 4 px (amarelo pendente / verde julgado), ícone, selo da decisão e chip."""
        julgado = _julgado(j)
        cor = COLOR_SUCCESS if julgado else COLOR_WARN
        j["selo"].value = _selo_acao(j["acao"])
        j["selo"].color = TEXT_MAIN if j["acao"] is not None else TEXT_MUTED
        j["chip"].content.value = "Julgado" if julgado else "Pendente"
        j["chip"].bgcolor = cor
        j["icone_estado"].name = ft.Icons.CHECK_CIRCLE_ROUNDED if julgado else ft.Icons.RADIO_BUTTON_UNCHECKED_ROUNDED
        j["icone_estado"].color = cor
        j["cartao"].border = ft.border.only(left=ft.border.BorderSide(4, cor))
        j["btn_concluir"].disabled = not julgado
        j["btn_concluir"].visible = j["acao"] is not None
        j["motivo_bloqueio"].value = "" if julgado else "Falta: " + _faltas(j)[0].split(" do jogador")[0].replace("Informe ", "").replace("Escolha ", "")
        j["motivo_bloqueio"].visible = not julgado and j["acao"] is not None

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
        if not recolhido:
            j["cancelar"].set()   # reabrir antes do prazo cancela o auto-recolher
        j["recolhido"] = bool(recolhido)
        j["corpo"].visible = not j["recolhido"]
        j["btn_recolher"].rotate = ft.Rotate(angle=0 if not j["recolhido"] else math.pi)   # seta gira 180 graus
        j["btn_recolher"].tooltip = "Expandir jogador" if j["recolhido"] else "Recolher jogador"
        _atualizar(j["cartao"], j["btn_recolher"])

    def _alternar_cartao(jid):
        recolher(jid, not _jogador(jid)["recolhido"])

    def _abrir_proximo_pendente(depois_de):
        ids = [x["id"] for x in jogadores]
        ordem = ids[ids.index(depois_de) + 1:] + ids[:ids.index(depois_de)]
        prox = next((i for i in ordem if not _julgado(_jogador(i))), None)
        if prox is not None:
            recolher(prox, False)
            try:
                ao_rolar(f"jog-{prox}")
            except Exception:
                pass  # fora da página (testes) ou sem rolagem: só expande

    def concluir_jogador(jid, atraso=0.35):
        """Jogador julgado: o chip já mostra "Julgado"; após `atraso` o cartão recolhe e o próximo pendente abre.
        Reabrir o cartão antes do prazo cancela o recolhimento."""
        j = _jogador(jid)
        if not _julgado(j):
            return

        def _fazer():
            if j["cancelar"].is_set() or not _julgado(j):
                return
            recolher(jid, True)
            _abrir_proximo_pendente(jid)

        j["cancelar"].clear()
        if atraso and atraso > 0:
            t = threading.Timer(atraso, _fazer)
            t.daemon = True
            t.start()
        else:
            _fazer()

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
        ativas = sorted(r["ativas"], key=lambda a: -(a.get("nivel") or 0))   # maior nível primeiro

        def _bloco_ativa(a):
            cabeca, _, resto = ant.texto_ativa(a).partition(" · ")
            nivel = cabeca.replace("Punição ativa: ", "")
            linhas = [ft.Text(f"PUNIÇÃO ATIVA  {nivel}", size=14, weight=ft.FontWeight.BOLD, color=COLOR_DANGER),
                      ft.Text(resto, size=13, color=TEXT_MAIN)]
            if a["diverge"]:
                linhas.append(ft.Text(ant.explicacao_divergencia(a), size=12, color=TEXT_MUTED))
            return ft.Container(
                content=ft.Row([ft.Icon(ft.Icons.GAVEL_ROUNDED, size=20, color=COLOR_DANGER), ft.Column(linhas, spacing=2, expand=True)],
                               spacing=10, vertical_alignment=ft.CrossAxisAlignment.START),
                bgcolor=DANGER_BG, border=ft.border.only(left=ft.border.BorderSide(4, COLOR_DANGER)), border_radius=8,
                padding=ft.padding.symmetric(horizontal=12, vertical=8))

        linhas = [_bloco_ativa(a) for a in ativas] or [ft.Text("Nenhuma punição ativa", size=13, color=COLOR_SUCCESS)]
        historico = ft.Column([ft.Text(t, size=12, color=TEXT_MAIN, selectable=True)
                               for t in ant.linhas_historico(punicoes, observacoes)] or
                              [ft.Text("Sem registros.", size=12, color=TEXT_MUTED)], spacing=4, visible=False)

        def alternar(e):
            historico.visible = not historico.visible
            e.control.text = "Ocultar histórico" if historico.visible else "Ver histórico"
            _atualizar(historico, e.control)

        cor = COLOR_WARN if r["reincidente"] else COLOR_SUCCESS
        selo = [ft.Container(content=ft.Text(ant.texto_selo(r), size=12, weight=ft.FontWeight.BOLD, color=BG_BASE),
                             bgcolor=cor, border_radius=999, padding=ft.padding.symmetric(horizontal=10, vertical=3))]
        if r["reincidente"]:
            selo.append(ft.Text("reincidente", size=12, weight=ft.FontWeight.BOLD, color=COLOR_DANGER,
                                tooltip="Só uma sugestão: considere os antecedentes ao escolher o nível"))
            selo.append(ft.TextButton("Ver histórico", on_click=alternar))
        j["ant_box"].content = ft.Column(linhas + [ft.Row(selo, spacing=8, wrap=True), historico], spacing=8)
        # a decisão fica à vista com o cartão recolhido: punição ativa e antecedentes na linha do jogador
        if ativas:
            maior = ativas[0]
            j["chip_ativa"].content.controls[1].value = f"PUNIÇÃO ATIVA {('C' + str(maior['nivel'])) if maior.get('nivel') else ''} · {('faltam ' + str(maior['faltam']) + ' dias') if maior['faltam'] > 1 else ('falta 1 dia' if maior['faltam'] == 1 else 'termina hoje')}"
        j["chip_ativa"].visible = bool(ativas)
        j["chip_ant"].content.value = ant.texto_selo(r)
        j["chip_ant"].bgcolor = cor
        j["chip_ant"].visible = True
        _atualizar(j["ant_box"], j["tx_nick"], j["tx_id"], j["chip_ativa"], j["chip_ant"])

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

        j["seg"] = Segmentos(ACOES, None, _mudou)
        j["cancelar"] = threading.Event()
        j["radio_report"] = ft.Icon(ft.Icons.RADIO_BUTTON_CHECKED_ROUNDED, size=18, color=COLOR_ACCENT)
        j["radio_nova"] = ft.Icon(ft.Icons.RADIO_BUTTON_UNCHECKED_ROUNDED, size=18, color=TEXT_MUTED)
        linhas_report = [ft.Row([_link_clicavel(l), _botoes_link_icones(lambda l=l: l)], spacing=4) for l in links_report] or \
            [ft.Text("O report não trouxe prova.", size=13, color=TEXT_MUTED)]
        j["card_report"] = ft.Container(
            content=ft.Column([ft.Row([j["radio_report"], ft.Text("Prova do report", size=14, weight=ft.FontWeight.BOLD, color=TEXT_MAIN)],
                                      spacing=8)] + linhas_report, spacing=6),
            expand=1, padding=14, border_radius=12, bgcolor=BG_INPUT, animate=ft.Animation(150, ft.AnimationCurve.EASE_OUT),
            on_click=lambda e, i=jid: definir_prova(i, PROVA_REPORT))
        j["card_nova"] = ft.Container(
            content=ft.Column([
                ft.Row([j["radio_nova"], ft.Text("Nova prova", size=14, weight=ft.FontWeight.BOLD, color=TEXT_MAIN)], spacing=8),
                j["tf_nova"], _botoes_link_icones(lambda it=j: (it["tf_nova"].value or "").strip()),
            ], spacing=6),
            expand=1, padding=14, border_radius=12, bgcolor=BG_INPUT, animate=ft.Animation(150, ft.AnimationCurve.EASE_OUT),
            on_click=lambda e, i=jid: definir_prova(i, PROVA_NOVA))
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
                                 bgcolor=COLOR_WARN, border_radius=999, padding=ft.padding.symmetric(horizontal=10, vertical=2),
                                 animate=ft.Animation(200, ft.AnimationCurve.EASE_IN_OUT))
        j["icone_estado"] = ft.Icon(ft.Icons.RADIO_BUTTON_UNCHECKED_ROUNDED, size=20, color=COLOR_WARN)
        j["btn_recolher"] = ft.IconButton(ft.Icons.EXPAND_MORE_ROUNDED, tooltip="Recolher jogador", icon_size=20, rotate=ft.Rotate(angle=0),
                                          animate_rotation=ft.Animation(180, ft.AnimationCurve.EASE_OUT),
                                          on_click=lambda e, i=jid: _alternar_cartao(i))
        j["chip_ativa"] = ft.Container(
            content=ft.Row([ft.Icon(ft.Icons.GAVEL_ROUNDED, size=14, color=COLOR_DANGER),
                            ft.Text("", size=12, weight=ft.FontWeight.BOLD, color=COLOR_DANGER)], spacing=4),
            bgcolor=DANGER_BG, border_radius=999, padding=ft.padding.symmetric(horizontal=10, vertical=2), visible=False)
        j["chip_ant"] = ft.Container(content=ft.Text("", size=12, weight=ft.FontWeight.BOLD, color=BG_BASE), bgcolor=COLOR_SUCCESS,
                                     border_radius=999, padding=ft.padding.symmetric(horizontal=10, vertical=2), visible=False)
        j["motivo_bloqueio"] = ft.Text("", size=12, color=COLOR_WARN, visible=False)
        j["btn_concluir"] = ft.FilledTonalButton("Concluir jogador", icon=ft.Icons.CHECK_ROUNDED, visible=False, disabled=True,
                                                 tooltip="Recolhe este jogador e abre o próximo pendente (dá para reabrir)",
                                                 on_click=lambda e, i=jid: concluir_jogador(i))
        j["rodape_card"] = ft.Row([
            ft.TextButton("Usar a mesma nos demais", icon=ft.Icons.CONTENT_PASTE_GO_ROUNDED,
                          tooltip="Copia a prova e a observação deste jogador para os outros com ação",
                          on_click=lambda e, i=jid: usar_nas_demais(i)),
            ft.Row([j["motivo_bloqueio"], j["btn_concluir"]], spacing=12),
        ], alignment=ft.MainAxisAlignment.SPACE_BETWEEN, vertical_alignment=ft.CrossAxisAlignment.CENTER)
        j["detalhes"] = ft.Column([
            ft.Text("PROVA", size=12, weight=ft.FontWeight.BOLD, color=TEXT_MUTED, style=ft.TextStyle(letter_spacing=1.2)),
            ft.Row([j["card_report"], j["card_nova"]], spacing=12, vertical_alignment=ft.CrossAxisAlignment.START),
            ft.Text("OBSERVAÇÃO INTERNA", size=12, weight=ft.FontWeight.BOLD, color=TEXT_MUTED, style=ft.TextStyle(letter_spacing=1.2)),
            j["tf_obs"],
        ], spacing=8, visible=False)
        j["corpo"] = ft.Column([j["ant_box"], ft.Text("DECISÃO", size=12, weight=ft.FontWeight.BOLD, color=TEXT_MUTED,
                                                      style=ft.TextStyle(letter_spacing=1.2)),
                                j["seg"], rep, j["detalhes"], j["rodape_card"]], spacing=12)
        j["cabeca"] = ft.Container(
            content=ft.Row([j["btn_recolher"], j["icone_estado"], j["tx_nick"], j["tx_id"], j["chip_ativa"], j["chip_ant"],
                            ft.Container(expand=True), j["selo"], j["chip"]],
                           spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            height=56, ink=True, border_radius=8, on_click=lambda e, i=jid: _alternar_cartao(i))
        j["cartao"] = ft.Container(
            content=ft.Column([j["cabeca"], j["corpo"]], spacing=0),
            bgcolor=BG_CARD, border_radius=12, padding=ft.padding.only(left=12, right=16, top=0, bottom=12), key=f"jog-{jid}",
            border=ft.border.only(left=ft.border.BorderSide(4, COLOR_WARN)),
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
    ident = identificacao_report(dados).controle   # painel completo: o card de cada jogador já lê os nicks
    topo = ft.Container(
        content=ft.Row([
            ft.Column([ft.Row([
                ft.Text(f"#{report_id}", size=24, weight=ft.FontWeight.BOLD, color=TEXT_MAIN, selectable=True),
                *([_chip_neutro(dados["tipo_report"])] if dados.get("tipo_report") else []),
                *([_chip_neutro(dados["modo_jogo"])] if dados.get("modo_jogo") else []),
            ], spacing=12, run_spacing=4, wrap=True, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                *([ident] if ident is not None else [])], spacing=2, expand=True),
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


def _sem_acento(texto):
    return unicodedata.normalize("NFKD", str(texto or "")).encode("ascii", "ignore").decode().lower().strip()


def motivo_sugerido(tipo_report, motivos):
    """Id do motivo de punição que combina com o "Tipo de Report" (igual, sem acento/caixa, ou contido). None = escolher."""
    tipo = _sem_acento(tipo_report)
    if not tipo:
        return None
    for mid, rotulo in motivos:
        if _sem_acento(rotulo) == tipo:
            return mid
    achados = [mid for mid, rotulo in motivos if _sem_acento(rotulo) in tipo or tipo in _sem_acento(rotulo)]
    return achados[0] if len(achados) == 1 else None


def construir_painel_simples(report_id, dados, nome_admin, estilo_campo, ao_simular, copiar=None, abrir=None,
                             abrir_report=None, copiar_url=None, ao_rolar=None, consultar_nick=None, consultar_antecedentes=None):
    """Painel enxuto, jogador por jogador.

    Cada jogador é um cartão que fecha e abre ("leque"): fechado mostra só o nome e a decisão (Nada, Alerta, C1..Ban, e se
    já foi concluído); aberto mostra a punição e, conforme ela, o motivo, o link da prova (vazio = o link que o reportante
    mandou) e a descrição (obrigatória: nem que seja um espaço). Nada e Alerta não pedem prova nem descrição. O botão
    "Concluir jogador" confere só aquele jogador, fecha o leque e abre o próximo; o "Concluir" final só libera quando todos
    estão concluídos. Devolve as mesmas áreas (`topo`, `corpo`, `rodape`) e o `payload()` que `ao_simular` recebe."""
    copiar = copiar or (lambda texto: None)
    abrir_report = abrir_report or (lambda: None)
    copiar_url = copiar_url or (lambda: None)
    from modulos.garga.alertas import ALERTAS
    from modulos.garga.core import MOTIVOS_PUNICAO
    from modulos.toxi.aplicar_punicoes import alerta_do_motivo
    jogadores = []
    cartoes = ft.Column(spacing=10)
    msg = ft.Text("", size=13, color=COLOR_DANGER, selectable=True)
    faixa_erro = ft.Container(
        content=ft.Row([ft.Icon(ft.Icons.ERROR_OUTLINE_ROUNDED, size=18, color=COLOR_DANGER), msg], spacing=8,
                       vertical_alignment=ft.CrossAxisAlignment.START),
        visible=False, bgcolor=DANGER_BG, border=ft.border.only(left=ft.BorderSide(4, COLOR_DANGER)), border_radius=8,
        padding=ft.padding.symmetric(horizontal=12, vertical=8))
    motivo_padrao = motivo_sugerido(dados.get("tipo_report"), MOTIVOS_PUNICAO)
    # Prova vazia = usa o link que o reportante mandou no próprio report (o primeiro, já com https://)
    prova_do_report = next((ar.url_abrivel(l) for l in ar.extrair_links(dados.get("provas", ""))), "")
    tf_extra = ft.TextField(hint_text="ID do jogador", width=160, visible=False, **estilo_campo)   # só aparece ao pedir "+ jogador"
    txt_faltam = ft.Text("", size=13, color=COLOR_WARN)
    icone_motivo = ft.Icon(ft.Icons.RADIO_BUTTON_UNCHECKED_ROUNDED, size=18, color=COLOR_WARN)
    btn_final = ft.FilledButton(
        "Concluir", icon=ft.Icons.CHECK_ROUNDED, height=48, width=200, disabled=True,
        tooltip="Conclua cada jogador para liberar",
        style=ft.ButtonStyle(
            bgcolor={ft.ControlState.DISABLED: BTN_OFF_BG, ft.ControlState.DEFAULT: COLOR_ACCENT},
            color={ft.ControlState.DISABLED: BTN_OFF_FG, ft.ControlState.DEFAULT: BG_BASE},
            shape=ft.RoundedRectangleBorder(radius=12)))
    # Report sem punição: Inválido ou Insuficiente vai para o "Resultado da análise" da GC. Só aparece enquanto nenhum
    # jogador tem cartão, ban ou alerta (as duas coisas juntas não fazem sentido e a aplicação recusaria).
    sem_punicao = {"valor": None}

    def _escolheu_resultado(e):
        novo = _selecionado(e)
        sem_punicao["valor"] = None if novo == sem_punicao["valor"] else novo   # clicar de novo desmarca
        seg_resultado.selected = {sem_punicao["valor"]} if sem_punicao["valor"] else set()
        _atualizar(seg_resultado)
        recalcular()

    seg_resultado = Segmentos([(r, r) for r in RESULTADOS_SEM_PUNICAO], None, _escolheu_resultado)
    tf_obs_resultado = ft.TextField(
        label="Motivo (opcional)", hint_text="Ex.: duplicado do #123456, sem prova, prova sem acesso",
        max_length=LIMITE_OBS_RESULTADO, **estilo_campo)
    bloco_resultado = ft.Container(
        content=ft.Column([
            ft.Text("SEM PUNIÇÃO? MARQUE O REPORT", size=12, weight=ft.FontWeight.BOLD, color=TEXT_MUTED),
            seg_resultado, tf_obs_resultado], spacing=8),
        bgcolor=BG_CARD, border_radius=12, padding=ft.padding.symmetric(horizontal=14, vertical=12))

    # Avisar quem denunciou ("Denúncia bem-sucedida"): opcional, desligado por padrão (é uma mensagem de verdade na GC).
    # Só aparece com alguém punido/alertado e com o ID do reportante conhecido.
    reportante_id = str(dados.get("perfil_reportante") or "").strip()
    cb_avisar = ft.Checkbox(label="Avisar o denunciante (Denúncia bem-sucedida)", value=False, visible=False)

    def _atualizar(*controles):
        for c in controles:
            try:
                c.update()
            except Exception:
                pass  # controle ainda fora da página (montagem/testes)

    def _punindo():
        """Algum jogador com cartão, ban ou alerta."""
        return any(j["acao"] not in (None, "nada") for j in jogadores)

    def _definir_msg(texto):
        msg.value = texto
        faixa_erro.visible = bool(texto)
        _atualizar(msg, faixa_erro)

    def _pares():
        return [(j["id"], _acao_de(j["acao"])) for j in jogadores if j["acao"] is not None]

    def _cartao_ou_ban(j):
        return j["acao"] not in (None, "nada", "alerta")

    def _cartao(j):
        return isinstance(_acao_de(j["acao"]), int) if j["acao"] is not None else False

    def _prova(j):
        """Link da prova que vale para o jogador: o colado pelo staff ou, na falta dele, o do report."""
        return (j["tf_prova"].value or "").strip() or prova_do_report

    def _faltas_jogador(j):
        """O que impede de concluir ESTE jogador (vazio = pode concluir)."""
        if j["acao"] is None:
            return ["Escolha a punição (ou Nada)"]
        faltas = []
        if j["acao"] == "alerta" and not j["dd_alerta"].value:
            faltas.append("Escolha o tipo de alerta")
        if _cartao(j) and not j["dd_motivo"].value:
            faltas.append("Escolha o motivo da punição")
        if _cartao_ou_ban(j):
            if not _prova(j):
                faltas.append("Cole o link da prova")
            if not j["tf_desc"].value:       # basta um espaço: o campo só não pode ficar vazio
                faltas.append("Escreva a descrição (pode ser só um espaço)")
        return faltas

    def _faltas():
        """O que ainda impede de concluir o report (vazio = pronto)."""
        if not _punindo():
            if sem_punicao["valor"]:
                return []          # Inválido/Insuficiente: ninguém é punido, os jogadores não precisam de decisão
            if not jogadores or all(j["acao"] == "nada" for j in jogadores):
                return ["Ninguém punido: marque o report como Inválido ou Insuficiente"]
        if not jogadores:
            return ["Adicione ao menos um jogador"]
        sem_acao = [j for j in jogadores if j["acao"] is None]
        if sem_acao:
            return ["Escolha a punição de cada jogador (ou Nada)" if len(sem_acao) > 1 else "Escolha a punição do jogador (ou Nada)"]
        abertos = [j for j in jogadores if not j["concluido"]]
        if abertos:
            return [f"Conclua o jogador {abertos[0]['nick'] or abertos[0]['id']}" if len(abertos) == 1
                    else f"Conclua os {len(abertos)} jogadores que faltam"]
        return []

    def _mostrar(j):
        """Aplica o estado do jogador na tela: leque aberto/fechado, campos de cada punição e o resumo do cabeçalho."""
        acao = j["acao"]
        com_prova = _cartao_ou_ban(j)
        j["corpo"].visible = j["aberto"]
        j["dd_alerta"].visible = acao == "alerta"
        j["dd_motivo"].visible = _cartao(j)
        j["linha_prova"].visible = com_prova
        j["tf_desc"].visible = com_prova
        j["seta"].name = ft.Icons.EXPAND_LESS_ROUNDED if j["aberto"] else ft.Icons.EXPAND_MORE_ROUNDED
        if j["concluido"]:
            j["selo"].value, j["selo"].color = f"{_selo_acao(acao)}  ✓ concluído", COLOR_SUCCESS
        elif acao is not None:
            j["selo"].value, j["selo"].color = f"{_selo_acao(acao)} · falta concluir", COLOR_WARN
        else:
            j["selo"].value, j["selo"].color = "Sem decisão", TEXT_MUTED
        cor = COLOR_SUCCESS if j["concluido"] else (COLOR_WARN if acao is None or j["aberto"] else COLOR_NADA)
        j["cartao"].border = ft.border.only(left=ft.border.BorderSide(4, cor))
        _atualizar(j["cartao"])

    def recalcular(*_):
        for j in jogadores:
            _mostrar(j)
        punindo = _punindo()
        if punindo and sem_punicao["valor"]:
            sem_punicao["valor"] = None          # alguém passou a ser punido: o report deixa de ser Inválido/Insuficiente
            seg_resultado.selected = set()
        if bloco_resultado.visible == punindo:
            bloco_resultado.visible = not punindo
            _atualizar(bloco_resultado)
        pode_avisar = punindo and reportante_id.isdigit()
        if cb_avisar.visible != pode_avisar:
            cb_avisar.visible = pode_avisar
            if not pode_avisar:
                cb_avisar.value = False          # sem punição não há denúncia bem-sucedida para avisar
            _atualizar(cb_avisar)
        faltas = _faltas()
        pronto = not faltas
        txt_faltam.value = "Pronto para concluir" if pronto else faltas[0]
        txt_faltam.color = COLOR_SUCCESS if pronto else COLOR_WARN
        icone_motivo.name = ft.Icons.CHECK_CIRCLE_ROUNDED if pronto else ft.Icons.RADIO_BUTTON_UNCHECKED_ROUNDED
        icone_motivo.color = COLOR_SUCCESS if pronto else COLOR_WARN
        btn_final.disabled = not pronto
        btn_final.tooltip = ((f"Grava «{sem_punicao['valor']}» no report da GC" if sem_punicao["valor"]
                              else "Aplica a punição e grava o resultado no report") if pronto
                             else "Conclua cada jogador para liberar")
        if pronto:
            _definir_msg("")
        _atualizar(txt_faltam, icone_motivo, btn_final)

    def _jogador(jid):
        return next(x for x in jogadores if x["id"] == str(jid))

    def _alterou(j):
        """Qualquer mudança nos dados do jogador tira o 'concluído' (ele precisa ser concluído de novo)."""
        j["concluido"] = False
        j["aviso"].visible = False
        _atualizar(j["aviso"])
        recalcular()

    def definir_acao(jid, valor):
        j = _jogador(jid)
        j["acao"] = str(valor)
        j["seg"].selected = {str(valor)}
        j["concluido"] = False
        recalcular()

    def abrir_jogador(jid, rolar=True):
        """Abre o leque do jogador e fecha os outros (um de cada vez)."""
        for j in jogadores:
            j["aberto"] = j["id"] == str(jid)
        recalcular()
        if rolar and ao_rolar is not None:
            try:
                ao_rolar(f"jog-{jid}")
            except Exception:
                pass

    def _alternar(jid):
        j = _jogador(jid)
        if j["aberto"]:
            j["aberto"] = False
            recalcular()
        else:
            abrir_jogador(jid, rolar=False)

    def concluir_jogador(jid):
        """Confere só este jogador; se está tudo certo, fecha o leque e abre o próximo que falta."""
        j = _jogador(jid)
        faltas = _faltas_jogador(j)
        if faltas:
            j["aviso"].value = " · ".join(faltas)
            j["aviso"].visible = True
            _atualizar(j["aviso"])
            return False
        j["aviso"].visible = False
        j["concluido"] = True
        j["aberto"] = False
        proximo = next((x for x in jogadores if not x["concluido"]), None)
        if proximo is not None:
            abrir_jogador(proximo["id"])
        else:
            recalcular()
        return True

    def remover(jid):
        j = _jogador(jid)
        jogadores.remove(j)
        cartoes.controls.remove(j["cartao"])
        _atualizar(cartoes)
        recalcular()

    def adicionar(jid, nick="", extra=False):
        jid = str(jid).strip()
        if not jid or any(j["id"] == jid for j in jogadores):
            return False
        j = {"id": jid, "nick": nick, "acao": None, "extra": extra, "aberto": False, "concluido": False, "alerta_manual": False}

        def _mudou(e, it=j):
            v = _selecionado(e)
            if v is not None:
                it["acao"] = v
                _alterou(it)
            elif it["acao"] is not None:   # clicar de novo na ação escolhida não a desfaz
                it["seg"].selected = {str(it["acao"])}
                _atualizar(it["seg"])

        def _escolheu_alerta(e, it=j):
            it["alerta_manual"] = True
            _alterou(it)

        def _escolheu_motivo(e, it=j):
            if not it["alerta_manual"]:      # o motivo sugere o tipo de alerta (Antijogo -> Toxicidade por antijogo)
                it["dd_alerta"].value = alerta_do_motivo(it["dd_motivo"].value)["chave"]
            _alterou(it)

        j["seg"] = Segmentos(ACOES, None, _mudou)
        # Mesma lista do "Tipo de alerta" do Garga; aparece só quando a decisão é Alerta
        j["dd_alerta"] = ft.Dropdown(
            options=[ft.dropdown.Option(key=a["chave"], text=a["nome"]) for a in ALERTAS],
            value=alerta_do_motivo(motivo_padrao)["chave"], label="Tipo de alerta (mensagem enviada ao jogador)",
            visible=False, on_change=_escolheu_alerta, **estilo_campo)
        j["dd_motivo"] = ft.Dropdown(
            options=[ft.dropdown.Option(key=v, text=t) for v, t in MOTIVOS_PUNICAO], value=motivo_padrao,
            label="Motivo da punição", visible=False, on_change=_escolheu_motivo, **estilo_campo)
        j["tf_prova"] = ft.TextField(
            label="Link da prova", hint_text=("Vazio = usa o do report" if prova_do_report else "Cole o link da prova"),
            helper_text=(_link_curto(prova_do_report) if prova_do_report else None),
            helper_style=ft.TextStyle(size=11, color=TEXT_MUTED), tooltip=prova_do_report or None,
            on_change=lambda e, it=j: _alterou(it), **estilo_campo)
        j["tf_desc"] = ft.TextField(**dict(estilo_campo, multiline=True, min_lines=2, max_lines=5, label="Descrição (obrigatória)",
                                           hint_text="O que este jogador fez (pode ser só um espaço)", visible=False,
                                           on_change=lambda e, it=j: _alterou(it)))
        j["linha_prova"] = ft.Row([ft.Container(j["dd_motivo"], expand=2), ft.Container(j["tf_prova"], expand=3)], spacing=12,
                                  vertical_alignment=ft.CrossAxisAlignment.START, visible=False)
        j["aviso"] = ft.Text("", size=12, color=COLOR_DANGER, visible=False)
        j["btn_ok"] = ft.FilledButton("Concluir jogador", icon=ft.Icons.CHECK_ROUNDED, height=40,
                                      on_click=lambda e, i=jid: concluir_jogador(i),
                                      style=ft.ButtonStyle(bgcolor=COLOR_ACCENT, color=BG_BASE, shape=ft.RoundedRectangleBorder(radius=10)))
        j["selo"] = ft.Text("Sem decisão", size=13, weight=ft.FontWeight.BOLD, color=TEXT_MUTED)
        j["seta"] = ft.Icon(ft.Icons.EXPAND_MORE_ROUNDED, size=20, color=TEXT_MUTED)
        j["tx_nick"] = ft.Text(nick or jid, size=15, weight=ft.FontWeight.BOLD, color=TEXT_MAIN, selectable=True, width=260,
                               max_lines=1, overflow=ft.TextOverflow.ELLIPSIS, tooltip=nick or jid)
        j["tx_id"] = ft.Text(jid, size=11, color=TEXT_MUTED, selectable=True, visible=bool(nick))
        # antecedentes (punição ativa, punições, alertas, observações) lidos do perfil logo que o jogador entra: o staff vê
        # na hora, sem abrir o admin do membro. Falha de leitura nunca vira "sem antecedentes".
        j["chip_ant"] = ft.Container(content=ft.Text("Lendo antecedentes…" if consultar_antecedentes is not None else "", size=12,
                                                     weight=ft.FontWeight.BOLD, color=TEXT_MUTED),
                                     bgcolor=BG_INPUT, border_radius=999, padding=ft.padding.symmetric(horizontal=10, vertical=3),
                                     visible=consultar_antecedentes is not None)
        j["ant_box"] = ft.Column([], spacing=6, visible=False)
        j["ant"] = None
        titulo = [ft.Column([j["tx_nick"], j["tx_id"]], spacing=0), j["chip_ant"], ft.Container(expand=True), j["selo"]]
        if extra:
            titulo.append(ft.IconButton(ft.Icons.CLOSE_ROUNDED, icon_size=16, width=32, height=32, tooltip="Remover jogador",
                                        icon_color=TEXT_MUTED, on_click=lambda e, i=jid: remover(i)))
        titulo.append(j["seta"])
        # o cabeçalho inteiro é o botão que abre/fecha o leque
        j["cabeca"] = ft.Container(content=ft.Row(titulo, spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                                   on_click=lambda e, i=jid: _alternar(i), ink=True, border_radius=8,
                                   tooltip="Clique para abrir ou fechar as opções deste jogador")
        j["corpo"] = ft.Column([j["ant_box"], j["seg"], j["dd_alerta"], j["linha_prova"], j["tf_desc"],
                                ft.Row([j["aviso"], ft.Container(expand=True), j["btn_ok"]],
                                       vertical_alignment=ft.CrossAxisAlignment.CENTER)], spacing=12, visible=False)
        # o leque desliza ao abrir/fechar (o tamanho anima e o excesso é cortado)
        j["deslize"] = ft.Container(content=j["corpo"], animate_size=ft.Animation(320, ft.AnimationCurve.EASE_IN_OUT_CUBIC),
                                    clip_behavior=ft.ClipBehavior.HARD_EDGE)
        j["cartao"] = ft.Container(
            content=ft.Column([j["cabeca"], j["deslize"]], spacing=10),
            bgcolor=BG_CARD, border_radius=12, padding=ft.padding.only(left=14, right=14, top=10, bottom=12),
            animate=ft.Animation(260, ft.AnimationCurve.EASE_OUT),
            border=ft.border.only(left=ft.border.BorderSide(4, COLOR_WARN)), key=f"jog-{jid}")
        jogadores.append(j)
        cartoes.controls.append(j["cartao"])
        if consultar_antecedentes is not None:
            consultar_antecedentes(jid, lambda info, i=jid: _antecedentes_chegaram(i, info))
        return True

    _atualizar_real = _atualizar

    def _antecedentes_chegaram(jid, info):
        """Mostra no cartão a punição ativa, o resumo e o histórico (chega em segundo plano)."""
        j = next((x for x in jogadores if x["id"] == jid), None)
        if j is None:
            return
        montado = getattr(j["chip_ant"], "page", None) is not None   # fora da página não há o que atualizar (e nada de update à toa)
        _atualizar = (lambda *c: None) if not montado else _atualizar_real
        if not info or info.get("erro"):
            j["chip_ant"].content.value = "Antecedentes indisponíveis: confira no admin"
            j["chip_ant"].content.color = COLOR_WARN
            _atualizar(j["chip_ant"])
            return
        if info.get("nick"):
            _nick_chegou(jid, info["nick"])
        punicoes, observacoes = info.get("punicoes", []), info.get("observacoes", [])
        r = ant.resumo(punicoes, observacoes)
        j["ant"] = r
        ativas = r["ativas"]
        cor = COLOR_DANGER if ativas else COLOR_WARN if (r["reincidente"] or observacoes) else COLOR_SUCCESS
        texto = ant.texto_selo(r)
        if observacoes and r["n_obs"]:
            texto += f" · {r['n_obs']} observação(ões)"
        if ativas:
            maior = ativas[0]
            texto = f"PUNIÇÃO ATIVA {('C' + str(maior['nivel'])) if maior.get('nivel') else ''} · " + texto
        j["chip_ant"].content.value = texto.replace("  ", " ")
        j["chip_ant"].content.color = BG_BASE
        j["chip_ant"].bgcolor = cor
        linhas = [ft.Text(ant.texto_ativa(a), size=13, weight=ft.FontWeight.BOLD, color=COLOR_DANGER) for a in ativas]
        hist = ant.linhas_historico(punicoes, observacoes)[:8]
        linhas += [ft.Text(t, size=12, color=TEXT_MAIN, selectable=True) for t in hist]
        if not linhas:
            linhas = [ft.Text("Sem punições, alertas ou observações no perfil.", size=12, color=COLOR_SUCCESS)]
        j["ant_box"].controls = linhas
        j["ant_box"].visible = True
        _atualizar(j["chip_ant"], j["ant_box"], j["tx_nick"], j["tx_id"])

    def ao_adicionar_extra(e):
        if not tf_extra.visible:        # 1º clique em "+ jogador": só abre o campo do ID
            tf_extra.visible = True
            try:
                tf_extra.update()
                tf_extra.focus()
            except Exception:
                pass
            return
        if adicionar(tf_extra.value, extra=True):
            novo = tf_extra.value.strip()
            tf_extra.value = ""
            tf_extra.visible = False
            _atualizar(tf_extra, cartoes)
            abrir_jogador(novo, rolar=False)

    # definida ANTES do laço abaixo: com os antecedentes já em cache a resposta chega na mesma chamada de `adicionar` e usa
    # esta função (antes ela vinha depois e dava NameError: "Não foi possível montar a análise" ao reabrir um jogador lido)
    def _nick_chegou(jid, nick):
        """O nick buscado em segundo plano também entra no cartão do jogador (nick em cima, ID embaixo)."""
        j = next((x for x in jogadores if x["id"] == jid), None)
        if j is None or j["nick"] == nick:
            return
        j["nick"] = nick
        j["tx_nick"].value = nick
        j["tx_nick"].tooltip = nick
        j["tx_id"].visible = True
        _atualizar(j["tx_nick"], j["tx_id"])

    for jog in dados.get("jogadores", []):
        adicionar(jog["id"], jog.get("nick", ""))
    if jogadores:
        jogadores[0]["aberto"] = True       # começa com o primeiro jogador aberto

    def payload():
        pares = _pares()
        resultado_sem = None if pares and any(a != "nada" for _, a in pares) else sem_punicao["valor"]
        obs_resultado = " ".join((tf_obs_resultado.value or "").split())[:LIMITE_OBS_RESULTADO] if resultado_sem else ""
        try:
            comentario = ar.gerar_comentario(nome_admin() or "", pares) if pares else ""
        except ValueError:
            comentario = ""
        if resultado_sem:
            nome = (nome_admin() or "").strip()
            comentario = f"{nome} - {resultado_sem}" + (f": {obs_resultado}" if obs_resultado else "") if nome else ""
        itens = []
        for j in jogadores:
            acao = j["acao"] if j["acao"] is not None or not resultado_sem else "nada"   # sem decisão + Inválido = Nada
            nivel = _acao_de(acao) if acao is not None else None
            com_prova = _cartao_ou_ban(j)
            usa_do_report = not (j["tf_prova"].value or "").strip()
            itens.append({
                "id": j["id"], "acao": nivel,
                "rep": ar.rep_automatico(nivel) if isinstance(nivel, int) else None,
                "prova": (PROVA_REPORT if usa_do_report else PROVA_NOVA) if com_prova else "",
                "nova_prova": _prova(j) if com_prova else "",
                "observacao": (j["tf_desc"].value or "").strip() if com_prova else "",
                "motivo_id": (j["dd_motivo"].value or "") if _cartao(j) else "",
                **({"alerta": j["dd_alerta"].value or ""} if j["acao"] == "alerta" else {}),
            })
        punidos = [i for i in itens if i["nova_prova"]]
        primeiro = punidos[0] if punidos else {}
        return {
            "report_id": report_id, "nome": (nome_admin() or "").strip(), "motivo": dados.get("tipo_report", ""),
            "partida": dados.get("id_partida", ""), "jogadores": itens,
            "resultado": resultado_sem or (ar.resultado_sugerido([a for _, a in pares]) if pares else None) or "Sem punição",
            "comentario": comentario,
            "resultado_sem_punicao": resultado_sem or "", "obs_resultado": obs_resultado,
            # dados para APLICAR a punição de verdade (modulos.toxi.aplicar_punicoes): prova, descrição e motivo são de cada
            # jogador (em `jogadores`); estes campos só valem como padrão para quem não os trouxer
            "aplicavel": True, "prova": primeiro.get("nova_prova", ""),
            "prova_do_report": all(i["prova"] == PROVA_REPORT for i in punidos) if punidos else False,
            "descricao": primeiro.get("observacao", ""),
            "motivo_id": next((i["motivo_id"] for i in itens if i["motivo_id"]), motivo_padrao or ""),
            "reportante_id": dados.get("perfil_reportante", ""),
            "alertar_reportante": bool(cb_avisar.value) and cb_avisar.visible,
            "nomes": _nomes_da_partida(),
        }

    def _nomes_da_partida():
        """{id: {"nick", "papel"}} de quem a análise conhece (reportados e reportante), para rotular o Devolver RP."""
        nomes = {}
        rep = str(dados.get("perfil_reportante") or "").strip()
        if rep:
            nomes[rep] = {"nick": str(dados.get("nick_reportante") or "").strip(), "papel": "Reportante"}
        for j in jogadores:
            # quem levou punição/alerta fica como "Punido": o Devolver RP não sugere devolver pontos a ele
            nomes[str(j["id"])] = {"nick": (j.get("nick") or "").strip(), "papel": papel_no_devolver(j["acao"])}
        return nomes

    def simular(e=None):
        faltas = _faltas()
        if faltas:
            _definir_msg("\n".join(faltas))
            return
        _definir_msg("")
        ao_simular(payload())

    btn_final.on_click = simular
    tf_extra.on_submit = ao_adicionar_extra
    recalcular()

    def _icone(icone, dica, ao_clicar):
        return ft.IconButton(icon=icone, icon_size=16, tooltip=dica, on_click=ao_clicar, width=32, height=32,
                             icon_color=TEXT_MUTED, style=ft.ButtonStyle(padding=0))

    ident_report = identificacao_report(dados, consultar_nick, ao_nick=_nick_chegou)
    partes = ident_report.partes if ident_report.controle is not None else SimpleNamespace(reportante=None, partida=None, reportados=None)
    # #id com a partida ao lado; embaixo, quem reportou -> quem foi reportado (lado a lado, a seta mostra o sentido)
    titulo_report = ft.Row([ft.Text(f"#{report_id}", size=24, weight=ft.FontWeight.BOLD, color=TEXT_MAIN, selectable=True),
                            *([partes.partida] if partes.partida is not None else [])],
                           spacing=14, vertical_alignment=ft.CrossAxisAlignment.CENTER)
    quem = [c for c in (partes.reportante,
                        ft.Icon(ft.Icons.ARROW_FORWARD_ROUNDED, size=18, color=TEXT_MUTED) if partes.reportante is not None and partes.reportados is not None else None,
                        partes.reportados) if c is not None]
    # nunca quebra de linha: reportante à esquerda, reportados à direita
    linha_pessoas = ft.Row(quem, spacing=10, wrap=False, alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                           vertical_alignment=ft.CrossAxisAlignment.CENTER) if quem else None
    topo = ft.Container(
        content=ft.Row([
            ft.Column([titulo_report, *([linha_pessoas] if linha_pessoas is not None else [])], spacing=8, expand=True),
            _icone(ft.Icons.OPEN_IN_NEW_ROUNDED, "Abrir este report na GC", lambda e: abrir_report()),
            _icone(ft.Icons.LINK_ROUNDED, "Copiar o link deste report", lambda e: copiar_url()),
        ], spacing=12, vertical_alignment=ft.CrossAxisAlignment.START),
        padding=ft.padding.symmetric(horizontal=24, vertical=16))

    corpo = ft.Column([
        ft.Column([
            cartoes,
            ft.Row([tf_extra, ft.TextButton("Adicionar jogador", icon=ft.Icons.PERSON_ADD_ROUNDED,
                                            on_click=ao_adicionar_extra, tooltip="Mais um jogador a punir")], spacing=10),
        ], spacing=8),
        bloco_resultado,
    ], spacing=16)

    rodape = ft.Container(
        content=ft.Column([
            faixa_erro,
            cb_avisar,
            ft.Row([ft.Container(content=ft.Row([icone_motivo, txt_faltam], spacing=8), expand=True,
                                 padding=ft.padding.symmetric(horizontal=4, vertical=6)),
                    btn_final], spacing=12, vertical_alignment=ft.CrossAxisAlignment.CENTER),
        ], spacing=12),
        bgcolor=BG_CARD, padding=ft.padding.symmetric(horizontal=24, vertical=16),
        shadow=ft.BoxShadow(blur_radius=16, offset=ft.Offset(0, -4), color="#00000040"))

    controle = ft.Column([topo, corpo, rodape], spacing=0)
    painel = SimpleNamespace(controle=controle, payload=payload, simular=simular, adicionar=adicionar, jogadores=jogadores,
                           msg=msg, recalcular=recalcular, definir_acao=definir_acao, topo=topo, corpo=corpo, rodape=rodape,
                           faixa_erro=faixa_erro, btn_final=btn_final, txt_faltam=txt_faltam, simplificado=True,
                           seg_resultado=seg_resultado, tf_obs_resultado=tf_obs_resultado, bloco_resultado=bloco_resultado,
                           concluir_jogador=concluir_jogador, abrir_jogador=abrir_jogador, carregar_nicks=ident_report.carregar)
    ident_report.carregar()   # o nick que faltar é buscado já (serviço em segundo plano com cache), sem esperar clique
    return painel
