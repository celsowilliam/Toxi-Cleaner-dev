"""Interface do Garga Intel (Flet).

Toda a automação roda nas threads do `core`; a interface só lê a fila de eventos
e atualiza os controles a partir dela.
"""
import logging
import math
import queue
import re
import threading
from datetime import datetime

import flet as ft

from toxigarga_core.acoes import classico

from .core import (
    eh_id_steam,
    GC_BASE,
    MODO_COMPARTILHAMENTO,
    MODO_INVERSAO,
    MODO_ALERTA,
    MODO_SMURF,
    MODO_SMURF_SEM_PUNICAO,
    MODO_TOXICIDADE,
    MOTIVOS_PUNICAO,
    NIVEIS_PUNICAO,
    NIVEL_BAN,
    NIVEL_PADRAO,
    GargaEnforcer,
    GargaSheetAPIWorker,
    calcular_delta_planilha,
    corrigir_placar,
    get_planilha_enviado,
    GargaWorker,
    configurar_logs,
    extrair_id_limpo,
    get_local_score,
    load_history,
    load_local_prefs,
    save_history,
    save_local_prefs,
    sincronizar_dados_nuvem_para_local,
)
from .alertas import ALERTAS, ROTULOS_OBSERVACAO
from .nucleo import iniciar_historico, registrar_historico
from . import scanner_matriz, scanner_ui
from .styles import (
    C,
    BG_CARD,
    BG_INPUT,
    BG_MAIN,
    BG_PANEL,
    BORDER_COLOR,
    BTN_DANGER,
    BTN_INICIAR,
    BTN_OUTLINE,
    BTN_PRIMARY,
    COLOR_TEAL,
    COLOR_WARN,
    DROPDOWN_STYLE,
    INPUT_STYLE,
    INPUT_STYLE_MULTI,
    INPUT_STYLE_OBS,
    cabecalho_pagina,
)
from .seletor_tipo import SeletorTipo, nome_do_tipo

log = logging.getLogger("garga.ui")

TITULO_APP = "🛡️ Garga Intel - Enterprise Edition (HARDWARE CLUSTERING)"
TXT_BTN_SCAN = "Iniciar"
TXT_BTN_SCAN_OCUPADO = "Varrendo..."
TXT_BTN_LOGIN = "⚠ RESOLVER LOGIN"
TXT_PRINCIPAL_PUNIDA = "CONTA PRINCIPAL · RECEBE O CARTÃO"
TXT_VER_ALERTA = "Ver e editar mensagem"
TXT_VER_ALERTA_EDITADA = "Ver e editar mensagem (editada)"
TXT_BTN_BANIR = {
    MODO_SMURF: "BANIR SMURFS E PUNIR A PRINCIPAL",
    MODO_SMURF_SEM_PUNICAO: "BANIR SMURFS",
    MODO_INVERSAO: "INVERTER PUNIÇÃO",
    MODO_COMPARTILHAMENTO: "PUNIR CONTAS",
    MODO_TOXICIDADE: "APLICAR PUNIÇÃO",
    MODO_ALERTA: "ENVIAR ALERTAS",
}
# a modalidade de cada modo na chave do registro: os mesmos nomes do app novo (`secoes/punir/rascunho.MODALIDADES`)
CHAVES_DO_REGISTRO = {MODO_SMURF: "smurf", MODO_SMURF_SEM_PUNICAO: "smurf_sem_punicao", MODO_INVERSAO: "inversao",
                      MODO_COMPARTILHAMENTO: "compartilhamento", MODO_TOXICIDADE: "toxicidade", MODO_ALERTA: "alerta"}
PLANILHAS = ["Celso", "Caue", "Bob", "Gui", "Johansson", "Kauê", "Guh"]

OPCOES_NIVEL_TOX = [ft.dropdown.Option(key=NIVEL_BAN, text="Ban permanente")] + [
    ft.dropdown.Option(key=v, text=t) for v, t in NIVEIS_PUNICAO
]

ICONES_ESTADO = {
    "pendente": (ft.Icons.HOURGLASS_EMPTY, C.WHITE38),
    "executando": (ft.Icons.SYNC, C.TEAL_400),
    "concluido": (ft.Icons.CHECK_CIRCLE, C.GREEN_400),
    "ignorado": (ft.Icons.SKIP_NEXT, C.AMBER_400),
    "falhou": (ft.Icons.ERROR, C.RED_400),
    "interrompido": (ft.Icons.STOP_CIRCLE, C.ORANGE_400),
}
ROTULOS_ESTADO = {
    "pendente": "Pendente",
    "executando": "Executando",
    "concluido": "Concluído",
    "ignorado": "Ignorado",
    "falhou": "Falhou",
    "interrompido": "Interrompido",
}


def extrair_numero_final(texto):
    """Último bloco de dígitos do texto: serve para ID ou URL da partida."""
    numeros = re.findall(r"\d+", texto or "")
    return numeros[-1] if numeros else None


# ==========================================
# UTILITÁRIOS, ANÁLISE E COMPONENTES
# ==========================================

def separar_tokens(texto):
    return [t for t in re.split(r"[\s,;\-]+", (texto or "").strip()) if t]


def so_digitos(texto):
    return re.sub(r"\D", "", texto or "")


def fechar_registro(trava, motor):
    """Fim do robô, na thread dele (vale mesmo com a janela fechada): conta concluída = feita; clicada sem concluir =
    incerta; nunca clicada = liberada."""
    try:
        tocadas, concluidas = motor.tocados_exibidos(), motor.concluidos_exibidos()
    except Exception:
        tocadas, concluidas = set(trava.contas), set()          # sem saber o que foi clicado: tudo vira incerto
    for conta in concluidas:
        trava.feita(conta)
    trava.encerrar(tocadas)


class RevelarObs:
    """Observação opcional atrás de um botão ">" ao lado do campo de IDs (o campo de IDs sozinho não abre nada).

    - Passar o mouse no botão abre a caixa embaixo; ao sair, ela espera `ATRASO_FECHAR` antes de fechar, para dar tempo
      de descer devagar até a caixa e digitar. Fica aberta também enquanto o mouse estiver na caixa ou ela tiver foco.
    - CLICAR no botão fixa a caixa aberta; clicar de novo recolhe (mesmo com o mouse em cima).
    - Recolhida com texto escrito, o botão fica com contorno branco e seta clara: sinal de que há observação ali."""
    ALTURA = 70
    ATRASO_FECHAR = 0.6   # s de folga ao tirar o mouse, antes de recolher

    def __init__(self, page, principal, obs, caixa):
        self.page = page
        self.principal = principal
        self.obs = obs
        self.caixa = caixa
        self.sobre_botao = False
        self.sobre_caixa = False
        self.focus = False
        self.fixo = False
        self._timer = None
        self.seta = ft.Icon(ft.Icons.CHEVRON_RIGHT_ROUNDED, size=22, color=C.WHITE54,
                            animate_rotation=ft.Animation(180, ft.AnimationCurve.EASE_OUT))
        self.botao = ft.Container(
            content=self.seta, width=38, height=56, alignment=ft.alignment.center, border_radius=8,
            border=ft.border.all(1, C.WHITE24), tooltip="Observação (opcional): passe o mouse ou clique para fixar aberta",
            on_hover=self.ao_hover_botao, on_click=self.ao_clicar_botao, animate=ft.Animation(150, ft.AnimationCurve.EASE_OUT),
        )
        self.caixa.on_hover = self.ao_hover_caixa
        obs.on_focus = self._ao_focar
        obs.on_blur = self._ao_desfocar

    def linha(self, altura):
        """Campo de IDs com o botão ">" à direita, os dois com a MESMA altura (`altura` fixa, em px)."""
        self.principal.height = altura
        self.botao.height = altura
        return ft.Row([ft.Container(self.principal, expand=True), self.botao], spacing=8,
                      vertical_alignment=ft.CrossAxisAlignment.START)

    def aberta(self):
        return self.fixo or self.sobre_botao or self.sobre_caixa or self.focus

    def _cancelar_timer(self):
        if self._timer is not None:
            self._timer.cancel()
            self._timer = None

    def _mudou_presenca(self):
        """Mouse/foco entrou: abre já. Saiu: só recolhe após a folga, se continuar sem motivo para ficar aberta."""
        self._cancelar_timer()
        if self.aberta():
            self.atualizar()
            return
        if self.ATRASO_FECHAR <= 0:
            self.atualizar()
            return
        self._timer = threading.Timer(self.ATRASO_FECHAR, self.atualizar)
        self._timer.daemon = True
        self._timer.start()

    def ao_hover_botao(self, e):
        self.sobre_botao = e.data == "true"
        self._mudou_presenca()

    def ao_hover_caixa(self, e):
        self.sobre_caixa = e.data == "true"
        self._mudou_presenca()

    def ao_clicar_botao(self, e=None):
        """Clique fixa a caixa aberta; outro clique recolhe na hora, mesmo com o mouse ainda em cima do botão."""
        self._cancelar_timer()
        if self.fixo:
            self.fixo = False
            self.sobre_botao = self.sobre_caixa = False   # o mouse só reabre ao sair e entrar de novo
        else:
            self.fixo = True
        self.atualizar()

    def _ao_focar(self, e=None):
        self.focus = True
        self._mudou_presenca()

    def _ao_desfocar(self, e=None):
        self.focus = False
        self._mudou_presenca()

    def fechar(self):
        """Recolhe e solta o fixo (usado ao limpar os campos depois de executar)."""
        self._cancelar_timer()
        self.fixo = self.sobre_botao = self.sobre_caixa = self.focus = False
        self.atualizar()

    def atualizar(self):
        self._timer = None
        tem_texto = bool(self.obs.value and self.obs.value.strip())
        visivel = self.aberta()
        self.caixa.height = self.ALTURA if visivel else 0
        self.caixa.opacity = 1 if visivel else 0
        self.seta.rotate = ft.Rotate(angle=math.pi / 2 if visivel else 0)   # ">" vira "v" com a caixa aberta
        destaque = tem_texto and not visivel   # recolhida com texto: contorno branco e seta clara
        self.seta.color = C.WHITE if (destaque or self.fixo) else C.WHITE54
        self.botao.border = ft.border.all(2 if destaque else 1, C.WHITE if destaque else (C.WHITE54 if self.fixo else C.WHITE24))
        self.botao.bgcolor = C.WHITE10 if destaque else None
        self.principal.border_color = C.WHITE38 if tem_texto else "transparent"
        self.principal.border_width = 1 if tem_texto else 0
        self.page.update()


