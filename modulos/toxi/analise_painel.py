"""Painel "Análise" do Limpar Toxi (um por report): ação por jogador, -REP, observação, resultado e comentário.

Só monta controles e calcula textos (via analise_report). NÃO envia nada à plataforma: o botão final só
chama `ao_simular(payload)`, que na primeira versão abre a tela de confirmação em modo simulação.
"""
from types import SimpleNamespace

import flet as ft

from modulos.toxi import analise_report as ar
from modulos.toxi.toxi_flet import BG_INPUT, BORDER_COLOR, COLOR_BRAND, COLOR_DANGER, COLOR_WARN, TEXT_MAIN, TEXT_MUTED

OPCOES_ACAO = [("nada", "Nada"), ("alerta", "Alerta"), ("1", "Cartão 1"), ("2", "Cartão 2"), ("3", "Cartão 3"),
               ("4", "Cartão 4"), ("5", "Cartão 5"), ("ban", "Ban")]
OPCOES_RESULTADO = ["Inválido", "Insuficiente", "Alerta", "Cartão 1", "Cartão 2", "Cartão 3", "Banido"]
OPCOES_PROVA = [(ar.OBS_PROVA_REPORT, "Prova do report"), (ar.OBS_PROVA_OUTRA, "Outra prova"),
                (ar.OBS_PROVA_AMBAS, "Report + outra")]


def _rotulo(titulo):
    return ft.Text(titulo.upper(), size=11, weight=ft.FontWeight.BOLD, color=TEXT_MUTED, style=ft.TextStyle(letter_spacing=1.4))


def _info(rotulo, valor):
    return ft.Column([_rotulo(rotulo), ft.Text(str(valor) if valor else "—", size=14, color=TEXT_MAIN, selectable=True)], spacing=6)


def _acao_de(valor):
    return int(valor) if str(valor).isdigit() else valor


