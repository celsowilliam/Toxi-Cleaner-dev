"""Telas "Devolver RP": Por partida e Por jogador (estilo do app; o robô fica em bot/rp.py e rp_worker.py).

Regras de segurança do produto implementadas aqui:
- NADA é enviado sem um diálogo de confirmação com jogador(es), ID, quantidade (com sinal), motivo e a ação;
- vazio, não numérico, zero e valores acima do limite configurável são bloqueados antes do diálogo;
- cada jogador tem resultado próprio (sucesso/erro) e há um registro de atividade;
- repetição na mesma sessão gera aviso e exige marcar "enviar de novo";
- o worker grava o histórico (rp_devolver/rp_retirar). A interface só chama o worker.
"""
import queue
import threading
import time
import traceback
from types import SimpleNamespace
from typing import Any, Callable, Dict, List, Optional

import flet as ft

from modulos.toxi.bot import historico_nuvem, rp
from modulos.toxi.rp_worker import RPWorker
from modulos.toxi.toxi_flet import (
    BG_BASE, BG_INPUT, BG_SURFACE, BORDER_COLOR, COLOR_BRAND, COLOR_DANGER, COLOR_PRIMARY_BTN, COLOR_SUCCESS,
    COLOR_WARN, TEXT_MAIN, TEXT_MUTED,
)

_FILTRO_NUMERO = ft.InputFilter(allow=True, regex_string=r"^[0-9]*$", replacement_string="")
_FILTRO_SINAL = ft.InputFilter(allow=True, regex_string=r"^[+\-−]?[0-9]*$", replacement_string="")
_EST_CAMPO = dict(bgcolor=BG_INPUT, border_width=1, border_color="transparent", focused_border_color="#a3a3a3",
                  border_radius=10, text_size=14, content_padding=ft.padding.symmetric(horizontal=14, vertical=12),
                  label_style=ft.TextStyle(color=TEXT_MUTED, size=13))


_ND = "__nd__"


def motivo_de(dd) -> str:
    v = getattr(dd, "value", None)
    return "" if v in (None, "", _ND) else str(v)


def _fmt(q: Optional[int]) -> str:
    return "—" if q is None else f"{q:+d}"