def _fechar_contexto(contexto):
    try:
        contexto.close()
    except Exception:
        log.debug("Contexto do navegador já estava fechado", exc_info=True)


def _rotulo(texto):
    return ft.Text(texto, size=11, weight=ft.FontWeight.BOLD, color=C.WHITE54)


def _campo(rotulo, controle, expand=True):
    """Rótulo com o campo embaixo, ocupando a largura da coluna; `expand` divide a linha em partes iguais."""
    return ft.Column([_rotulo(rotulo), controle], spacing=8, expand=expand,
                     horizontal_alignment=ft.CrossAxisAlignment.STRETCH)


def _coluna(*campos):
    return ft.Column(list(campos), spacing=16, expand=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)


GRUPO_TOXICIDADE = ("Toxicidade", "Alerta")  # tipos de registro e modos do robô do grupo Toxicidade


def grupo_do_registro(tipo_ou_modo):
    """'toxicidade' para Toxicidade/Alerta; 'smurf' para todo o resto (Smurf, Principal, Inversão, Compartilhamento)."""
    return "toxicidade" if tipo_ou_modo in GRUPO_TOXICIDADE else "smurf"


def resumo_toxicidade(historico, agora):
    """Contadores de hoje da Toxicidade a partir do histórico permanente (itens com 'data' dd/mm/aaaa hh:mm:ss)."""
    hoje = agora.strftime("%d/%m/%Y")
    por_nivel = {n: 0 for n, _ in NIVEIS_PUNICAO}
    por_nivel["ban"] = 0
    por_nivel["sem"] = 0
    punidos = banidos = alertas = 0
    for item in historico:
        if not str(item.get("data", "")).startswith(hoje):
            continue
        tipo = item.get("tipo")
        if tipo == "Alerta":
            alertas += 1
        elif tipo == "Toxicidade":
            if item.get("status") == "Banida":
                banidos += 1
                por_nivel["ban"] += 1
            else:
                punidos += 1
                nivel = str(item.get("nivel") or "sem")
                por_nivel[nivel if nivel in por_nivel else "sem"] += 1
    return {"punidos": punidos, "banidos": banidos, "alertas": alertas, "por_nivel": por_nivel}


def _esquecer_contas_do_painel():
    try:
        from .painel_smurf import leitor_par
        leitor_par.limpar_cache()
    except Exception:
        log.debug("Não limpei o cache do Painel de Smurf", exc_info=True)