def construir_painel(report_id, dados, nome_admin, estilo_campo, ao_simular, aviso_dia=""):
    """`dados` = extrair_dados_report(...). `nome_admin()` devolve o nome atual (primeiro nome do staff)."""
    jogadores = []  # {"id","nick","dd","rep","linha"}
    linhas_jogadores = ft.Column(spacing=8)
    msg = ft.Text("", size=12, color=COLOR_DANGER)

    dd_resultado = ft.Dropdown(options=[ft.dropdown.Option(o) for o in OPCOES_RESULTADO], label="Resultado da análise", **estilo_campo)
    tf_comentario = ft.TextField(label="Comentários da Staff", multiline=True, min_lines=2, max_lines=4, **estilo_campo)
    sw_compacto = ft.Switch(label="Comentário compacto", value=False, active_color=COLOR_BRAND)
    dd_prova = ft.Dropdown(options=[ft.dropdown.Option(k, t) for k, t in OPCOES_PROVA], value=ar.OBS_PROVA_REPORT, label="Prova", **estilo_campo)
    tf_outra = ft.TextField(label="Outra prova (link)", visible=False, **estilo_campo)
    tf_obs = ft.TextField(label="Observação interna", multiline=True, min_lines=2, max_lines=4, **estilo_campo)
    tf_extra = ft.TextField(label="ID de jogador extra", width=200, **estilo_campo)

    def _pares():
        return [(j["id"], _acao_de(j["dd"].value)) for j in jogadores]

    def recalcular(*_):
        for j in jogadores:
            nivel = _acao_de(j["dd"].value)
            j["rep"].visible = isinstance(nivel, int)
            if isinstance(nivel, int) and not j["rep"].data:  # -REP automático até o admin editar
                j["rep"].value = str(ar.rep_automatico(nivel))
        sugerido = ar.resultado_sugerido([a for _, a in _pares()])
        if sugerido:
            dd_resultado.value = sugerido
        try:
            tf_comentario.value = ar.gerar_comentario(
                nome_admin() or "", _pares(), ar.MODO_COMPACTO if sw_compacto.value else ar.MODO_DETALHADO)
        except ValueError:
            tf_comentario.value = ""
        msg.value = ""
        _atualizar()

    def recalcular_obs(*_):
        tf_outra.visible = dd_prova.value != ar.OBS_PROVA_REPORT
        try:
            tf_obs.value = ar.montar_observacao(dados.get("provas", ""), dados.get("descricao", ""),
                                                dados.get("perfil_reportante", ""), dd_prova.value, tf_outra.value)
        except ValueError:
            pass  # outra prova ainda sem link: mantém o texto atual
        _atualizar()

    def _atualizar():
        for c in (linhas_jogadores, dd_resultado, tf_comentario, tf_obs, tf_outra, msg):
            try:
                c.update()
            except Exception:
                pass  # controle ainda fora da página (montagem/testes)

    def adicionar(jid, nick=""):
        jid = str(jid).strip()
        if not jid or any(j["id"] == jid for j in jogadores):
            return False
        dd = ft.Dropdown(options=[ft.dropdown.Option(k, t) for k, t in OPCOES_ACAO], value="nada", width=150, on_change=recalcular, **estilo_campo)
        rep = ft.TextField(label="-REP %", value="", width=90, visible=False, data=False, **estilo_campo)
        rep.on_change = lambda e, r=rep: setattr(r, "data", True)  # editado à mão: não sobrescrever
        item = {"id": jid, "nick": nick, "dd": dd, "rep": rep}
        item["linha"] = ft.Row([ft.Text(f"{jid}" + (f" · {nick}" if nick else ""), size=14, color=TEXT_MAIN, expand=True, selectable=True), dd, rep],
                               spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER)
        jogadores.append(item)
        linhas_jogadores.controls.append(item["linha"])
        return True

    def ao_adicionar_extra(e):
        if adicionar(tf_extra.value):
            tf_extra.value = ""
            recalcular()

    for j in dados.get("jogadores", []):
        adicionar(j["id"], j.get("nick", ""))
    dd_prova.on_change = recalcular_obs
    tf_outra.on_change = recalcular_obs
    sw_compacto.on_change = recalcular

    def payload():
        reps = {}
        for j in jogadores:
            nivel = _acao_de(j["dd"].value)
            reps[j["id"]] = int(j["rep"].value) if isinstance(nivel, int) and str(j["rep"].value).isdigit() else None
        return {
            "report_id": report_id, "nome": (nome_admin() or "").strip(), "motivo": dados.get("tipo_report", ""),
            "partida": dados.get("id_partida", ""),
            "jogadores": [{"id": j["id"], "acao": _acao_de(j["dd"].value), "rep": reps[j["id"]]} for j in jogadores],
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
        if erros:
            msg.value = " · ".join(erros)
            _atualizar()
            return
        msg.value = ""
        ao_simular(p)

    recalcular_obs()
    recalcular()

    controle = ft.Column([
        ft.Container(visible=bool(aviso_dia), content=ft.Text(aviso_dia, size=12, color=COLOR_WARN),
                     bgcolor=BG_INPUT, border_radius=10, padding=ft.padding.symmetric(horizontal=12, vertical=8)),
        ft.Divider(height=1, color=BORDER_COLOR),
        ft.Row([ft.Container(_info("Reportante", dados.get("perfil_reportante")), expand=True),
                ft.Container(_info("Email do reportante", dados.get("email_reportante")), expand=True)], spacing=16),
        ft.Row([ft.Container(_info("Tipo de report", dados.get("tipo_report")), expand=True),
                ft.Container(_info("Modo de jogo", dados.get("modo_jogo")), expand=True),
                ft.Container(_info("Partida", dados.get("id_partida")), expand=True)], spacing=16),
        _info("Provas", dados.get("provas")),
        _info("Descrição do report", dados.get("descricao")),
        _rotulo("Análise por jogador"),
        linhas_jogadores,
        ft.Row([tf_extra, ft.OutlinedButton("Adicionar jogador", icon=ft.Icons.PERSON_ADD_ROUNDED, on_click=ao_adicionar_extra,
                                            tooltip="Infrator que não estava no report")], spacing=10),
        dd_prova, tf_outra, tf_obs,
        dd_resultado, sw_compacto, tf_comentario, msg,
        ft.OutlinedButton("Revisar e simular envio", icon=ft.Icons.FACT_CHECK_ROUNDED, on_click=simular,
                          tooltip="Modo simulação: mostra o que seria enviado. Nada é enviado à plataforma."),
    ], spacing=14)
    return SimpleNamespace(controle=controle, payload=payload, simular=simular, adicionar=adicionar,
                           dd_resultado=dd_resultado, tf_comentario=tf_comentario, tf_obs=tf_obs,
                           jogadores=jogadores, sw_compacto=sw_compacto, msg=msg, recalcular=recalcular)