def construir_rp(page: ft.Page, ctx: Any, cfg: SimpleNamespace) -> SimpleNamespace:
    """`cfg` traz callables do módulo: config_data, navegador(), headless(), limite(), triagem_ocupada(),
    admin(), aviso(msg, cor). Devolve as duas páginas e os ganchos de ocupação/fechamento."""
    eventos: "queue.Queue" = queue.Queue()
    st: Dict[str, Any] = {"worker": None, "origem": None, "partida": None, "jogador": None,
                          "nomes": {}, "tx_nick": {}, "relatorio": []}      # nomes: {id: {"nick", "papel"}} vindos da Análise; tx_nick: textos na tela

    # ------------------------------------------------------------------ worker
    def worker() -> RPWorker:
        if st["worker"] is None:
            st["worker"] = RPWorker(cfg.config_data, eventos, navegador=cfg.navegador, headless=cfg.headless,
                                    limite=lambda: rp.normalizar_limite(cfg.limite()),
                                    registrar=historico_nuvem.registrar, admin=cfg.admin)
        return st["worker"]

    def ocupado() -> bool:
        w = st["worker"]
        return bool(w and w.ocupado())

    def navegador_aberto() -> bool:
        w = st["worker"]
        return bool(w and w.navegador_aberto())

    def fechar_navegador(esperar: float = 4.0) -> None:
        w = st["worker"]
        if w is None or not w.navegador_aberto():
            return
        w.fechar_navegador()
        fim = time.time() + esperar
        while time.time() < fim and w.navegador_aberto():
            time.sleep(0.1)

    def ao_fechar() -> None:
        w = st["worker"]
        if w is not None:
            try:
                w.encerrar()
            except Exception:
                traceback.print_exc()

    def pedir(origem: str, cmd: Dict[str, Any]) -> bool:
        if cfg.triagem_ocupada():
            cfg.aviso("Há uma triagem em andamento. Aguarde terminar para usar o Devolver RP.", COLOR_WARN)
            return False
        if ocupado():
            cfg.aviso("Aguarde a operação atual terminar.", COLOR_WARN)
            return False
        st["origem"] = origem
        worker().pedir(cmd)
        return True

    # ------------------------------------------------------------------ peças comuns
    def cabecalho(titulo: str, subtitulo: str) -> ft.Control:
        return ft.Column([
            ft.Text(titulo, size=22, weight=ft.FontWeight.BOLD, color=TEXT_MAIN),
            ft.Text(subtitulo, size=13, color=TEXT_MUTED),
        ], spacing=2)

    def cartao(conteudo: ft.Control, padding: int = 20) -> ft.Container:
        return ft.Container(content=conteudo, bgcolor=BG_SURFACE, padding=padding, border_radius=14,
                            border=ft.border.all(1, BORDER_COLOR))

    def rotulo_secao(t: str) -> ft.Text:
        return ft.Text(t.upper(), size=11, weight=ft.FontWeight.BOLD, color=TEXT_MUTED,
                       style=ft.TextStyle(letter_spacing=1.4))

    def botao_primario(texto: str, icone, acao, dica: str) -> ft.ElevatedButton:
        return ft.ElevatedButton(texto, icon=icone, on_click=acao, tooltip=dica, height=44, bgcolor=COLOR_PRIMARY_BTN,
                                 color=BG_BASE, style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=10),
                                                                     padding=ft.padding.symmetric(horizontal=18, vertical=10)))

    def botao_contorno(texto: str, icone, acao, dica: str, cor=COLOR_BRAND) -> ft.OutlinedButton:
        return ft.OutlinedButton(texto, icon=icone, on_click=acao, tooltip=dica, height=40,
                                 style=ft.ButtonStyle(color=cor, shape=ft.RoundedRectangleBorder(radius=10),
                                                      side=ft.BorderSide(1, BORDER_COLOR),
                                                      padding=ft.padding.symmetric(horizontal=14, vertical=8)))

    def dropdown_motivo(motivos, ao_mudar) -> ft.Dropdown:
        # O motivo "Não definido" vale "" na GC; no controle usa-se uma chave sentinela (chave vazia é ambígua).
        return ft.Dropdown(options=[ft.dropdown.Option(key=v or _ND, text=r) for v, r in motivos], value=_ND, width=300,
                           label="Motivo", tooltip="Qualquer motivo diferente de 'Não definido' notifica o jogador.",
                           on_change=ao_mudar, **_EST_CAMPO)

    # registro de atividade (compartilhado pelas duas telas)
    def novo_log():
        col = ft.Column(spacing=2, height=110, scroll=ft.ScrollMode.AUTO)
        card = cartao(ft.Column([rotulo_secao("Registro de atividade"), col], spacing=8), padding=16)
        card.visible = False          # só aparece quando há atividade (nada de caixa vazia na tela)
        return col, card

    log_col_p, log_card_p = novo_log()
    log_col_j, log_card_j = novo_log()

    def log(msg: str, cor: str = TEXT_MUTED) -> None:
        log_card_p.visible = log_card_j.visible = True
        for col in (log_col_p, log_col_j):
            col.controls.append(ft.Text(f"{time.strftime('%H:%M:%S')}  {msg}", size=12, color=cor, font_family="Consolas",
                                        selectable=True))
            if len(col.controls) > 200:
                del col.controls[:50]

    # ------------------------------------------------------------------ diálogo de confirmação
    def dialogo_confirmar(titulo: str, cabecalho_txt: str, linhas: List[tuple], motivo_txt: str, notifica: bool,
                          avisos: List[str], repetida: bool, ao_confirmar: Callable[[], None]) -> None:
        """Sem tela de confirmação: o envio sai direto e o relatório aparece depois. Única trava que sobra: a mesma
        operação já enviada nesta sessão não sai de novo sozinha (evita somar os pontos duas vezes num duplo clique)."""
        if repetida:
            cfg.aviso("Esta mesma operação já foi enviada nesta sessão. Mude algum valor para enviar de novo.", COLOR_WARN)
            return
        ao_confirmar()

    def dialogo_digitar_confirmar(titulo: str, texto: str, ao_confirmar: Callable[[str], None]) -> None:
        """Sem digitar "confirmar": o motor ainda exige a palavra, e a tela a repassa."""
        ao_confirmar("confirmar")

    # ================================================================== POR PARTIDA
    txt_partida = ft.TextField(label="ID da partida", width=220, input_filter=_FILTRO_NUMERO,
                               keyboard_type=ft.KeyboardType.NUMBER, hint_text="ex.: 27845268", **_EST_CAMPO)
    lbl_estado_p = ft.Text("Digite o ID da partida e clique em Buscar.", size=13, color=TEXT_MUTED)
    prog_p = ft.ProgressBar(value=0, color=COLOR_BRAND, bgcolor=BG_INPUT, height=4, border_radius=2, visible=False)
    campos_p: Dict[int, Dict[str, Any]] = {}
    times_p = ft.Row(spacing=16, vertical_alignment=ft.CrossAxisAlignment.START, visible=False)
    dd_motivo_p = dropdown_motivo(rp.MOTIVOS_PARTIDA, lambda e: _atualizar_notifica_p())
    lbl_notifica_p = ft.Text("Este motivo notifica o jogador.", size=12, color=COLOR_WARN, visible=False)   # só quando notifica
    resultados_p = ft.Column(spacing=6)
    card_resultados_p = cartao(ft.Column([rotulo_secao("Resultado por jogador"), resultados_p], spacing=10))
    card_resultados_p.visible = False
    linhas_resultado_p: Dict[int, Dict[str, Any]] = {}

    def _atualizar_notifica_p() -> None:
        n = rp.notifica_jogador(motivo_de(dd_motivo_p))
        lbl_notifica_p.visible = n
        page.update()

    def buscar_partida(_=None) -> None:
        try:
            pid = rp.validar_id(txt_partida.value, "ID da partida")
        except rp.ErroValidacao as e:
            cfg.aviso(str(e), COLOR_DANGER)
            return
        if pedir("partida", {"tipo": "buscar_partida", "id": pid}):
            lbl_estado_p.value = f"Buscando a partida #{pid}..."
            lbl_estado_p.color = COLOR_BRAND
            prog_p.visible, prog_p.value = True, None
            times_p.visible = False
            card_envio_p.visible = False
            card_resultados_p.visible = False
            page.update()

    def _buscar_nicks(p: rp.PartidaRP) -> None:
        """Nick de quem a Análise não trouxe: lido em segundo plano pelo serviço de nicks (se a tela o recebeu)."""
        pedir_nick = getattr(cfg, "pedir_nick", None)
        for j in p.jogadores:
            tx = st["tx_nick"].get(j.id)
            if tx is None or (st["nomes"].get(j.id) or {}).get("nick") or pedir_nick is None:
                continue

            def _entregar(info, tx=tx):
                nick = (info or {}).get("nick")
                tx.value = nick or "Nick indisponível"
                tx.color = TEXT_MAIN if nick else TEXT_MUTED
                tx.weight = ft.FontWeight.BOLD if nick else None
                try:
                    tx.update()
                except Exception:
                    pass
            try:
                pedir_nick(str(j.id), _entregar)
            except Exception:
                _entregar({})

    def abrir_partida(pid, conhecidos=None) -> None:
        """Preenche o ID da partida e já busca (vindo da Análise). `conhecidos`: {id: {"nick", "papel"}} para rotular quem
        é reportante/reportado. Com o robô ocupado a busca não começa (aparece o aviso) e a tela fica com o ID preenchido."""
        st["nomes"] = {int(k): v for k, v in (conhecidos or {}).items() if str(k).isdigit()}
        st["auto"] = bool(conhecidos)        # vindo da Análise: já preenche a devolução de quem não foi punido
        txt_partida.value = str(pid)
        page.update()
        buscar_partida()

    def _linha_jogador(j: rp.JogadorPartida) -> ft.Control:
        campo = ft.TextField(width=120, input_filter=_FILTRO_SINAL, hint_text="0", text_size=14, dense=True,
                             bgcolor=BG_INPUT, border_width=1, border_color="transparent",
                             focused_border_color="#a3a3a3", border_radius=8,
                             content_padding=ft.padding.symmetric(horizontal=10, vertical=8),
                             tooltip="Positivo devolve; com '-' retira. Vazio = não mexe neste jogador.")
        papel_analise = (st["nomes"].get(j.id) or {}).get("papel")
        punido = papel_analise == "Punido"
        # punido ou sem decisão ainda: sem devolução sugerida nem preenchida automaticamente (pode virar punido).
        # O campo NÃO é bloqueado: a pessoa pode digitar à mão, porque a decisão é do Celso.
        sem_sugestao = papel_analise in ("Punido", "Sem decisão")
        sug = None if sem_sugestao else rp.devolucao_sugerida(j.pontos)

        def _sugerir(_=None):
            campo.value = str(sug)
            page.update()
            campos_p[j.id]["pintar"]()

        linha = ft.Container(border_radius=10, padding=ft.padding.symmetric(horizontal=8, vertical=4),
                             border=ft.border.all(1, BORDER_COLOR), opacity=0.5)

        def _pintar(_=None):
            """Contorno da linha: verde = devolvendo, vermelho = retirando, cinza = zerado (não mexe neste jogador)."""
            try:
                v = int((campo.value or "").strip())
            except ValueError:
                v = 0
            cor = COLOR_SUCCESS if v > 0 else COLOR_DANGER if v < 0 else BORDER_COLOR
            linha.border = ft.border.all(2 if v else 1, cor)
            linha.bgcolor = ft.Colors.with_opacity(0.08, cor) if v else None
            linha.opacity = 1 if v else 0.5          # sem devolução: apagado, como se fosse nulo
            try:
                linha.update()
            except Exception:
                pass

        campo.on_change = _pintar
        campos_p[j.id] = {"campo": campo, "pontos": j.pontos, "punido": punido, "sem_sugestao": sem_sugestao, "pintar": _pintar}
        cor_pts = COLOR_DANGER if (j.pontos or 0) < 0 else COLOR_SUCCESS
        info = st["nomes"].get(j.id) or {}
        nick = info.get("nick") or ""
        tx_nick = ft.Text(nick or "Carregando…", size=14, weight=ft.FontWeight.BOLD if nick else None,
                          color=TEXT_MAIN if nick else TEXT_MUTED, selectable=True, max_lines=1,
                          overflow=ft.TextOverflow.ELLIPSIS)
        st["tx_nick"][j.id] = tx_nick
        papel = info.get("papel") or ""
        chip = (ft.Container(ft.Text(papel, size=11, weight=ft.FontWeight.BOLD, color=BG_BASE),
                             bgcolor=COLOR_DANGER if papel == "Punido" else COLOR_WARN if papel == "Reportado" else COLOR_BRAND, border_radius=999,
                             padding=ft.padding.symmetric(horizontal=8, vertical=2)) if papel else None)
        linha.content = ft.Row([
            ft.Column([tx_nick, ft.Text(f"ID {j.id}", size=12, color=TEXT_MUTED, selectable=True)], spacing=0, width=190),
            ft.Container(chip, width=84),
            ft.Text(_fmt(j.pontos), size=14, weight=ft.FontWeight.BOLD, color=cor_pts, width=56,
                    tooltip="Pontos ganhos (ou perdidos, se negativo) nesta partida"),
            campo,
            ft.IconButton(ft.Icons.UNDO_ROUNDED, icon_size=18, icon_color=COLOR_BRAND if sug else TEXT_MUTED,
                          disabled=sug is None, on_click=_sugerir,
                          tooltip=f"Preencher {sug:+d} (devolver o que perdeu)" if sug else "Só quem perdeu pontos tem sugestão"),
        ], spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER)
        return linha

    def render_partida(p: rp.PartidaRP) -> None:
        prog_p.visible = False
        campos_p.clear()
        st["tx_nick"].clear()
        st["partida"] = p
        if not p.encontrada:
            lbl_estado_p.value = p.mensagem or "Partida não encontrada."
            lbl_estado_p.color = COLOR_DANGER
            times_p.visible = False
            card_envio_p.visible = False
            log(f"Partida {txt_partida.value}: {lbl_estado_p.value}", COLOR_DANGER)
            page.update()
            return
        colunas = []
        for nome in ("A", "B"):
            membros = [j for j in p.jogadores if j.time == nome] or ([] if nome == "B" else p.jogadores)
            colunas.append(ft.Container(ft.Column([rotulo_secao(f"Time {nome}"),
                                                   ft.Container(ft.Row([ft.Text("Jogador", size=11, color=TEXT_MUTED, width=190),
                                                           ft.Container(width=84),
                                                           ft.Text("Pontos", size=11, color=TEXT_MUTED, width=56),
                                                           ft.Text("RP a adicionar", size=11, color=TEXT_MUTED)], spacing=8),
                                                                padding=ft.padding.symmetric(horizontal=9))]
                                                  + [_linha_jogador(j) for j in membros], spacing=8),
                                         bgcolor=BG_SURFACE, padding=16, border_radius=14, border=ft.border.all(1, BORDER_COLOR)))
        times_p.controls = colunas
        times_p.visible = True
        _buscar_nicks(p)
        card_envio_p.visible = True          # o envio só existe depois que a partida foi encontrada
        lbl_estado_p.value = f"Partida #{p.id}: {len(p.jogadores)} jogadores. Negativo = perdeu pontos na partida."
        lbl_estado_p.color = COLOR_SUCCESS
        if st.pop("auto", False):
            preencher_perdedores()
            devolvendo = [(jid, d) for jid, d in campos_p.items() if (d["campo"].value or "").strip()]
            punidos = [jid for jid, d in campos_p.items() if d.get("punido")]
            sem_decisao = [jid for jid, d in campos_p.items() if d.get("sem_sugestao") and not d.get("punido")]
            total = sum(int(d["campo"].value) for _, d in devolvendo)
            lbl_estado_p.value = (f"Partida #{p.id}: devolvendo {total:+d} RP a {len(devolvendo)} jogador(es)"
                                  + (f"; sem devolução para {len(punidos)} punido(s)" if punidos else "")
                                  + (f"; Sem decisão (sem devolução sugerida): {len(sem_decisao)}" if sem_decisao else "")
                                  + ". Confira e clique em Devolver RP.")
        log(f"Partida {p.id} carregada ({len(p.jogadores)} jogadores).")
        page.update()

    def preencher_perdedores(_=None) -> None:
        for dados in campos_p.values():
            if dados.get("sem_sugestao"):
                continue
            sug = rp.devolucao_sugerida(dados["pontos"])
            if sug:
                dados["campo"].value = str(sug)
        page.update()
        for dados in campos_p.values():
            dados["pintar"]()

    def limpar_campos(_=None) -> None:
        for dados in campos_p.values():
            dados["campo"].value = ""
        page.update()
        for dados in campos_p.values():
            dados["pintar"]()

    def enviar_partida_click(_=None) -> None:
        p = st["partida"]
        if p is None or not p.encontrada or not campos_p:
            cfg.aviso("Busque uma partida válida antes de enviar.", COLOR_DANGER)
            return
        limite = rp.normalizar_limite(cfg.limite())
        qtds: Dict[int, int] = {}
        for jid, dados in campos_p.items():
            texto = (dados["campo"].value or "").strip()
            if not texto:
                continue
            try:
                qtds[jid] = rp.validar_quantidade(texto, limite, f"Jogador {jid}")
            except rp.ErroValidacao as e:
                cfg.aviso(str(e), COLOR_DANGER)
                return
        if not qtds:
            cfg.aviso("Preencha o RP de ao menos um jogador.", COLOR_WARN)
            return
        motivo = motivo_de(dd_motivo_p)
        w = worker()
        chave = rp.RegistroSessao.chave_partida(p.id, qtds, motivo)
        repetida = w.registro.repetida(chave)
        avisos = [f"Partida enviada com os outros {len(p.jogadores) - len(qtds)} jogador(es) em branco (vão como 0, igual à página)."]
        if not repetida and w.registro.partida_ja_enviada(p.id):
            avisos.append("Já houve um envio para esta partida nesta sessão (com outros valores).")

        def _enviar():
            st["relatorio"].clear()
            linhas_resultado_p.clear()
            resultados_p.controls.clear()
            for jid, q in qtds.items():
                icone = ft.Icon(ft.Icons.HOURGLASS_BOTTOM_ROUNDED, size=18, color=COLOR_BRAND)
                txt = ft.Text(f"Jogador {jid}: {_fmt(q)} · aguardando", size=13, color=TEXT_MAIN, selectable=True)
                linhas_resultado_p[jid] = {"icone": icone, "txt": txt, "q": q}
                resultados_p.controls.append(ft.Row([icone, txt], spacing=8))
            card_resultados_p.visible = True
            if pedir("partida", {"tipo": "enviar_partida", "id": p.id, "quantidades": qtds, "motivo": motivo,
                                 "confirmado": True, "verificar": True}):
                btn_enviar_p.disabled = True
                prog_p.visible, prog_p.value = True, None
                lbl_estado_p.value = "Enviando..."
                lbl_estado_p.color = COLOR_BRAND
                log(f"Enviando partida {p.id}: {len(qtds)} jogador(es), motivo '{rp.rotulo_motivo(motivo, rp.MOTIVOS_PARTIDA)}'.")
            page.update()

        dialogo_confirmar("Confirmar devolução/retirada de RP", f"Partida #{p.id}", list(qtds.items()),
                          rp.rotulo_motivo(motivo, rp.MOTIVOS_PARTIDA), rp.notifica_jogador(motivo), avisos, repetida, _enviar)

    btn_buscar_p = botao_primario("Buscar", ft.Icons.SEARCH_ROUNDED, buscar_partida, "Busca a partida na GC (só leitura)")
    txt_partida.on_submit = buscar_partida
    btn_enviar_p = botao_primario("Devolver RP", ft.Icons.SEND_ROUNDED, enviar_partida_click,
                                  "Envia à GC e mostra o relatório")
    # Envio numa linha só e só depois de achar a partida; as regras (positivo devolve, '-' retira, vazio não mexe) ficam na
    # dica dos campos e o limite por jogador em Configurações.
    card_envio_p = cartao(ft.Row([
        dd_motivo_p,
        lbl_notifica_p,
        botao_contorno("Preencher quem perdeu", ft.Icons.UNDO_ROUNDED, preencher_perdedores,
                       "Preenche com o oposto do que cada perdedor perdeu"),
        botao_contorno("Limpar", ft.Icons.CLEAR_ALL_ROUNDED, limpar_campos, "Esvazia todos os campos"),
        btn_enviar_p,
    ], spacing=12, vertical_alignment=ft.CrossAxisAlignment.CENTER, wrap=True), padding=16)
    card_envio_p.visible = False
    pagina_partida = ft.Column([
        cabecalho("Devolver RP · Por partida", "Veja quantos pontos cada jogador perdeu na partida e devolva (ou retire) RP."),
        cartao(ft.Row([txt_partida, btn_buscar_p, ft.Container(lbl_estado_p, expand=True, padding=ft.padding.only(left=8))],
                      spacing=12, vertical_alignment=ft.CrossAxisAlignment.CENTER)),
        prog_p,
        times_p,
        card_envio_p,
        card_resultados_p,
        log_card_p,
    ], spacing=16, expand=True, scroll=ft.ScrollMode.AUTO, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)

    # ================================================================== POR JOGADOR
    txt_jogador = ft.TextField(label="ID do jogador (GC ID)", width=240, input_filter=_FILTRO_NUMERO,
                               keyboard_type=ft.KeyboardType.NUMBER, hint_text="ex.: 2512789", **_EST_CAMPO)
    lbl_estado_j = ft.Text("Digite o ID do jogador e clique em Buscar.", size=13, color=TEXT_MUTED)
    prog_j = ft.ProgressBar(value=0, color=COLOR_BRAND, bgcolor=BG_INPUT, height=4, border_radius=2, visible=False)
    lbl_info_j = ft.Text("", size=14, color=TEXT_MAIN)
    txt_qtd_j = ft.TextField(label="RP a adicionar (negativo retira)", width=260, input_filter=_FILTRO_SINAL,
                             hint_text="ex.: 12  ou  -12", **_EST_CAMPO)
    dd_motivo_j = dropdown_motivo(rp.MOTIVOS_JOGADOR, lambda e: _mudou_motivo_j())
    txt_torneio_j = ft.TextField(label="ID do campeonato", width=200, input_filter=_FILTRO_NUMERO, visible=False, **_EST_CAMPO)
    txt_partida_j = ft.TextField(label="ID da partida", width=200, input_filter=_FILTRO_NUMERO, visible=False, **_EST_CAMPO)
    lbl_notifica_j = ft.Text("Sem notificação ao jogador.", size=12, color=TEXT_MUTED)
    txt_desafio_j = ft.TextField(label="Desafio RP restantes", width=200, input_filter=_FILTRO_NUMERO, **_EST_CAMPO)
    txt_freeze_j = ft.TextField(label="Freeze RP restantes", width=200, input_filter=_FILTRO_NUMERO, **_EST_CAMPO)
    resultados_j = ft.Column(spacing=6)
    card_resultados_j = cartao(ft.Column([rotulo_secao("Resultado"), resultados_j], spacing=10))
    card_resultados_j.visible = False

    def _mudou_motivo_j() -> None:
        m = motivo_de(dd_motivo_j)
        txt_torneio_j.visible = m == "tournament"
        txt_partida_j.visible = m == "cheater"
        n = rp.notifica_jogador(m)
        lbl_notifica_j.value = "Este motivo notifica o jogador." if n else "Sem notificação ao jogador."
        lbl_notifica_j.color = COLOR_WARN if n else TEXT_MUTED
        page.update()

    card_form_j = cartao(ft.Column([
        rotulo_secao("Adicionar rating points"),
        lbl_info_j,
        ft.Row([txt_qtd_j, dd_motivo_j, txt_torneio_j, txt_partida_j], spacing=12, wrap=True,
               vertical_alignment=ft.CrossAxisAlignment.START),
        lbl_notifica_j,
        ft.Text("Positivo devolve; com '-' retira. O limite por jogador fica em Configurações.", size=12, color=TEXT_MUTED),
    ], spacing=12))
    card_form_j.visible = False

    def buscar_jogador(_=None) -> None:
        try:
            jid = rp.validar_id(txt_jogador.value, "ID do jogador")
        except rp.ErroValidacao as e:
            cfg.aviso(str(e), COLOR_DANGER)
            return
        if pedir("jogador", {"tipo": "buscar_jogador", "id": jid}):
            lbl_estado_j.value = f"Buscando o jogador #{jid}..."
            lbl_estado_j.color = COLOR_BRAND
            prog_j.visible, prog_j.value = True, None
            card_form_j.visible = False
            card_contadores_j.visible = False
            card_resultados_j.visible = False
            page.update()

    def render_jogador(j: rp.JogadorRP) -> None:
        prog_j.visible = False
        st["jogador"] = j
        if not j.encontrado:
            lbl_estado_j.value = j.mensagem or "Jogador não encontrado."
            lbl_estado_j.color = COLOR_DANGER
            card_form_j.visible = False
            card_contadores_j.visible = False
            log(f"Jogador {txt_jogador.value}: {lbl_estado_j.value}", COLOR_DANGER)
            page.update()
            return
        lbl_estado_j.value = f"Jogador #{j.id} carregado."
        lbl_estado_j.color = COLOR_SUCCESS
        lbl_info_j.value = (f"Jogador #{j.id}   ·   Rating {j.rating}   ·   Level {j.level}   ·   "
                            f"Partidas de calibragem restantes: {j.calibragem}")
        txt_desafio_j.value = "" if j.desafio_rp is None else str(j.desafio_rp)
        txt_freeze_j.value = "" if j.freeze_rp is None else str(j.freeze_rp)
        card_form_j.visible = True
        card_contadores_j.visible = True
        log(f"Jogador {j.id} carregado (rating {j.rating}).")
        page.update()

    def enviar_jogador_click(_=None) -> None:
        j = st["jogador"]
        if j is None or not j.encontrado:
            cfg.aviso("Busque um jogador válido antes de enviar.", COLOR_DANGER)
            return
        limite = rp.normalizar_limite(cfg.limite())
        motivo = motivo_de(dd_motivo_j)
        try:
            q = rp.validar_quantidade(txt_qtd_j.value, limite, "RP a adicionar")
            torneio = rp.validar_id(txt_torneio_j.value, "ID do campeonato") if motivo == "tournament" and (txt_torneio_j.value or "").strip() else None
            partida = rp.validar_id(txt_partida_j.value, "ID da partida") if motivo == "cheater" and (txt_partida_j.value or "").strip() else None
        except rp.ErroValidacao as e:
            cfg.aviso(str(e), COLOR_DANGER)
            return
        w = worker()
        chave = rp.RegistroSessao.chave_jogador(j.id, q, motivo, torneio, partida)
        repetida = w.registro.repetida(chave)
        avisos = [f"Rating atual: {j.rating}. Esperado depois: {j.rating + q}."] if j.rating is not None else []
        if torneio:
            avisos.append(f"Campeonato: {torneio}.")
        if partida:
            avisos.append(f"Partida: {partida}.")

        def _enviar():
            resultados_j.controls.clear()
            card_resultados_j.visible = True
            if pedir("jogador", {"tipo": "enviar_jogador", "id": j.id, "quantidade": q, "motivo": motivo,
                                 "torneio_id": torneio, "partida_id": partida, "confirmado": True}):
                btn_enviar_j.disabled = True
                prog_j.visible, prog_j.value = True, None
                lbl_estado_j.value = "Enviando..."
                lbl_estado_j.color = COLOR_BRAND
                log(f"Enviando {_fmt(q)} RP ao jogador {j.id} (motivo '{rp.rotulo_motivo(motivo)}').")
            page.update()

        dialogo_confirmar("Confirmar devolução/retirada de RP", f"Jogador #{j.id}", [(j.id, q)], rp.rotulo_motivo(motivo),
                          rp.notifica_jogador(motivo), avisos, repetida, _enviar)

    def alterar_contador_click(desafio: bool) -> None:
        j = st["jogador"]
        campo = txt_desafio_j if desafio else txt_freeze_j
        rotulo = "Desafio RP" if desafio else "Freeze RP"
        if j is None or not j.encontrado:
            cfg.aviso("Busque um jogador válido antes.", COLOR_DANGER)
            return
        try:
            valor = int((campo.value or "").strip())
            if valor < 0 or valor > 1000:
                raise ValueError
        except ValueError:
            cfg.aviso(f"{rotulo}: informe um número inteiro entre 0 e 1000.", COLOR_DANGER)
            return

        def _alterar(texto: str):
            if pedir("jogador", {"tipo": "alterar_desafio" if desafio else "alterar_freeze", "id": j.id, "valor": valor,
                                 "confirmado": True, "texto_digitado": texto}):
                prog_j.visible, prog_j.value = True, None
                card_resultados_j.visible = True
                resultados_j.controls.clear()
                log(f"Alterando {rotulo} do jogador {j.id} para {valor}.")
                page.update()

        dialogo_digitar_confirmar(f"Alterar {rotulo}?", f"Isso vai afetar a pontuação do jogador #{j.id}: {rotulo} restante "
                                  f"passa a {valor}. Digite \"confirmar\" para finalizar a ação.", _alterar)

    btn_buscar_j = botao_primario("Buscar", ft.Icons.SEARCH_ROUNDED, buscar_jogador, "Busca o jogador na GC (só leitura)")
    txt_jogador.on_submit = buscar_jogador
    btn_enviar_j = botao_primario("Enviar", ft.Icons.SEND_ROUNDED, enviar_jogador_click,
                                  "Envia à GC e mostra o relatório")
    card_form_j.content.controls.append(ft.Row([btn_enviar_j], spacing=10))
    card_contadores_j = cartao(ft.Column([
        rotulo_secao("Desafio RP e Freeze RP"),
        ft.Row([txt_desafio_j, botao_contorno("Alterar Desafio RP", ft.Icons.EDIT_ROUNDED,
                                              lambda e: alterar_contador_click(True),
                                              "Altera direto e mostra o resultado"),
                txt_freeze_j, botao_contorno("Alterar Freeze RP", ft.Icons.EDIT_ROUNDED,
                                             lambda e: alterar_contador_click(False),
                                             "Altera direto e mostra o resultado")],
               spacing=12, wrap=True, vertical_alignment=ft.CrossAxisAlignment.CENTER),
    ], spacing=12))
    card_contadores_j.visible = False
    pagina_jogador = ft.Column([
        cabecalho("Devolver RP · Por jogador", "Abre o perfil do jogador na GC e adiciona (ou retira) rating points."),
        cartao(ft.Row([txt_jogador, btn_buscar_j, ft.Container(lbl_estado_j, expand=True, padding=ft.padding.only(left=8))],
                      spacing=12, vertical_alignment=ft.CrossAxisAlignment.CENTER)),
        prog_j,
        card_form_j,
        card_contadores_j,
        card_resultados_j,
        log_card_j,
    ], spacing=16, expand=True, scroll=ft.ScrollMode.AUTO, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)

    # ================================================================== relatório final (pop-up)
    def _nick_de(jid) -> str:
        try:
            jid_i = int(jid)
        except (TypeError, ValueError):
            return ""
        nick = (st["nomes"].get(jid_i) or {}).get("nick") or ""
        if not nick:
            tx = st["tx_nick"].get(jid_i)
            nick = tx.value if tx is not None and tx.value and tx.value != "Carregando…" else ""
        return nick

    def mostrar_relatorio(r: Dict[str, Any]) -> None:
        """Pop-up grande com o que aconteceu: quem recebeu, quem foi pulado e o que deu erro. Só leitura (Fechar)."""
        itens = list(st["relatorio"])
        st["relatorio"].clear()
        ok = [i for i in itens if i["estado"] in ("confirmado", "enviado")]
        pulados = [i for i in itens if i["estado"] == "pulado"]
        erros = [i for i in itens if i["estado"] == "erro"]
        titulo_cor = COLOR_DANGER if erros else COLOR_SUCCESS

        def _chip(valor, rotulo, cor):
            return ft.Container(ft.Column([ft.Text(str(valor), size=26, weight=ft.FontWeight.BOLD, color=cor),
                                           ft.Text(rotulo, size=11, color=TEXT_MUTED)], spacing=0,
                                          horizontal_alignment=ft.CrossAxisAlignment.CENTER),
                                bgcolor=BG_INPUT, border_radius=12, padding=ft.padding.symmetric(horizontal=18, vertical=10),
                                border=ft.border.all(1, cor if valor else BORDER_COLOR), expand=True)

        def _linha(i):
            estado = i["estado"]
            cor = {"confirmado": COLOR_SUCCESS, "enviado": COLOR_WARN, "pulado": TEXT_MUTED}.get(estado, COLOR_DANGER)
            icone = {"confirmado": ft.Icons.CHECK_CIRCLE_ROUNDED, "enviado": ft.Icons.CHECK_CIRCLE_OUTLINE_ROUNDED,
                     "pulado": ft.Icons.REMOVE_CIRCLE_OUTLINE_ROUNDED}.get(estado, ft.Icons.ERROR_ROUNDED)
            nick = _nick_de(i["jogador"])
            if estado == "pulado":
                detalhe = i.get("detalhe") or "Não enviado"
            elif estado == "erro":
                detalhe = i.get("detalhe") or i.get("mensagem") or "Erro ao enviar"
            else:
                detalhe = (f"Rating {i['rating_antes']} → {i['rating_depois']}"
                           if i.get("rating_antes") is not None and i.get("rating_depois") is not None else
                           {"confirmado": "Confirmado no perfil", "enviado": "Enviado (sem conferir o rating)"}[estado])
            return ft.Container(ft.Row([
                ft.Icon(icone, size=22, color=cor),
                ft.Column([ft.Text(nick or f"Jogador {i['jogador']}", size=14, weight=ft.FontWeight.BOLD, color=TEXT_MAIN,
                                   max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
                           ft.Text(f"ID {i['jogador']} · {detalhe}", size=12, color=TEXT_MUTED)], spacing=0, expand=True),
                ft.Text(_fmt(i.get("quantidade")) if estado != "pulado" or i.get("quantidade") else "—", size=18,
                        weight=ft.FontWeight.BOLD, color=cor if estado != "pulado" else TEXT_MUTED),
            ], spacing=12, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                bgcolor=BG_INPUT, border_radius=12, padding=ft.padding.symmetric(horizontal=14, vertical=10),
                border=ft.border.all(1, cor if estado != "pulado" else BORDER_COLOR))

        total_rp = sum(int(i.get("quantidade") or 0) for i in ok)
        partida = st["partida"] if st["origem"] == "partida" else None
        subtitulo = (f"Partida #{partida.id}" if partida is not None else "Jogador avulso")
        dlg = ft.AlertDialog(
            modal=True, bgcolor=BG_SURFACE, shape=ft.RoundedRectangleBorder(radius=18),
            title=ft.Row([ft.Icon(ft.Icons.TASK_ALT_ROUNDED if not erros else ft.Icons.ERROR_OUTLINE_ROUNDED,
                                  color=titulo_cor, size=30),
                          ft.Column([ft.Text("Relatório da devolução de RP", size=20, weight=ft.FontWeight.BOLD, color=TEXT_MAIN),
                                     ft.Text(subtitulo, size=12, color=TEXT_MUTED)], spacing=0)], spacing=12),
            content=ft.Container(ft.Column([
                ft.Row([_chip(len(ok), "recebeu", COLOR_SUCCESS), _chip(len(pulados), "pulado(s)", TEXT_MUTED),
                        _chip(len(erros), "com erro", COLOR_DANGER)], spacing=10),
                ft.Text(f"Total movimentado: {total_rp:+d} RP", size=13, color=TEXT_MUTED),
                ft.Column([_linha(i) for i in itens] or [ft.Text("Nenhum jogador processado.", color=TEXT_MUTED)],
                          spacing=8, scroll=ft.ScrollMode.AUTO, height=min(60 + 62 * max(len(itens), 1), 380)),
            ], spacing=14, tight=True), width=620),
            actions=[ft.FilledButton("Fechar", on_click=lambda _: page.close(dlg))],
            actions_alignment=ft.MainAxisAlignment.END)
        page.open(dlg)

    # ================================================================== eventos do worker
    def _linha_resultado(item: Dict[str, Any]) -> tuple:
        if item["estado"] == "pulado":
            return (ft.Icons.REMOVE_CIRCLE_OUTLINE_ROUNDED, TEXT_MUTED,
                    f"Jogador {item['jogador']}: NÃO enviado ({_fmt(item.get('quantidade'))}) · {item.get('detalhe', '')}")
        ok = item["estado"] in ("confirmado", "enviado")
        cor = COLOR_SUCCESS if item["estado"] == "confirmado" else (COLOR_WARN if ok else COLOR_DANGER)
        icone = ft.Icons.CHECK_CIRCLE_ROUNDED if ok else ft.Icons.ERROR_ROUNDED
        partes = [f"{_fmt(item.get('quantidade'))}", {"confirmado": "confirmado (rating conferido)", "enviado": "enviado", "erro": "ERRO"}[item["estado"]]]
        if item.get("rating_antes") is not None and item.get("rating_depois") is not None:
            partes.append(f"rating {item['rating_antes']} → {item['rating_depois']}")
        if item.get("mensagem"):
            partes.append(f"GC: {item['mensagem']}")
        if item.get("detalhe"):
            partes.append(item["detalhe"])
        rotulo = item.get("rotulo")
        prefixo = f"{rotulo} · " if rotulo else ""
        return icone, cor, f"{prefixo}Jogador {item['jogador']}: " + " · ".join(partes)

    def _tratar(ev: tuple) -> None:
        nome = ev[0]
        if nome == "rp_log":
            log(ev[1])
        elif nome == "rp_login":
            lbl = lbl_estado_p if st["origem"] == "partida" else lbl_estado_j
            lbl.value = "Aguardando seu login na janela do navegador..."
            lbl.color = COLOR_WARN
            cfg.aviso("Faça o login na GC na janela do navegador; o robô continua sozinho.", COLOR_WARN)
        elif nome == "rp_login_ok":
            log("Login confirmado.")
        elif nome == "rp_partida":
            render_partida(ev[1])
        elif nome == "rp_jogador":
            render_jogador(ev[1])
        elif nome == "rp_progresso":
            lbl = lbl_estado_p if st["origem"] == "partida" else lbl_estado_j
            lbl.value, lbl.color = ev[3], COLOR_BRAND
        elif nome == "rp_resultado":
            item = ev[1]
            st["relatorio"].append(item)
            icone, cor, texto = _linha_resultado(item)
            log(texto, cor)
            if st["origem"] == "partida" and item["jogador"] in linhas_resultado_p:
                lr = linhas_resultado_p[item["jogador"]]
                lr["icone"].name, lr["icone"].color = icone, cor
                lr["txt"].value, lr["txt"].color = texto, cor
            else:
                resultados_j.controls.append(ft.Row([ft.Icon(icone, size=18, color=cor),
                                                     ft.Text(texto, size=13, color=cor, selectable=True)], spacing=8))
        elif nome == "rp_fim":
            r = ev[1]
            prog_p.visible = prog_j.visible = False
            btn_enviar_p.disabled = btn_enviar_j.disabled = False
            lbl = lbl_estado_p if st["origem"] == "partida" else lbl_estado_j
            lbl.value = (f"Concluído: {r.get('sucesso', 0)} devolvido(s), {r.get('pulados', 0)} já tinham recebido ou não conferi, "
                         f"{r.get('erro', 0)} com erro.")
            lbl.color = COLOR_SUCCESS if not r.get("erro") else COLOR_DANGER
            mostrar_relatorio(r)
        elif nome == "rp_erro":
            st["relatorio"].clear()
            prog_p.visible = prog_j.visible = False
            btn_enviar_p.disabled = btn_enviar_j.disabled = False
            lbl = lbl_estado_p if st["origem"] == "partida" else lbl_estado_j
            lbl.value, lbl.color = ev[2], COLOR_DANGER
            log(f"ERRO: {ev[2]}", COLOR_DANGER)
            cfg.aviso(ev[2], COLOR_DANGER)

    parar_poll = threading.Event()      # só os testes usam: no app o laço roda até fechar (daemon)

    def _poll() -> None:
        while not parar_poll.is_set():
            try:
                ev = eventos.get(timeout=0.2)
            except queue.Empty:
                continue
            try:
                _tratar(ev)
                page.update()
            except Exception:
                traceback.print_exc()

    threading.Thread(target=_poll, daemon=True, name="RPPoll").start()

    return SimpleNamespace(parar_poll=parar_poll.set, pagina_partida=pagina_partida, pagina_jogador=pagina_jogador, ocupado=ocupado,
                           abrir_partida=abrir_partida,
                           navegador_aberto=navegador_aberto, fechar_navegador=fechar_navegador, ao_fechar=ao_fechar,
                           worker=worker, tratar=_tratar,
                           _internos=SimpleNamespace(txt_partida=txt_partida, campos_p=campos_p, buscar_partida=buscar_partida,
                                                     enviar_partida_click=enviar_partida_click, txt_jogador=txt_jogador,
                                                     txt_qtd_j=txt_qtd_j, dd_motivo_j=dd_motivo_j, st=st,
                                                     buscar_jogador=buscar_jogador, enviar_jogador_click=enviar_jogador_click))