class GargaApp:
    def __init__(self, page, ctx=None):
        self.page = page
        self.ctx = ctx  # serviços do app unificado (config, cofre, ...); None no modo standalone
        self._encerrar = threading.Event()
        self._varredura = None
        self.fila = queue.Queue()
        self.evento_login = threading.Event()
        self.prefs = load_local_prefs()
        self.resultados = []
        self.historico_sessao = []
        self.historico_permanente = load_history()
        self.status_alvos = {}
        self.linhas_tox = []
        self._modo_execucao = MODO_SMURF
        self._enforcer = None
        self._trava_inicio = threading.Lock()      # duplo clique em Executar: um só GargaEnforcer
        self._pedido_confirmacao = None            # confirmação aberta que ainda pode executar
        self._alertas_feitos = []

        self._handlers = {
            "resultado": self._ev_resultado,
            "progresso": self._ev_progresso,
            "progresso_extra": self._ev_progresso_extra,
            "fim": self._ev_fim_varredura,
            "progresso_ban": self._ev_progresso_ban,
            "fim_ban": self._ev_fim_ban,
            "punicao_painel": self._ev_punicao_painel,
            "alvo": self._ev_alvo,
            "placar": self._mostrar_placar,
            "toast": self._toast,
            "registro_salvo": self._ev_registro_salvo,
            "pedir_login": self._ev_pedir_login,
            "login_resolvido": self._restaurar_botoes,
            "popup_aviso": self._ev_popup_aviso,
            "erro": self._ev_erro,
            "notificacao_planilha": self._ev_notificacao_planilha,
            "fim_planilha": self._ev_fim_planilha,
            "reset_planilha": self._ev_reset_planilha,
            "alerta_feito": self._ev_alerta_feito,
            "intocada": lambda alvo: None,     # só ação de report (Análise) emite; o registro dela é quem lê
        }
        self._construir_controles()

    # ==========================================
    # CONSTRUÇÃO DOS CONTROLES
    # ==========================================

    def _construir_controles(self):
        # --- Scanner ---
        self.txt_ids = ft.TextField(**INPUT_STYLE_MULTI, min_lines=4, max_lines=6)
        self.txt_limite = ft.TextField(
            value="3", width=60, bgcolor=BG_INPUT, border_color="transparent", border_radius=8,
            focused_border_color=COLOR_TEAL, content_padding=10,
        )
        self.btn_iniciar = ft.ElevatedButton(
            TXT_BTN_SCAN, icon=ft.Icons.PLAY_ARROW_ROUNDED, style=BTN_INICIAR, height=48,
            tooltip="Inicia a varredura dos IDs informados", on_click=self._iniciar_varredura,
        )
        self.lbl_status = ft.Text("Ocioso.", color=C.TEAL_400, size=12)
        self.barra_scan = ft.ProgressBar(value=0, color=C.TEAL_500, bgcolor=BG_INPUT)
        self.matrix = ft.Column(spacing=12, controls=[self._estado_vazio_scan()])
        self.estado_scan = dict(scanner_ui.ESTADO_PADRAO)   # começa no Windows
        self.chk_invisivel = ft.Switch(label="Modo Fantasma", value=True, active_color=C.TEAL_500)

        # --- Enforcement: escolha do modo e campos comuns ---
        self.cb_modo = SeletorTipo(MODO_SMURF)
        self.cb_modo.on_change = self._on_mudar_modo
        # Com a punição rodando, trocar o tipo mudaria a tela no meio da execução (ressalva do Cyber): fica travado
        self.cb_modo.travado = self.ocupado_enforcement
        self.cb_modo.ao_bloquear = lambda: self.fila.put(
            ("toast", "Espere a punição em andamento terminar para trocar o tipo.", "warning"))
        self.btn_banir = ft.ElevatedButton(TXT_BTN_BANIR[MODO_SMURF], style=BTN_DANGER, on_click=self._on_banir)
        self.lbl_status_ban = ft.Text("Aguardando comandos...", color=C.WHITE54, size=12)
        self.barra_ban = ft.ProgressBar(value=0, color=C.RED_700, bgcolor=BG_INPUT)
        self.painel_execucao = ft.Column(spacing=4)
        self.chk_main_inativa = ft.Checkbox(label="Principal inativa há mais de 1 mês", value=False, fill_color="#d4d4d4", check_color="#0a0a0a")
        self.txt_admin_id = ft.TextField(value=self.prefs.get("admin_id", ""), **INPUT_STYLE)
        self.txt_admin_id.on_blur = self._sincronizar_placar
        self.txt_admin_id.on_submit = self._sincronizar_placar
        self.txt_prova = ft.TextField(hint_text="Cole o link da prova", **INPUT_STYLE)
        # Só a Toxicidade tem link de prova; Smurf, Inversão, Compartilhamento e Alerta não usam
        self.bloco_prova = _campo("LINK DA PROVA", self.txt_prova, expand=False)
        self.bloco_prova.visible = False
        self.cb_nivel = ft.Dropdown(
            options=[ft.dropdown.Option(key=v, text=t) for v, t in NIVEIS_PUNICAO],
            value=NIVEL_PADRAO, **DROPDOWN_STYLE,
        )
        self.col_nivel = ft.Column([_rotulo("NÍVEL DA PUNIÇÃO"), self.cb_nivel], expand=True)
        self.col_admin = ft.Column([_rotulo("SEU ID DE ADMIN"), self.txt_admin_id], expand=True)

        # --- Smurf: principal + smurfs ---
        self.txt_main_id = ft.TextField(hint_text="ID ou URL da conta principal", **INPUT_STYLE)
        self.txt_obs_pri = ft.TextField(hint_text="Observação da Principal (Opcional)...", **INPUT_STYLE_OBS)
        self.box_obs_pri = ft.Container(content=self.txt_obs_pri, height=0, opacity=0, animate_size=250,
                                        clip_behavior=ft.ClipBehavior.HARD_EDGE)
        self.revela_pri = RevelarObs(self.page, self.txt_main_id, self.txt_obs_pri, self.box_obs_pri)

        self.txt_main_id.on_change = self._on_mudar_acao_principal

        self.txt_smurfs = ft.TextField(hint_text="Um ID ou URL por linha", **INPUT_STYLE_MULTI, min_lines=3, max_lines=4)
        self.txt_obs_smu = ft.TextField(hint_text="Observação das Smurfs (Opcional)...", **INPUT_STYLE_OBS)
        self.box_obs_smu = ft.Container(content=self.txt_obs_smu, height=0, opacity=0, animate_size=250,
                                        clip_behavior=ft.ClipBehavior.HARD_EDGE)
        self.revela_smu = RevelarObs(self.page, self.txt_smurfs, self.txt_obs_smu, self.box_obs_smu)

        self.lbl_principal = ft.Text(TXT_PRINCIPAL_PUNIDA, weight=ft.FontWeight.BOLD, size=11, color=C.WHITE54)
        self.bloco_pri = ft.Container(
            content=ft.Column([
                ft.Row([
                    self.lbl_principal,
                    ft.Icon(ft.Icons.EDIT_NOTE, size=14, color=C.WHITE24),
                ], spacing=5),
                self.revela_pri.linha(56),
                self.box_obs_pri,
            ], spacing=5),
            padding=ft.padding.only(bottom=6),
        )
        self.bloco_smu = ft.Container(
            content=ft.Column([
                ft.Row([
                    ft.Text("SMURFS · SERÃO BANIDAS", weight=ft.FontWeight.BOLD, size=11, color=C.WHITE54),
                    ft.Icon(ft.Icons.EDIT_NOTE, size=14, color=C.WHITE24),
                ], spacing=5),
                self.revela_smu.linha(96),
                self.box_obs_smu,
            ], spacing=5),
            padding=ft.padding.only(bottom=6),
        )
        self.frame_smurf = ft.Column([self.bloco_pri, self.bloco_smu], visible=True)

        # --- Inversão: troca de punições entre duas contas ---
        self.txt_inv_atual = ft.TextField(hint_text="ID ou URL da conta A", **INPUT_STYLE)
        self.txt_inv_nova = ft.TextField(hint_text="ID ou URL da conta B", **INPUT_STYLE)
        self.txt_nota_inv = ft.TextField(hint_text="Anotação: o que o jogador pediu", **INPUT_STYLE_OBS)
        self.frame_inv = ft.Column([
            _rotulo("CONTA A · TEM A PUNIÇÃO ATUAL"),
            ft.Text("Será desbanida e recebe o cartão: passa a ser a principal.", size=12, color=C.WHITE54),
            self.txt_inv_atual,
            ft.Container(height=6),
            _rotulo("CONTA B · VIRA SMURF"),
            ft.Text("Será banida como smurf.", size=12, color=C.WHITE54),
            self.txt_inv_nova,
            ft.Container(height=6),
            _rotulo("ANOTAÇÃO"), self.txt_nota_inv,
        ], visible=False)

        # --- Compartilhamento ---
        self.txt_comp_ids = ft.TextField(hint_text="Um ID ou URL por linha", **INPUT_STYLE_MULTI, min_lines=5, max_lines=6)
        self.txt_obs_comp = ft.TextField(hint_text="Observação do Compartilhamento (Opcional)...", **INPUT_STYLE_OBS)
        self.box_obs_comp = ft.Container(content=self.txt_obs_comp, height=0, opacity=0, animate_size=250,
                                         clip_behavior=ft.ClipBehavior.HARD_EDGE)
        self.revela_comp = RevelarObs(self.page, self.txt_comp_ids, self.txt_obs_comp, self.box_obs_comp)
        self.bloco_comp = ft.Container(
            content=ft.Column([
                ft.Row([
                    ft.Text("CONTAS · RECEBEM O CARTÃO", weight=ft.FontWeight.BOLD, size=11, color=C.WHITE54),
                    ft.Icon(ft.Icons.EDIT_NOTE, size=14, color=C.WHITE24),
                ], spacing=5),
                self.revela_comp.linha(140),
                self.box_obs_comp,
            ], spacing=5),
            padding=ft.padding.only(bottom=6),
        )
        self.frame_comp = ft.Column([self.bloco_comp], visible=False)

        # --- Toxicidade: reportante, partida, motivo e jogadores com nível ---
        self.txt_reportante = ft.TextField(hint_text="ID ou URL de quem denunciou", **INPUT_STYLE)
        self.txt_partida = ft.TextField(hint_text="ID ou URL da partida (opcional)", **INPUT_STYLE)
        self.dd_motivo = ft.Dropdown(
            options=[ft.dropdown.Option(key=k, text=t) for k, t in MOTIVOS_PUNICAO],
            hint_text="Selecione o motivo", expand=True, **DROPDOWN_STYLE,
        )
        self.txt_descricao = ft.TextField(hint_text="Escreva o que aconteceu na partida", **INPUT_STYLE_OBS)
        self.lista_tox = ft.Column(spacing=8)
        # Mesma ordem do fluxo da equipe: à esquerda o motivo e a descrição (link e fala); à direita partida e denunciante
        self.frame_tox = ft.Row([
            _coluna(_campo("MOTIVO DA PUNIÇÃO", ft.Row([self.dd_motivo]), expand=False), self.bloco_prova,
                    _campo("O QUE O JOGADOR DISSE OU FEZ", self.txt_descricao, expand=False)),
            _coluna(_campo("PARTIDA", self.txt_partida, expand=False),
                    _campo("QUEM DENUNCIOU", self.txt_reportante, expand=False)),
        ], spacing=16, vertical_alignment=ft.CrossAxisAlignment.START, visible=False)

        # --- Alerta: tipo de alerta + descrição; os jogadores usam o mesmo bloco da toxicidade ---
        self.dd_alerta = ft.Dropdown(
            options=[ft.dropdown.Option(key=a["chave"], text=a["nome"]) for a in ALERTAS],
            hint_text="Selecione o tipo de alerta", **DROPDOWN_STYLE,
        )
        self.txt_alerta_ids = ft.TextField(
            **INPUT_STYLE_MULTI, min_lines=4, max_lines=8,
            hint_text="Um ID ou URL por linha. Todos recebem o mesmo alerta",
        )
        self.dd_alerta.on_change = self._mudou_alerta
        self._mensagem_editada = None    # {assunto, texto} só deste envio; o texto padrão não muda
        self.btn_ver_alerta = ft.OutlinedButton(TXT_VER_ALERTA, icon=ft.Icons.VISIBILITY_OUTLINED, style=BTN_OUTLINE,
                                                on_click=self._abrir_mensagem_alerta)
        self.frame_alerta = ft.Column([
            _rotulo("TIPO DE ALERTA (MENSAGEM ENVIADA AO JOGADOR)"), self.dd_alerta,
            ft.Row([self.btn_ver_alerta]),
            ft.Container(height=6),
            _rotulo("JOGADORES (UM POR LINHA)"), self.txt_alerta_ids,
        ], visible=False)

        # --- Jogadores e nível: compartilhado por Toxicidade e Alerta ---
        self.bloco_jogadores = ft.Column([
            _rotulo("JOGADORES E PUNIÇÃO"),
            self.lista_tox,
            ft.OutlinedButton("+ Adicionar jogador", style=BTN_OUTLINE, on_click=self._adicionar_linha_tox),
        ], visible=False)
        self._adicionar_linha_tox()

        # --- Painel lateral ---
        self.lbl_smurfs = ft.Text("0", size=60, weight=ft.FontWeight.BOLD, color=C.RED_500)
        self.lbl_principais = ft.Text("0", size=60, weight=ft.FontWeight.BOLD, color=C.ORANGE_500)
        planilha_salva = self.prefs.get("planilha", "Celso")
        self.cb_planilha = ft.Dropdown(
            options=[ft.dropdown.Option(x) for x in PLANILHAS],
            value=planilha_salva if planilha_salva in PLANILHAS else "Celso",
            width=150, **DROPDOWN_STYLE,
        )
        self.btn_planilha = ft.OutlinedButton("Enviar", style=BTN_OUTLINE, on_click=self._on_enviar_planilha)
        self.lista_sessao = ft.Column(scroll=ft.ScrollMode.ADAPTIVE, expand=True)
        self.lista_links = ft.Column(scroll=ft.ScrollMode.ADAPTIVE, expand=True)
        # Registros de Toxicidade (separados dos de Smurf)
        self.lista_sessao_tox = ft.Column(scroll=ft.ScrollMode.ADAPTIVE, expand=True)
        self.lista_links_tox = ft.Column(scroll=ft.ScrollMode.ADAPTIVE, expand=True)
        self.lbl_tox_punidos = ft.Text("0", size=48, weight=ft.FontWeight.BOLD, color=C.ORANGE_500)
        self.lbl_tox_banidos = ft.Text("0", size=48, weight=ft.FontWeight.BOLD, color=C.RED_500)
        self.lbl_tox_alertas = ft.Text("0", size=48, weight=ft.FontWeight.BOLD, color=C.TEAL_400)
        self.col_tox_niveis = ft.Column(spacing=2, horizontal_alignment=ft.CrossAxisAlignment.CENTER)

    # --- linhas de jogadores da toxicidade ---

    def _adicionar_linha_tox(self, e=None, id_inicial=""):
        txt = ft.TextField(value=id_inicial, hint_text="ID ou URL do jogador", expand=True, **INPUT_STYLE)
        # O nível só aparece nos modos que punem por jogador (Toxicidade); ver _on_mudar_modo
        dd = ft.Dropdown(options=OPCOES_NIVEL_TOX, hint_text="Punição", width=170, visible=False, **DROPDOWN_STYLE)
        registro = {"txt": txt, "dd": dd}
        btn_remover = ft.IconButton(
            ft.Icons.CLOSE, icon_size=16, icon_color=C.WHITE38,
            on_click=lambda _, r=registro: self._remover_linha_tox(r),
        )
        registro["row"] = ft.Row([txt, dd, btn_remover], spacing=8)
        self.linhas_tox.append(registro)
        self._atualizar_lista_tox()

    def _remover_linha_tox(self, registro):
        if len(self.linhas_tox) > 1:
            self.linhas_tox.remove(registro)
            self._atualizar_lista_tox()
            self.page.update()

    def _atualizar_lista_tox(self):
        self.lista_tox.controls = [r["row"] for r in self.linhas_tox]

    # ==========================================
    # LAYOUT
    # ==========================================

    def _layout_scanner(self):
        # A entrada (IDs, limite, Iniciar) recolhe sozinha ao pesquisar; "Nova pesquisa" a reabre (sem rolar a tela).
        self.entrada_scan = ft.Column([
            _rotulo("IDS OU URLS"),
            self.txt_ids,
            ft.Container(height=2),
            ft.Row([
                ft.Row([ft.Text("Limite de contas", size=13, color=C.WHITE70), self.txt_limite], spacing=10),
                self.btn_iniciar,
            ], alignment=ft.MainAxisAlignment.SPACE_BETWEEN, vertical_alignment=ft.CrossAxisAlignment.CENTER),
        ], spacing=8)
        # aparece depois da primeira pesquisa e alterna: "Nova pesquisa" (abre os campos) / "Recolher" (fecha de novo)
        self.btn_nova_pesquisa = ft.TextButton("Nova pesquisa", icon=ft.Icons.EXPAND_MORE_ROUNDED, visible=False,
                                               on_click=lambda e: self._recolher_busca(self.entrada_scan.visible),
                                               tooltip="Mostra ou esconde os campos para pesquisar outros jogadores")
        busca = ft.Column([
            self.entrada_scan,
            ft.Container(height=4),
            ft.Row([ft.Row([ft.Text("Status", size=12, color=C.WHITE54), self.btn_nova_pesquisa], spacing=12,
                           vertical_alignment=ft.CrossAxisAlignment.CENTER), self.lbl_status],
                   alignment=ft.MainAxisAlignment.SPACE_BETWEEN, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            self.barra_scan,
        ], spacing=8)
        return ft.Container(
            content=ft.Column([
                cabecalho_pagina("Scanner", "Cole IDs ou URLs para pesquisar e comparar perfis."),
                ft.Container(content=busca, bgcolor=BG_PANEL, padding=24, border_radius=14,
                             border=ft.border.all(1, BORDER_COLOR)),
                ft.Container(height=4),
                self.matrix,
            ], scroll=ft.ScrollMode.ADAPTIVE, spacing=14),
            padding=0,
        )

    def _recolher_busca(self, recolher):
        """Recolhe (ou reabre) IDs/limite/Iniciar; o status e a barra continuam à vista."""
        if not hasattr(self, "entrada_scan"):   # layout ainda não montado
            return
        self.entrada_scan.visible = not recolher
        self.btn_nova_pesquisa.visible = True
        self.btn_nova_pesquisa.text = "Nova pesquisa" if recolher else "Recolher"
        self.btn_nova_pesquisa.icon = ft.Icons.EXPAND_MORE_ROUNDED if recolher else ft.Icons.EXPAND_LESS_ROUNDED
        try:
            self.page.update()
        except Exception:
            pass

    def _painel_nuvem(self):
        return ft.Container(
            content=ft.Column([
                ft.Row([
                    ft.Text("RESULTADOS", weight=ft.FontWeight.BOLD, size=12, color=C.WHITE54),
                    ft.IconButton(ft.Icons.REFRESH, on_click=self._sincronizar_placar, icon_color=C.WHITE54),
                ], alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
                ft.Container(height=10),
                ft.Column([self.lbl_smurfs, ft.Text("SMURFS BANIDAS", size=11, weight=ft.FontWeight.BOLD, color=C.WHITE54),
                           ft.TextButton("Corrigir número", icon=ft.Icons.EDIT_OUTLINED, on_click=self._corrigir_smurfs,
                                         tooltip="Se o número de hoje está errado, digite o certo")],
                          horizontal_alignment=ft.CrossAxisAlignment.CENTER),
                ft.Divider(color=BORDER_COLOR, height=30),
                ft.Column([self.lbl_principais, ft.Text("PRINCIPAIS PUNIDAS", size=11, weight=ft.FontWeight.BOLD, color=C.WHITE54)],
                          horizontal_alignment=ft.CrossAxisAlignment.CENTER),
                ft.Divider(color=BORDER_COLOR, height=30),
                ft.Text("SINC GOOGLE SHEETS", size=11, weight=ft.FontWeight.BOLD, color=C.WHITE54),
                ft.Row([self.cb_planilha, self.btn_planilha]),
            ], horizontal_alignment=ft.CrossAxisAlignment.CENTER),
            bgcolor=BG_PANEL, padding=25, border_radius=12, border=ft.border.all(1, BORDER_COLOR),
        )

    def _painel_tox_resumo(self):
        def bloco(valor, rotulo):
            return ft.Column([valor, ft.Text(rotulo, size=11, weight=ft.FontWeight.BOLD, color=C.WHITE54)],
                             horizontal_alignment=ft.CrossAxisAlignment.CENTER)
        return ft.Container(
            content=ft.Column([
                ft.Text("TOXICIDADE (HOJE)", weight=ft.FontWeight.BOLD, size=12, color=C.WHITE54),
                ft.Container(height=6),
                bloco(self.lbl_tox_punidos, "PUNIDOS"),
                ft.Divider(color=BORDER_COLOR, height=20),
                bloco(self.lbl_tox_banidos, "BANIDOS"),
                ft.Divider(color=BORDER_COLOR, height=20),
                bloco(self.lbl_tox_alertas, "ALERTAS ENVIADOS"),
                ft.Divider(color=BORDER_COLOR, height=20),
                ft.Text("PUNIDOS POR NÍVEL", size=11, weight=ft.FontWeight.BOLD, color=C.WHITE54),
                self.col_tox_niveis,
            ], horizontal_alignment=ft.CrossAxisAlignment.CENTER, scroll=ft.ScrollMode.ADAPTIVE),
            bgcolor=BG_PANEL, padding=25, border_radius=12, border=ft.border.all(1, BORDER_COLOR),
        )

    def _painel_lateral(self, largura=350):
        """Registros: seletor Smurf | Toxicidade e, abaixo, as abas de cada grupo (Smurf: Nuvem/Sessão/Links;
        Toxicidade: Resumo/Sessão/Links). Largura fixa na aba Punição; `None` = ocupa a tela (Registros)."""
        cheio = largura is None
        tabs_smurf = ft.Container(
            content=ft.Tabs(selected_index=0, expand=cheio, tabs=[
                ft.Tab(text="Nuvem", content=self._painel_nuvem()),
                ft.Tab(text="Sessão", content=ft.Container(content=self.lista_sessao, padding=15)),
                ft.Tab(text="Links", content=ft.Container(content=self.lista_links, padding=15)),
            ]), expand=cheio,
        )
        tabs_tox = ft.Container(
            content=ft.Tabs(selected_index=0, expand=cheio, tabs=[
                ft.Tab(text="Resumo", content=self._painel_tox_resumo()),
                ft.Tab(text="Sessão", content=ft.Container(content=self.lista_sessao_tox, padding=15)),
                ft.Tab(text="Links", content=ft.Container(content=self.lista_links_tox, padding=15)),
            ]), expand=cheio, visible=False,
        )

        def trocar(e):
            escolhido = next(iter(self.seletor_registros.selected), "smurf")
            tabs_smurf.visible = escolhido == "smurf"
            tabs_tox.visible = escolhido == "toxicidade"
            self.page.update()

        self.seletor_registros = ft.SegmentedButton(
            selected={"smurf"}, allow_empty_selection=False, on_change=trocar,
            segments=[ft.Segment(value="smurf", label=ft.Text("Smurf")),
                      ft.Segment(value="toxicidade", label=ft.Text("Toxicidade"))],
        )
        self._tabs_registros = {"smurf": tabs_smurf, "toxicidade": tabs_tox}
        return ft.Container(
            content=ft.Column([self.seletor_registros, tabs_smurf, tabs_tox], spacing=10, expand=cheio),
            width=largura,
            expand=cheio,
        )

    def _aba_enforcement(self, com_painel=True):
        esquerda = ft.Container(
            content=ft.Column([ft.Container(padding=ft.padding.only(right=14), content=ft.Column([   # fora da barra de rolagem
                self.cb_modo.controle(com_menu=com_painel),
                ft.Container(height=10),
                self.frame_smurf,
                self.frame_inv,
                self.frame_comp,
                self.bloco_jogadores,
                ft.Container(height=10),
                self.frame_tox,
                self.frame_alerta,
                ft.Container(height=10),
                ft.Row([self.col_admin, self.col_nivel], spacing=20),
                ft.Container(height=10),
                self.chk_main_inativa,
                ft.Container(height=10),
                self.btn_banir,
                ft.Container(height=5),
                ft.Row([
                    ft.Text("STATUS:", size=10, weight=ft.FontWeight.BOLD, color=C.WHITE54),
                    self.lbl_status_ban,
                ], alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
                self.barra_ban,
                self.painel_execucao,
            ]))], scroll=ft.ScrollMode.ADAPTIVE),
            bgcolor=BG_PANEL, padding=28, border_radius=14,
            border=ft.border.all(1, BORDER_COLOR), expand=True,
        )
        cab = cabecalho_pagina("Punição", "Preencha os campos e execute. Cada ação fica registrada no histórico.")
        padding = 0   # o recuo da página vem do shell (igual às telas do Toxi)
        if not com_painel:
            return ft.Container(content=ft.Column([cab, ft.Row([esquerda], expand=True)], spacing=14, expand=True), padding=padding)
        direita = self._painel_lateral(350)
        return ft.Container(content=ft.Column([cab, ft.Row([esquerda, ft.Container(width=15), direita], expand=True)],
                                              spacing=14, expand=True), padding=padding)

    def cabecalho(self):
        """Cabeçalho do Garga (título + Modo Fantasma). Usado no modo standalone; no app
        unificado o shell cuida do título e o Modo Fantasma vai para Configurações."""
        return ft.Container(
            content=ft.Row([
                ft.Row([
                    ft.Icon(ft.Icons.SECURITY, color=C.TEAL_400),
                    ft.Text("GARGA INTEL ENFORCEMENT", weight=ft.FontWeight.BOLD, size=18, color=C.TEAL_400),
                ]),
                ft.Row([self.chk_invisivel]),
            ], alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
            padding=20,
            bgcolor=BG_MAIN,
            border=ft.border.only(bottom=ft.border.BorderSide(1, BORDER_COLOR)),
        )

    def _montar_layout(self):
        """Modo standalone (rollback): cabeçalho + abas, exatamente como antes."""
        self.page.add(self.cabecalho(), ft.Tabs(selected_index=0, expand=True, tabs=[
            ft.Tab(text="🔍 Scanner Matrix", content=self._layout_scanner()),
            ft.Tab(text="🔨 Punição", content=self._aba_enforcement()),
        ]))

    def iniciar(self):
        self._montar_layout()
        self.iniciar_servicos()

    def iniciar_servicos(self):
        """Threads e carga inicial. Serve ao modo standalone e ao app unificado."""
        threading.Thread(target=self._loop_eventos, daemon=True).start()
        self._sincronizar_placar()
        self._renderizar_registros()
        self._renderizar_historico()

    # ==========================================
    # CONTROLES PARA O APP UNIFICADO (cada um com um único pai)
    # ==========================================

    def controle_scanner(self):
        return self._layout_scanner()

    def controle_enforcement(self):
        """Formulário dos 5 modos, sem o painel lateral (que vira a visão Registros)."""
        return self._aba_enforcement(com_painel=False)

    def controle_registros(self):
        return ft.Container(
            content=ft.Column([cabecalho_pagina("Registros", "Placar na nuvem, sessão e links do que o robô fez."),
                               self._painel_lateral(None)], spacing=14, expand=True),
            padding=0, expand=True)

    def controle_modo_fantasma(self):
        return ft.Container(
            content=ft.Column([
                ft.Text("Garga Intel", weight=ft.FontWeight.BOLD, size=14),
                self.chk_invisivel,
                ft.Text("Executa o navegador do robô oculto durante varreduras e punições.",
                        size=11, color=C.WHITE54),
            ], spacing=8),
            padding=10,
        )

    def ocupado_enforcement(self):
        return bool(self._enforcer and self._enforcer.is_alive())

    # ---- ponte do Painel de Smurf: a página pede, o app executa pelo mesmo caminho da tela Smurf ----
    def ponte_punicao_painel(self):
        if getattr(self, "_ponte_painel", None) is None:
            from .painel_smurf.ponte_app import PonteApp
            self._ponte_painel = PonteApp(self)
        return self._ponte_painel

    def _ev_punicao_painel(self, cfg):
        ponte = self.ponte_punicao_painel()
        if self.ocupado_enforcement():       # o Painel já checou, mas o app é quem manda: duas punições nunca em paralelo
            ponte.registrar_recusa("Já tem uma punição rodando no app.")
            self._toast("Pedido do Painel de Smurf recusado: já tem uma punição rodando.", "warning")
            return
        ponte.registrar_inicio(cfg)
        smurfs = list(cfg.get("smurfs_ids") or [])
        # rastro: a punição começou fora da tela Smurf, então o app avisa e o registro guarda a origem e os IDs
        log.info("Punição iniciada pelo Painel de Smurf (origem=painel, modo=%s, admin=%s, principal=%s, smurfs=%s)",
                 cfg.get("modo"), cfg.get("admin_id"), cfg.get("main_id"), ",".join(smurfs))
        self._toast(f"Punição iniciada pelo Painel de Smurf: {len(smurfs) + 1} contas, admin {cfg.get('admin_id')}.",
                    "warning")
        self._iniciar_enforcement(cfg)

    def ocupado_scanner(self):
        return bool(self._varredura and self._varredura.is_alive())

    def ocupado(self):
        return self.ocupado_enforcement() or self.ocupado_scanner()

    def encerrar(self):
        """Fechamento seguro (idempotente): para o loop de eventos, libera esperas de login e
        fecha o navegador do Enforcement. A varredura (asyncio) não tem parada limpa: é thread
        daemon e termina com o processo; `ocupado()` serve para avisar o usuário antes."""
        if self._encerrar.is_set():
            return
        self._encerrar.set()
        self.evento_login.set()
        ctx_nav = getattr(self._enforcer, "_ctx", None)
        if ctx_nav is not None:
            fechar = threading.Thread(target=_fechar_contexto, args=(ctx_nav,), daemon=True)
            fechar.start()
            fechar.join(3)

    # ==========================================
    # LOOP DE EVENTOS
    # ==========================================

    def _loop_eventos(self):
        while not self._encerrar.is_set():
            try:
                ev = self.fila.get(timeout=0.2)
            except queue.Empty:
                continue
            handler = self._handlers.get(ev[0])
            try:
                if handler is None:
                    log.warning("Evento desconhecido: %r", ev[0])
                else:
                    handler(*ev[1:])
                self.page.update()
            except Exception:
                log.exception("Erro ao processar o evento %r", ev[0])

    def _ev_resultado(self, jogador):
        self.resultados.append(jogador)
        self._renderizar_resultados()

    def _ev_progresso(self, atual, total, msg):
        self.lbl_status.value = msg
        self.barra_scan.value = atual / total if total > 0 else 0

    def _ev_progresso_extra(self, msg):
        self.lbl_status.value = msg
        self.lbl_status_ban.value = msg

    def _ev_fim_varredura(self):
        self._btn_iniciar_estado(TXT_BTN_SCAN, ft.Icons.PLAY_ARROW_ROUNDED, False)
        self.barra_scan.value = 1
        if self.resultados:
            self.lbl_status.value = "Análise concluída."
            self._toast("Busca finalizada!", "info")
        else:
            self.lbl_status.value = "Nenhuma conta encontrada para os IDs informados."
            self._toast("Nenhuma conta encontrada. Confira os IDs ou as URLs.", "warning")

    def _ev_progresso_ban(self, msg, atual, total):
        self.lbl_status_ban.value = msg
        self.barra_ban.value = atual / total if total > 0 else 0

    def _ev_alvo(self, id_, estado, detalhe=""):
        self.status_alvos[id_] = (estado, detalhe)
        self._renderizar_execucao()

    def _ev_fim_ban(self, smurfs, principais, main_id, executadas):
        _esquecer_contas_do_painel()   # o Painel de Smurf não pode mostrar "não banido" de antes desta punição
        # Alvos que não chegaram a ser executados ficam marcados como não executados
        for id_, (estado, _) in list(self.status_alvos.items()):
            if estado == "pendente":
                self.status_alvos[id_] = ("ignorado", "Não executado")
        self._renderizar_execucao()

        modo = self._modo_execucao
        if modo == MODO_ALERTA:
            self._mostrar_resumo_alertas()
        self.btn_banir.disabled = False
        self.btn_banir.text = self._texto_btn_banir()

        if executadas or smurfs or principais:
            self.historico_sessao.append({
                "modo": modo,
                "main": main_id,
                "smurfs": executadas,
                "hora": datetime.now().strftime("%H:%M:%S"),
            })
            self._renderizar_historico()

        self.lbl_status_ban.value = f"Concluído: {smurfs} bans / {principais} punições."
        self.barra_ban.value = 1
        self._limpar_campos(modo)

    def _limpar_campos(self, modo):
        """Limpa só os campos do modo que acabou de rodar, mantendo o admin e o nível."""
        self.txt_prova.value = ""
        if modo in (MODO_SMURF, MODO_SMURF_SEM_PUNICAO):
            for campo in (self.txt_main_id, self.txt_smurfs, self.txt_obs_pri, self.txt_obs_smu):
                campo.value = ""
            self.revela_pri.fechar()
            self.revela_smu.fechar()
            self._ajustar_campos_principal()
        elif modo == MODO_INVERSAO:
            for campo in (self.txt_inv_atual, self.txt_inv_nova, self.txt_nota_inv):
                campo.value = ""
        elif modo == MODO_COMPARTILHAMENTO:
            self.txt_comp_ids.value = ""
            self.txt_obs_comp.value = ""
            self.revela_comp.fechar()
        else:
            self.txt_reportante.value = ""
            self.txt_partida.value = ""
            self.txt_descricao.value = ""
            self.dd_motivo.value = None
            self.dd_alerta.value = None
            self._guardar_mensagem(None)
            self.txt_alerta_ids.value = ""
            self.linhas_tox = self.linhas_tox[:1]
            self.linhas_tox[0]["txt"].value = ""
            self.linhas_tox[0]["dd"].value = None
            self._atualizar_lista_tox()

    def _ev_alerta_feito(self, alvo, nome, link):
        self._alertas_feitos.append((alvo, nome, link))

    def _mostrar_resumo_alertas(self):
        if not self._alertas_feitos:
            return
        linhas = []
        for alvo, nome, link in self._alertas_feitos:
            linhas.append(ft.Text(f"• {alvo} — {nome}", size=13, weight=ft.FontWeight.BOLD))
            linhas.append(ft.Text(f"   Print: {link}", size=12, color=C.WHITE54))
        dlg = ft.AlertDialog(
            title=ft.Text("Alertas enviados", weight=ft.FontWeight.BOLD),
            content=ft.Column(linhas, spacing=3, scroll=ft.ScrollMode.ADAPTIVE, height=260, width=440),
            actions=[ft.TextButton("Fechar", on_click=lambda _: self.page.close(dlg))],
        )
        self._alertas_feitos = []
        self.page.open(dlg)

    def _ev_registro_salvo(self, id_, tipo, status, extra=None):
        item = {
            "id": id_,
            "tipo": tipo,
            "status": status,
            "data": datetime.now().strftime("%d/%m/%Y %H:%M:%S"),
        }
        if extra:  # Toxicidade: nível aplicado e link de prova (registros antigos não têm)
            item.update({k: v for k, v in extra.items() if k in ("nivel", "prova") and v})
        self.historico_permanente.append(item)
        save_history(self.historico_permanente)
        # A nuvem é gravada pelo próprio motor (GargaEnforcer._historico_nuvem), com principal/secundárias, nível,
        # motivo e report; aqui fica só o histórico local da tela Registros.
        self._renderizar_registros()

    def _btn_iniciar_estado(self, texto, icone, desabilitado):
        self.btn_iniciar.text = texto
        self.btn_iniciar.icon = icone
        self.btn_iniciar.disabled = desabilitado

    def _ev_pedir_login(self):
        for btn in (self.btn_iniciar, self.btn_banir):
            btn.text = TXT_BTN_LOGIN
            btn.disabled = False
        self.btn_iniciar.on_click = self._acao_login
        self.btn_banir.on_click = self._acao_login

    def _acao_login(self, e=None):
        self.evento_login.set()
        for btn in (self.btn_iniciar, self.btn_banir):
            btn.text = "Aguardando login..."
            btn.disabled = True
        self.page.update()

    def _ev_popup_aviso(self, msg):
        dlg = ft.AlertDialog(
            title=ft.Text("Aviso", weight=ft.FontWeight.BOLD),
            content=ft.Text(msg),
            actions=[ft.TextButton("Entendi", on_click=lambda _: self.page.close(dlg))],
        )
        self.page.open(dlg)

    def _ev_erro(self, msg):
        _esquecer_contas_do_painel()   # punição interrompida pode ter aplicado parte
        for id_, (estado, _) in list(self.status_alvos.items()):
            if estado == "executando":
                self.status_alvos[id_] = ("interrompido", "Operação interrompida")
        self._renderizar_execucao()
        self._restaurar_botoes()
        self.lbl_status.value = msg
        self.lbl_status_ban.value = msg
        self._toast(msg, "error")

    def _ev_notificacao_planilha(self, msg):
        self.lbl_status_ban.value = msg

    def _ev_fim_planilha(self, msg):
        self._toast(msg, "success")

    def _ev_reset_planilha(self):
        self.btn_planilha.disabled = False
        self.btn_planilha.text = "Enviar"

    # ==========================================
    # BOTÕES, TOASTS E UTILITÁRIOS
    # ==========================================

    def _texto_btn_banir(self):
        return TXT_BTN_BANIR.get(self.cb_modo.value, TXT_BTN_BANIR[MODO_SMURF])

    def _restaurar_botoes(self):
        self._btn_iniciar_estado(TXT_BTN_SCAN, ft.Icons.PLAY_ARROW_ROUNDED, False)
        self.btn_iniciar.on_click = self._iniciar_varredura
        self.btn_banir.text = self._texto_btn_banir()
        self.btn_banir.disabled = False
        self.btn_banir.on_click = self._on_banir

    def _toast(self, mensagem, tipo="info"):
        cor = {"error": C.RED_700, "warning": C.ORANGE_700}.get(tipo, C.TEAL_600)
        icone = {"error": "❌", "warning": "⚠️"}.get(tipo, "✅")
        erro = tipo == "error"
        self.page.open(ft.SnackBar(
            content=ft.Text(f"{icone} {mensagem}", weight=ft.FontWeight.BOLD, color=C.WHITE),
            bgcolor=cor,
            # erro de automação: um clique abre o log, sem sair do app
            action="Ver logs" if erro else None,
            on_action=(lambda e: self._ver_logs()) if erro else None,
            duration=12000 if erro else 4000,
        ))

    def _ver_logs(self):
        from . import logs_ui
        logs_ui.abrir_dialogo_log(self.page)

    def _admin_id(self):
        return so_digitos(self.txt_admin_id.value)

    def _on_mudar_modo(self, e=None):
        modo = self.cb_modo.value
        self.frame_smurf.visible = modo in (MODO_SMURF, MODO_SMURF_SEM_PUNICAO)
        self.frame_inv.visible = modo == MODO_INVERSAO
        self.frame_comp.visible = modo == MODO_COMPARTILHAMENTO
        self.frame_tox.visible = modo == MODO_TOXICIDADE
        self.frame_alerta.visible = modo == MODO_ALERTA
        self.bloco_jogadores.visible = modo == MODO_TOXICIDADE
        self.bloco_prova.visible = modo == MODO_TOXICIDADE
        # Só a Toxicidade pune por jogador, com nível próprio; o Alerta só envia mensagem
        for reg in self.linhas_tox:
            reg["dd"].visible = modo == MODO_TOXICIDADE
        self._ajustar_campos_principal()
        self.btn_banir.text = self._texto_btn_banir()
        self.page.update()

    def _on_mudar_acao_principal(self, e=None):
        self._ajustar_campos_principal()
        self.page.update()

    def _ajustar_campos_principal(self):
        """Nível e 'principal inativa' só valem quando alguém é punido; no Smurf, só se a principal for punida."""
        modo = self.cb_modo.value
        if modo in (MODO_SMURF, MODO_SMURF_SEM_PUNICAO):
            punir = modo == MODO_SMURF   # sem punição: a principal só recebe observação
            self.lbl_principal.value = TXT_PRINCIPAL_PUNIDA if punir else "CONTA PRINCIPAL · SÓ RECEBE OBSERVAÇÃO"
            self.col_nivel.visible = punir
            self.chk_main_inativa.visible = punir
        else:
            self.col_nivel.visible = modo not in (MODO_TOXICIDADE, MODO_ALERTA)
            self.chk_main_inativa.visible = modo == MODO_INVERSAO

    # ==========================================
    # VARREDURA
    # ==========================================

    def _iniciar_varredura(self, e=None):
        texto = self.txt_ids.value or ""
        if not separar_tokens(texto):
            self._toast("Insira pelo menos um ID.", "warning")
            return
        ids = [i for i in map(extrair_id_limpo, separar_tokens(texto)) if i]
        if not ids:
            self._toast("Nenhum ID Steam ou GC válido foi detetado!", "error")
            return

        limite_txt = self.txt_limite.value or ""
        limite = int(limite_txt) if limite_txt.isdigit() else 0

        self._btn_iniciar_estado(TXT_BTN_SCAN_OCUPADO, ft.Icons.HOURGLASS_BOTTOM_ROUNDED, True)
        self.lbl_status.value = "A preparar terreno para nova análise..."
        self.barra_scan.value = 0
        self._recolher_busca(True)
        self.resultados.clear()
        self.estado_scan.pop("colunas", None)   # nova busca: colunas na ordem de sempre
        self.matrix.controls = [self._estado_vazio_scan()]
        self.page.update()

        self._varredura = GargaWorker(
            ids, self.fila, self.evento_login,
            True, limite, self.chk_invisivel.value,  # análise cross-account (HWID) sempre ativa
        )
        self._varredura.start()

    @staticmethod
    def _estado_vazio_scan():
        """Antes da primeira busca: diz o que a tela mostra, em vez de um buraco vazio."""
        return ft.Container(
            content=ft.Column([
                ft.Icon(ft.Icons.COMPARE_ARROWS_ROUNDED, size=34, color=C.WHITE38),
                ft.Text("As contas pesquisadas aparecem aqui, lado a lado", size=14, weight=ft.FontWeight.W_600, color=C.WHITE70),
                ft.Text("Cole um ou mais IDs ou URLs da GC (ou IDs da Steam) e clique em Iniciar.", size=12, color=C.WHITE54),
            ], horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=6),
            alignment=ft.alignment.center, padding=ft.padding.symmetric(vertical=56))

    def _renderizar_resultados(self):
        contas = scanner_matriz.unificar(self.resultados)
        limite = (self.txt_limite.value or "").strip()
        self.matrix.controls = [scanner_ui.construir(contas, self.estado_scan, self._mudar_scan,
                                                     abrir_url=self.page.launch_url, copiar=self._copiar_resumo_scan,
                                                     limite=limite if limite.isdigit() and int(limite) else None)] if contas             else [self._estado_vazio_scan()]

    def _copiar_resumo_scan(self):
        texto = scanner_matriz.resumo_texto(scanner_matriz.unificar(self.resultados))
        self.page.set_clipboard(texto)
        self._toast("Resumo copiado!", "success")

    def _mudar_scan(self, chave, valor):
        """Filtro, ordem, "só o que bate" e "mostrar mais" da matriz: muda e redesenha só a matriz."""
        self.estado_scan[chave] = valor
        if chave not in ("tudo", "colunas"):
            self.estado_scan["tudo"] = False
        self._renderizar_resultados()
        try:
            self.matrix.update()
        except Exception:
            self.page.update()

    def _ler_ids(self, texto):
        """Converte o texto em IDs válidos. Devolve None (com aviso) se algum token for inválido."""
        ids = []
        for token in separar_tokens(texto):
            limpo = extrair_id_limpo(token)
            if not limpo:
                self._toast(f"'{token}' não é um ID válido!", "error")
                return None
            ids.append(limpo)
        return ids

    def _ler_config_banimento(self):
        """Valida a tela e devolve (cfg, resumo) ou None. Nada é executado aqui."""
        admin = self._admin_id()
        # Só a Toxicidade usa prova: texto digitado antes em outro modo (campo oculto) não vale
        prova = (self.txt_prova.value or "").strip() if self.cb_modo.value == MODO_TOXICIDADE else ""
        if not admin:
            self._toast("ID Admin Inválido!", "error")
            return None
        # Prova é obrigatória só na toxicidade; os outros modos não têm esse campo
        if not prova and self.cb_modo.value == MODO_TOXICIDADE:
            self._toast("Informe o link da prova.", "error")
            return None

        base = {
            "modo": self.cb_modo.value,
            "admin_id": admin,
            "prova": prova,
            "nivel_punicao": self.cb_nivel.value,
            "main_inativa": self.chk_main_inativa.value,
            "punir_principal": True,
            "invisivel": self.chk_invisivel.value,
            "main_id": "",
            "smurfs_ids": [],
            "obs_principal": "",
            "obs_smurfs": "",
            "nivel_por_alvo": {},
            "toxicidade": {},
        }
        configs = {
            MODO_SMURF: self._config_smurf,
            MODO_SMURF_SEM_PUNICAO: self._config_smurf,
            MODO_INVERSAO: self._config_inversao,
            MODO_COMPARTILHAMENTO: self._config_compartilhamento,
            MODO_TOXICIDADE: self._config_toxicidade,
            MODO_ALERTA: self._config_alerta,
        }
        return configs[base["modo"]](base)

    def _rotulo_nivel(self, valor):
        return dict(NIVEIS_PUNICAO).get(valor, valor)

    def _config_smurf(self, base):
        sem_punicao = base["modo"] == MODO_SMURF_SEM_PUNICAO
        # Nos dois tipos de Smurf, o ID da principal e o da secundária são obrigatórios (decisão do Celso). O caminho
        # do motor "só a secundária, sem principal" continua no core, mas nenhuma tela chega nele.
        texto_main = (self.txt_main_id.value or "").strip()
        if not texto_main:
            self._toast("Informe o ID da conta principal.", "error")
            return None
        main = extrair_id_limpo(texto_main)
        if not main:
            self._toast("ID da conta principal inválido!", "error")
            return None
        smurfs = self._ler_ids(self.txt_smurfs.value)
        if smurfs is None:
            return None
        if not smurfs:
            self._toast("Informe o ID da conta secundária (smurf).", "error")
            return None
        if main in smurfs:
            self._toast("A principal não pode ser também smurf.", "error")
            return None

        punir = not sem_punicao
        base.update(main_id=main, smurfs_ids=smurfs, punir_principal=punir,
                    obs_principal=self.txt_obs_pri.value or "", obs_smurfs=self.txt_obs_smu.value or "")
        if punir:
            linha_main = (f"Principal {main}: cartão {self._rotulo_nivel(self.cb_nivel.value)}"
                          + (" (inativa: alerta)" if base["main_inativa"] else ""))
        else:
            linha_main = f"Principal {main}: SEM punição, só uma observação com o link das secundárias."
        resumo = [
            linha_main,
            "Smurfs (permaban automático):",
            *[f"  • {s}" for s in smurfs],
        ]
        return base, resumo

    def _config_inversao(self, base):
        atual = extrair_id_limpo(self.txt_inv_atual.value or "")
        if not atual:
            self._toast("Conta A (punição atual) inválida!", "error")
            return None
        novas = self._ler_ids(self.txt_inv_nova.value)
        if novas is None:
            return None
        if not novas:
            self._toast("Informe a conta B (a que vira smurf)!", "error")
            return None
        if atual in novas:
            self._toast("As duas contas precisam ser diferentes.", "error")
            return None

        base.update(main_id=atual, smurfs_ids=novas, obs_principal=self.txt_nota_inv.value or "")
        resumo = [
            f"Conta A {atual}: desbanir e receber cartão {self._rotulo_nivel(self.cb_nivel.value)} como principal",
            "Conta B vira smurf (permaban automático):",
            *[f"  • {s}" for s in novas],
        ]
        return base, resumo

    def _config_compartilhamento(self, base):
        ids = self._ler_ids(self.txt_comp_ids.value)
        if ids is None:
            return None
        if not ids:
            self._toast("Insira IDs!", "error")
            return None

        base.update(smurfs_ids=ids, obs_smurfs=self.txt_obs_comp.value or "")
        resumo = [f"Cartão {self._rotulo_nivel(self.cb_nivel.value)} para:", *[f"  • {i}" for i in ids]]
        return base, resumo

    def _config_toxicidade(self, base):
        reportante = extrair_id_limpo(self.txt_reportante.value or "")
        if not reportante:
            self._toast("Reportante inválido!", "error")
            return None
        # Partida é opcional (pedido do Celso): vazia, o robô não preenche o campo; preenchida, tem de ter o número
        texto_partida = (self.txt_partida.value or "").strip()
        partida = extrair_numero_final(texto_partida) if texto_partida else ""
        if texto_partida and not partida:
            self._toast("Partida inválida! Deixe em branco se não houver.", "error")
            return None
        motivo = self.dd_motivo.value
        if not motivo:
            self._toast("Selecione o motivo da punição.", "error")
            return None
        descricao = (self.txt_descricao.value or "").strip()
        if not descricao:
            self._toast("Descreva o que aconteceu na partida.", "error")
            return None

        jogadores = self._ler_jogadores()
        if jogadores is None:
            return None
        alvos, niveis = jogadores

        base.update(
            smurfs_ids=alvos,
            nivel_por_alvo=niveis,
            toxicidade={
                "motivo_id": motivo,
                "descricao": descricao,
                "partida_id": partida,
                "partida_txt": texto_partida,
                "reportante_id": reportante,
                "reportante_txt": self.txt_reportante.value.strip(),
            },
        )
        resumo = [
            f"Reportante: {reportante}",
            f"Partida: {partida or '(sem partida)'}",
            f"Motivo: {dict(MOTIVOS_PUNICAO).get(motivo, motivo)}",
            "Jogadores:",
            *[f"  • {a}: {'Ban permanente' if niveis[a] == NIVEL_BAN else 'cartão ' + self._rotulo_nivel(niveis[a])}"
              for a in alvos],
        ]
        return base, resumo

    # ==========================================
    # ENFORCEMENT: CONFIRMAÇÃO E EXECUÇÃO
    # ==========================================

    def _ler_jogadores(self, exigir_nivel=True):
        """Lê as linhas de jogador (e o nível, se exigido). Devolve (ids, {id: nível}) ou None (com aviso)."""
        alvos, niveis = [], {}
        for reg in self.linhas_tox:
            alvo = extrair_id_limpo(reg["txt"].value or "")
            if not alvo:
                self._toast(f"Jogador inválido: '{reg['txt'].value}'", "error")
                return None
            if exigir_nivel and reg["dd"].value is None:
                self._toast(f"Escolha o nível de punição de {alvo}.", "error")
                return None
            if alvo in niveis:
                self._toast(f"{alvo} aparece mais de uma vez.", "error")
                return None
            alvos.append(alvo)
            niveis[alvo] = reg["dd"].value
        return alvos, niveis

    def _alerta_padrao(self):
        return next((a for a in ALERTAS if a["chave"] == self.dd_alerta.value), None)

    def _alerta_escolhido(self):
        """O alerta da lista com o título e o texto deste envio, se foram editados."""
        alerta = self._alerta_padrao()
        return alerta and {**alerta, **(self._mensagem_editada or {})}

    def _guardar_mensagem(self, editada):
        self._mensagem_editada = editada
        self.btn_ver_alerta.text = TXT_VER_ALERTA_EDITADA if editada else TXT_VER_ALERTA

    def _mudou_alerta(self, e=None):
        self._guardar_mensagem(None)     # a edição era da mensagem anterior
        self.page.update()

    def _salvar_mensagem(self, assunto, texto):
        """Guarda a edição deste envio. Devolve False se faltar título ou texto."""
        assunto, texto = (assunto or "").strip(), (texto or "").strip()
        if not assunto or not texto:
            return False
        padrao = self._alerta_padrao()
        igual = assunto == padrao["assunto"].strip() and texto == padrao["texto"].strip()
        self._guardar_mensagem(None if igual else {"assunto": assunto, "texto": texto})
        return True

    def _abrir_mensagem_alerta(self, e=None):
        alerta = self._alerta_escolhido()
        if alerta is None:
            self._toast("Escolha o tipo de alerta.", "warning")
            return
        padrao = self._alerta_padrao()
        tf_assunto = ft.TextField(value=alerta["assunto"], label="Título", **INPUT_STYLE)
        tf_texto = ft.TextField(value=alerta["texto"], label="Texto", min_lines=10, max_lines=16, **INPUT_STYLE_MULTI)
        aviso = ft.Text("", size=12, color=C.RED_400)

        def restaurar(_):
            tf_assunto.value, tf_texto.value, aviso.value = padrao["assunto"], padrao["texto"], ""
            self.page.update()

        def salvar(_):
            if self._salvar_mensagem(tf_assunto.value, tf_texto.value):
                self.page.close(dlg)
                self.page.update()
            else:
                aviso.value = "Preencha o título e o texto."
                self.page.update()

        dlg = ft.AlertDialog(
            modal=True,
            title=ft.Text(alerta["nome"], weight=ft.FontWeight.BOLD),
            content=ft.Column([
                ft.Text("É isto que o jogador vai receber. A edição vale só para este envio.", size=12, color=C.WHITE54),
                tf_assunto, tf_texto, aviso,
            ], tight=True, spacing=12, width=560, scroll=ft.ScrollMode.AUTO),
            actions=[ft.TextButton("Restaurar padrão", on_click=restaurar),
                     ft.TextButton("Cancelar", on_click=lambda _: self.page.close(dlg)),
                     ft.ElevatedButton("Salvar", style=BTN_PRIMARY, on_click=salvar)],
        )
        self.page.open(dlg)

    def _config_alerta(self, base):
        """Alerta: envia a mensagem padrão a cada jogador. Não exige nível nem motivo."""
        alerta = self._alerta_escolhido()
        if alerta is None:
            self._toast("Escolha o tipo de alerta.", "error")
            return None
        alvos = self._ler_ids(self.txt_alerta_ids.value)
        if alvos is None:
            return None
        if not alvos:
            self._toast("Informe pelo menos um jogador.", "error")
            return None
        alvos = list(dict.fromkeys(alvos))  # remove IDs repetidos, mantendo a ordem

        base.update(
            smurfs_ids=alvos,
            toxicidade={
                "nome": alerta["nome"],
                "obs": ROTULOS_OBSERVACAO.get(alerta["chave"], alerta["nome"]),
                "assunto": alerta["assunto"],
                "texto": alerta["texto"],
            },
        )
        resumo = [
            f"Mensagem: {alerta['nome']}" + (" (editada para este envio)" if self._mensagem_editada else ""),
            f"Assunto: {alerta['assunto']}",
            *([f"Texto: {alerta['texto']}"] if self._mensagem_editada else []),
            "Jogadores que receberão a mensagem:",
            *[f"  • {a}" for a in alvos],
        ]
        return base, resumo

    def _on_banir(self, e=None):
        # nada é executado daqui: só abre a confirmação, e nunca com outra punição rodando
        if self.ocupado_enforcement():
            self._toast("Já tem uma punição rodando. Espere terminar.", "warning")
            return
        resultado = self._ler_config_banimento()
        if resultado is not None:
            cfg, resumo = resultado
            self._confirmar_execucao(cfg, resumo)

    def _confirmar_execucao(self, cfg, resumo):
        pedido = self._pedido_confirmacao = object()     # só a confirmação mais nova vale, e uma vez só
        linhas = [ft.Text(linha, size=12) for linha in resumo]
        if cfg["prova"]:
            linhas.append(ft.Text(f"Prova: {cfg['prova']}", size=12, color=C.WHITE54))

        btn_ok = ft.ElevatedButton("Executar", style=BTN_DANGER, disabled=True)
        ciente = ft.Checkbox(
            label="Entendo que a ação é executada no site e não pode ser desfeita",
            value=False,
        )

        def ao_marcar(e):
            btn_ok.disabled = not ciente.value
            self.page.update()

        def executar(e):
            # um clique de cada vez (a trava cobre o intervalo até o robô estar vivo) e nunca com outra punição rodando
            if not self._trava_inicio.acquire(blocking=False):
                return
            try:
                self.page.close(dlg)
                if self._pedido_confirmacao is not pedido:       # já executada, ou há uma confirmação mais nova
                    return
                self._pedido_confirmacao = None
                if self.ocupado_enforcement():
                    self._toast("Já tem uma punição rodando. Espere terminar.", "warning")
                    return
                self._iniciar_enforcement(cfg)
            finally:
                self._trava_inicio.release()

        ciente.on_change = ao_marcar
        btn_ok.on_click = executar

        dlg = ft.AlertDialog(
            modal=True,
            title=ft.Text(f"Confirmar: {nome_do_tipo(cfg['modo'])}", weight=ft.FontWeight.BOLD),
            content=ft.Column([
                ft.Column(linhas, spacing=4, tight=True),
                ft.Divider(height=12),
                ciente,
            ], tight=True, width=460),
            actions=[
                ft.TextButton("Cancelar", on_click=lambda _: self.page.close(dlg)),
                btn_ok,
            ],
        )
        self.page.open(dlg)

    def _reservar_no_registro(self, cfg):
        """Trava compartilhada com o app novo: antes do navegador, as contas desta punição vão para o `registro.db` deste
        PC. Devolve a trava ou None (recusa: nada é aberto)."""
        modo = cfg["modo"]
        tipo = "smurf.punir" if modo in (MODO_SMURF, MODO_SMURF_SEM_PUNICAO, MODO_INVERSAO) else "garga.punir"
        contas = [c for c in [cfg.get("main_id"), *cfg["smurfs_ids"]] if c]
        try:
            return classico.Trava(
                "", contas, tipo=tipo, chave=classico.chave_manual(CHAVES_DO_REGISTRO[modo]),
                # Steam64 só vira ID da GC dentro do robô: outro "espaço", e o app novo recusa na dúvida
                espaco="steam" if any(eh_id_steam(c) for c in contas) else classico.ESPACO).reservar()
        except classico.Recusado as e:
            mensagem = str(e)
        except Exception as e:
            log.warning("registro de ações falhou (%s)", type(e).__name__)
            mensagem = classico.MENSAGENS["registro"]
        if getattr(self, "_ponte_painel", None) is not None:
            self._ponte_painel.registrar_recusa(mensagem)
        self.lbl_status_ban.value = mensagem
        self._toast(mensagem, "error")
        self.page.update()
        return None

    def _iniciar_enforcement(self, cfg):
        trava = self._reservar_no_registro(cfg)
        if trava is None:
            return
        try:
            self._modo_execucao = cfg["modo"]
            self.prefs.update(admin_id=cfg["admin_id"], planilha=self.cb_planilha.value)
            save_local_prefs(self.prefs)

            alvos = cfg["smurfs_ids"]
            if cfg["modo"] == MODO_INVERSAO:
                ordem = [cfg["main_id"], *alvos]
            elif cfg["modo"] in (MODO_SMURF, MODO_SMURF_SEM_PUNICAO):
                ordem = [*alvos, cfg["main_id"]] if cfg["main_id"] else alvos
            else:
                ordem = alvos
            self.status_alvos = {a: ("pendente", "") for a in ordem}
            self._renderizar_execucao()

            self.btn_banir.text = "A EXECUTAR..."
            self.btn_banir.disabled = True
            self.barra_ban.value = 0
            self.page.update()

            self._alertas_feitos = []
            self._enforcer = GargaEnforcer(
                **cfg,
                fila_eventos=self.fila,
                evento_login=self.evento_login,
                ao_terminar=lambda motor: fechar_registro(trava, motor),
            )
            self._enforcer.start()
        except BaseException:
            trava.encerrar(())     # o robô não começou: nada foi clicado, as contas não ficam presas como incertas
            raise

    def _renderizar_execucao(self):
        self.painel_execucao.controls.clear()
        for id_, (estado, detalhe) in self.status_alvos.items():
            icone, cor = ICONES_ESTADO.get(estado, ICONES_ESTADO["pendente"])
            self.painel_execucao.controls.append(ft.Row([
                ft.Icon(icone, size=16, color=cor),
                ft.Text(id_, size=12, weight=ft.FontWeight.BOLD, expand=True),
                ft.Text(detalhe or ROTULOS_ESTADO.get(estado, estado), size=11, color=cor),
            ], spacing=8))

    # ==========================================
    # PLANILHA E PLACAR
    # ==========================================

    def _on_enviar_planilha(self, e=None):
        try:
            total = int(self.lbl_smurfs.value)
        except ValueError:
            total = 0
        if total == 0:
            self._toast("Nenhum banimento para registrar.", "warning")
            return
        # A planilha recebe só o que é NOVO desde o último envio (soma na célula do dia, sem sobrescrever o que foi
        # ajustado à mão): a diferença entre o total de hoje no software e o que já foi enviado.
        admin = self._admin_id()
        ja_enviado = get_planilha_enviado(admin, self.cb_planilha.value)   # None: o worker confere na planilha
        # (mesmo sem novidade no software o worker confere a planilha: bans lançados por fora passam a contar aqui)
        self.btn_planilha.text = "Enviando..."
        self.btn_planilha.disabled = True
        self.page.update()
        GargaSheetAPIWorker(self.cb_planilha.value, total, self.fila, admin_id=admin, ja_enviado=ja_enviado).start()

    def _corrigir_smurfs(self, e=None):
        """Acerta à mão o número de smurfs banidas de hoje (define o valor, não soma)."""
        admin = self._admin_id()
        if not admin:
            self._toast("Preencha o seu ID de admin para corrigir o placar.", "warning")
            return
        campo = ft.TextField(label="Smurfs banidas hoje", value=str(self.lbl_smurfs.value), autofocus=True,
                             keyboard_type=ft.KeyboardType.NUMBER, width=220)

        def salvar(_=None):
            try:
                novo = int(str(campo.value).strip())
                if novo < 0:
                    raise ValueError
            except ValueError:
                campo.error_text = "Digite um número inteiro (0 ou mais)."
                self.page.update()
                return
            s, p = corrigir_placar(admin, novo)
            self.page.close(dlg)
            self._mostrar_placar(s, p)
            self.page.update()
            self._toast(f"Placar corrigido para {s}. Se a planilha estiver diferente, ajuste a célula nela.", "success")

        campo.on_submit = salvar
        dlg = ft.AlertDialog(title=ft.Text("Corrigir smurfs banidas"), content=campo,
                             actions=[ft.TextButton("Cancelar", on_click=lambda _: self.page.close(dlg)),
                                      ft.TextButton("Salvar", on_click=salvar)])
        self.page.open(dlg)

    def _mostrar_placar(self, smurfs, principais):
        self.lbl_smurfs.value = str(smurfs)
        self.lbl_principais.value = str(principais)

    def _sincronizar_placar(self, e=None):
        admin = self._admin_id()
        if not admin:
            return
        self.prefs["admin_id"] = admin
        save_local_prefs(self.prefs)
        s_local, p_local = get_local_score(admin)
        self._mostrar_placar(s_local, p_local)
        self.page.update()
        threading.Thread(target=self._puxar_placar, args=(admin, s_local, p_local), daemon=True).start()

    def _puxar_placar(self, admin, s_local, p_local):
        s, p = sincronizar_dados_nuvem_para_local(admin)
        if (s, p) != (s_local, p_local):
            self.fila.put(("placar", s, p))

    # ==========================================
    # HISTÓRICO E REGISTROS
    # ==========================================

    def _renderizar_registros(self):
        for lista, grupo in ((self.lista_links, "smurf"), (self.lista_links_tox, "toxicidade")):
            lista.controls.clear()
            itens = [i for i in self.historico_permanente if grupo_do_registro(i.get("tipo")) == grupo]
            if not itens:
                lista.controls.append(ft.Text("Nenhum registro permanente encontrado.", color=C.WHITE54))
            for item in reversed(itens):
                lista.controls.append(self._cartao_registro(item))
        self._atualizar_resumo_tox()

    def _atualizar_resumo_tox(self):
        """Contadores de hoje da Toxicidade, derivados do histórico permanente (nada novo a migrar)."""
        resumo = resumo_toxicidade(self.historico_permanente, datetime.now())
        self.lbl_tox_punidos.value = str(resumo["punidos"])
        self.lbl_tox_banidos.value = str(resumo["banidos"])
        self.lbl_tox_alertas.value = str(resumo["alertas"])
        rotulos = dict(NIVEIS_PUNICAO)
        self.col_tox_niveis.controls = [
            ft.Text(f"{self._rotulo_nivel_registro(n) if n != 'sem' else 'Nível não registrado'}: {q}",
                    size=12, color=C.WHITE70)
            for n, q in resumo["por_nivel"].items() if q
        ] or [ft.Text("Nenhum punido hoje.", size=12, color=C.WHITE54)]

    def _cartao_registro(self, item):
        link = f"{GC_BASE}/player/{item.get('id', '')}"
        return ft.Container(
            content=ft.Row([
                ft.Column([
                    ft.Text(f"ID: {item.get('id', '-')} ({item.get('tipo', '-')})",
                            weight=ft.FontWeight.BOLD, color=C.TEAL_400),
                    ft.Text(f"Status: {item.get('status', '-')} | Data: {item.get('data', '-')}",
                            size=11, color=C.WHITE54),
                    *([ft.Text(f"Nível: {self._rotulo_nivel_registro(item['nivel'])}", size=11, color=C.WHITE70)]
                      if item.get("nivel") else []),
                ], spacing=2),
                ft.Row([
                    *([ft.IconButton(ft.Icons.FACT_CHECK_OUTLINED, tooltip="Abrir prova", icon_size=18,
                                     on_click=lambda e, url=item["prova"]: e.page.launch_url(url))]
                      if item.get("prova") else []),
                    ft.IconButton(
                        ft.Icons.OPEN_IN_BROWSER, tooltip="Abrir Perfil", icon_size=18,
                        on_click=lambda e, url=link: e.page.launch_url(url),
                    ),
                    ft.IconButton(
                        ft.Icons.COPY, tooltip="Copiar Link", icon_size=18,
                        on_click=lambda e, url=link: (e.page.set_clipboard(url), self._toast("Link copiado!", "success")),
                    ),
                ], spacing=0),
            ], alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
            padding=10,
            bgcolor=BG_INPUT,
            border_radius=8,
            border=ft.border.all(1, BORDER_COLOR),
            margin=5,
        )

    def _rotulo_nivel_registro(self, nivel):
        return "Banido" if str(nivel) == "ban" else dict(NIVEIS_PUNICAO).get(str(nivel), f"Cartão {nivel}")

    def _renderizar_historico(self):
        for lista, grupo in ((self.lista_sessao, "smurf"), (self.lista_sessao_tox, "toxicidade")):
            lista.controls.clear()
            itens = [i for i in self.historico_sessao if grupo_do_registro(i.get("modo")) == grupo]
            if not itens:
                lista.controls.append(ft.Text("Nenhuma ação registada.", color=C.WHITE54))
            for item in reversed(itens):
                lista.controls.append(self._cartao_sessao(item))

    def _cartao_sessao(self, item):
        modo = item.get("modo", "")
        if modo == MODO_COMPARTILHAMENTO:
            titulo, cor = "🤝 Compartilhamento", C.BLUE_400
        elif modo == MODO_INVERSAO:
            titulo, cor = "🔁 Inversão", C.AMBER_400
        elif modo == MODO_TOXICIDADE:
            titulo, cor = "⚠️ Toxicidade", C.RED_400
        elif modo == MODO_ALERTA:
            titulo, cor = "🚨 Alerta", C.RED_400
        else:
            titulo, cor = "👑 Principal", C.ORANGE_400

        detalhes = [
            ft.Text(f" ↳ {'📨 Enviado' if modo == MODO_ALERTA else '🔨 Punida'}: {s}", color=C.RED_400, size=13)
            for s in item.get("smurfs", [])
        ] or [ft.Text(" ↳ ⚠ Nenhuma conta extra", color=C.WHITE54, size=13)]

        return ft.Container(
            content=ft.Column([
                ft.Text(f"{titulo}: {item.get('main') or '-'}", color=cor, weight=ft.FontWeight.BOLD),
                ft.Divider(height=1, color=BORDER_COLOR),
                *detalhes,
                ft.Text(f"Hora: {item.get('hora', '')}", size=10, color=C.WHITE54,
                        text_align=ft.TextAlign.RIGHT),
            ]),
            border=ft.border.all(1, BORDER_COLOR),
            border_radius=8,
            bgcolor=BG_INPUT,
            padding=15,
        )


# ==========================================
# ENTRADA
# ==========================================

def main(page: ft.Page):
    configurar_logs()
    threading.Thread(target=iniciar_historico, daemon=True).start()  # drena a fila de sessões anteriores
    page.title = TITULO_APP
    page.window.width = 1450
    page.window.height = 900
    page.theme_mode = ft.ThemeMode.DARK
    page.theme = ft.Theme(color_scheme_seed=C.TEAL_600)
    page.bgcolor = BG_MAIN
    page.padding = 0
    GargaApp(page).iniciar()


def executar():
    """Ponto de entrada do módulo (usado pelo launcher e pelo app unificado)."""
    ft.app(target=main)


if __name__ == "__main__":
    executar()
