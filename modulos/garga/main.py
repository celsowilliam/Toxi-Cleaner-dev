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
from types import SimpleNamespace

import flet as ft

from .core import (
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
    get_planilha_enviado,
    GargaWorker,
    configurar_logs,
    extrair_id_limpo,
    get_local_score,
    load_history,
    load_local_prefs,
    parse_data_hw,
    save_history,
    save_local_prefs,
    sincronizar_dados_nuvem_para_local,
)
from .alertas import ALERTAS, ROTULOS_OBSERVACAO
from .nucleo import iniciar_historico, registrar_historico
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
)

log = logging.getLogger("garga.ui")

TITULO_APP = "🛡️ Garga Intel - Enterprise Edition (HARDWARE CLUSTERING)"
TXT_BTN_SCAN = "Iniciar"
TXT_BTN_SCAN_OCUPADO = "Varrendo..."
TXT_BTN_LOGIN = "⚠ RESOLVER LOGIN"
TXT_BTN_BANIR = {
    MODO_SMURF: "EXECUTAR BANIMENTO",
    MODO_SMURF_SEM_PUNICAO: "EXECUTAR BAN (SEM PUNIR A PRINCIPAL)",
    MODO_INVERSAO: "EXECUTAR INVERSÃO",
    MODO_COMPARTILHAMENTO: "PUNIR POR COMPARTILHAMENTO",
    MODO_TOXICIDADE: "EXECUTAR PUNIÇÕES DE TOXICIDADE",
    MODO_ALERTA: "ENVIAR ALERTAS",
}
FILTRO_WINDOWS = "Matches: Apenas Windows"
FILTRO_TODOS = "Matches: Todos HWIDs"
PLANILHAS = ["Celso", "Caue", "Bob", "Gui", "Johansson", "Kauê", "Guh"]

OPCOES_NIVEL_TOX = [ft.dropdown.Option(key=NIVEL_BAN, text="Ban permanente")] + [
    ft.dropdown.Option(key=v, text=t) for v, t in NIVEIS_PUNICAO
]

LIMITE_LAN = 5          # contas com o mesmo hardware a partir das quais é considerado LAN house
DIAS_REVENDA = 180      # diferença mínima entre datas de Windows para considerar revenda
DATA_SEM_REGISTRO = datetime(2099, 12, 31)
CORES_MATCH = [C.BLUE_400, C.RED_400, C.GREEN_400, C.PURPLE_400, C.CYAN_400]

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


def formatar_data_hw(dt):
    return dt.strftime("%d/%m/%y") if dt else ""


def parse_criado_em(jogador):
    criado = jogador.get("criado_em", "-")
    if not criado or criado == "-":
        return None
    try:
        return datetime.strptime(criado[:10], "%d/%m/%Y")
    except ValueError:
        return None


def data_do_hardware(jogador, tipo, valor):
    """Data em que o hardware foi visto. Para Windows, cai para a data de criação da conta."""
    dt = parse_data_hw(jogador.get("hw_dates", {}).get(valor))
    if dt is None and tipo == "WINDOWS":
        dt = parse_criado_em(jogador)
    return dt


def normalizar_nick(nick):
    if not nick or nick == "-":
        return ""
    nick = nick.lower()
    for antigo, novo in {"$": "s", "@": "a", "0": "o", "1": "i", "3": "e", "4": "a", "5": "s", "7": "t"}.items():
        nick = nick.replace(antigo, novo)
    return re.sub(r"[^a-z]", "", nick)


def nomes_similares(a, b):
    ca, cb = normalizar_nick(a), normalizar_nick(b)
    if len(ca) < 4 or len(cb) < 4:
        return False
    return ca in cb or cb in ca


def partidas_recentes(linhas, hoje):
    """Soma as partidas dos últimos 4 meses a partir das linhas 'MM/AAAA - N'."""
    total = 0
    for linha in linhas:
        m = re.search(r"(\d{2})/(\d{4})\s*-\s*(\d+)", linha)
        if m:
            mes, ano, qtd = int(m.group(1)), int(m.group(2)), int(m.group(3))
            diff = (hoje.year - ano) * 12 + (hoje.month - mes)
            if 0 <= diff <= 4:
                total += qtd
    return total


def calcular_score(jogador, hoje):
    detalhes = {
        "verificado": 10000 if jogador.get("verificado") else 0,
        "assinatura": 20000 if jogador.get("assinante_tipo", "Não") != "Não" else 0,
        "horas_cs": 0,
        "partidas_4m": partidas_recentes(jogador.get("partidas_lista", []), hoje),
    }
    try:
        detalhes["horas_cs"] = int(so_digitos(str(jogador.get("horas_cs", "0")))) // 10
    except ValueError:
        pass
    detalhes["total"] = sum(detalhes.values())
    return detalhes


# ==========================================
# ANÁLISE DE HARDWARE (funções puras sobre os resultados)
# ==========================================

def contar_hardware(resultados):
    """(tipo, valor) -> quantidade de contas que possuem esse hardware."""
    freq = {}
    for p in resultados:
        for tipo, valores in p.get("hw", {}).items():
            for val in set(valores):
                freq[(tipo, val)] = freq.get((tipo, val), 0) + 1
    return freq


def agrupar_hardware_fisico(resultados):
    """UUID/RAM -> contas que o compartilham (cada conta aparece uma vez)."""
    clusters = {}
    for p in resultados:
        for tipo in ("SYSTEM UUID", "RAM"):
            for val in p.get("hw", {}).get(tipo, []):
                contas = clusters.setdefault(val, [])
                if all(c["gc_id"] != p["gc_id"] for c in contas):
                    contas.append(p)
    return clusters


def windows_principais(resultados, freq, hoje):
    """Para cada Windows compartilhado, a conta principal: maior score; desempate pela mais antiga."""
    principais = {}
    for (tipo, w_val), n in freq.items():
        if tipo != "WINDOWS" or n <= 1:
            continue
        melhor, melhor_chave = None, None
        for p in resultados:
            if w_val not in p.get("hw", {}).get("WINDOWS", []):
                continue
            score = calcular_score(p, hoje)
            p["score_details"] = score
            dt = data_do_hardware(p, "WINDOWS", w_val) or DATA_SEM_REGISTRO
            chave = (score["total"], -dt.timestamp())
            if melhor_chave is None or chave > melhor_chave:
                melhor, melhor_chave = p, chave
        if melhor:
            principais[w_val] = melhor["gc_id"]
    return principais


def mais_antiga_por_windows(resultados):
    antigas = {}
    for p in resultados:
        for w in p.get("hw", {}).get("WINDOWS", []):
            dt = data_do_hardware(p, "WINDOWS", w)
            if dt and (w not in antigas or dt < antigas[w]):
                antigas[w] = dt
    return antigas


def matches_globais(freq, apenas_windows):
    """Hardware compartilhado por mais de uma conta, Windows primeiro."""
    lista = [k for k, n in freq.items() if n > 1 and (not apenas_windows or k[0] == "WINDOWS")]
    return sorted(lista, key=lambda k: (0 if k[0] == "WINDOWS" else 1, k[1]))


def atribuir_assinaturas(resultados, matches):
    """Marca cada conta com a assinatura dos matches que possui e ordena pelo resultado."""
    for p in resultados:
        idxs = [str(i) for i, (tipo, val) in enumerate(matches) if val in p.get("hw", {}).get(tipo, [])]
        p["_sig"] = "_".join(idxs) if idxs else "Z_NoMatch"
    resultados.sort(key=lambda p: p["_sig"])


def cores_clusters(resultados):
    cores, i = {}, 0
    for p in resultados:
        sig = p["_sig"]
        if sig != "Z_NoMatch" and sig not in cores:
            cores[sig] = CORES_MATCH[i % len(CORES_MATCH)]
            i += 1
    return cores


def pc_formatado(p, clusters):
    """Conta cujo PC físico (UUID) já foi usado por outras contas com Windows diferentes."""
    for uuid in p.get("hw", {}).get("SYSTEM UUID", []):
        contas = clusters.get(uuid, [])
        if len(contas) > 1:
            wins = {w for c in contas for w in c.get("hw", {}).get("WINDOWS", [])}
            if len(wins) > 1:
                return True
    return False


def nick_similar(p, ctx):
    for tipo, val in ctx.matches:
        if tipo != "WINDOWS" or val not in p.get("hw", {}).get("WINDOWS", []):
            continue
        principal_id = ctx.principais.get(val)
        if not principal_id or principal_id == p["gc_id"]:
            continue
        principal = ctx.por_gc.get(principal_id)
        if principal and any(
            nomes_similares(a, b)
            for a in (p.get("nick"), p.get("nome"))
            for b in (principal.get("nick"), principal.get("nome"))
        ):
            return True
    return False


def revendido(p, val, dt, ctx):
    """Windows antigo na conta principal e titular/e-mail diferentes: indica revenda."""
    if not dt or val not in ctx.antigas:
        return False
    if (dt - ctx.antigas[val]).days <= DIAS_REVENDA:
        return False
    principal = ctx.por_gc.get(ctx.principais.get(val))
    if not principal:
        return False
    return (p.get("email") != principal.get("email")
            and p.get("titular_pagamento", "-") != principal.get("titular_pagamento", "-"))


# ==========================================
# COMPONENTES DE INTERFACE
# ==========================================

def _tag(texto, bg, fg, padding=4):
    return ft.Container(ft.Text(texto, size=8, weight="bold", color=fg), bgcolor=bg, border_radius=4, padding=padding)


def _linha(icone, texto, cor):
    return ft.Row([ft.Icon(icone, size=14, color=cor), ft.Text(texto, size=11, weight="bold", color=cor)], spacing=6)


def _badge(texto, icone, bg, fg):
    return ft.Container(
        content=ft.Row([ft.Icon(icone, size=11, color=fg), ft.Text(texto, size=10, weight="bold", color=fg)], spacing=3),
        bgcolor=bg,
        border_radius=4,
        padding=5,
    )


def _chip(p, tipo, val, ctx, ja_exibiu_principal):
    """Chip de um hardware compartilhado. Devolve (controle, se a principal já foi exibida)."""
    dt = data_do_hardware(p, tipo, val)
    tipo_abrev = "WIN" if tipo == "WINDOWS" else "UUID" if "UUID" in tipo else tipo
    val_exib = val[:12] + "..." if len(val) > 12 else val
    sufixo = f" • {formatar_data_hw(dt)}" if dt else ""
    texto_hw = f"{tipo_abrev}: {val_exib}{sufixo}"
    cor = ctx.cores_match.get((tipo, val), C.WHITE)

    hostname = "".join(p.get("hw", {}).get("HOSTNAME", [])).upper()
    e_lan = (ctx.freq.get((tipo, val), 0) >= LIMITE_LAN
             or "PC1" in hostname or "LAN" in hostname or "ARENA" in hostname
             or re.search(r"PC-\d+", hostname) is not None)
    e_principal = tipo == "WINDOWS" and ctx.principais.get(val) == p["gc_id"]
    e_revenda = tipo == "WINDOWS" and not e_lan and revendido(p, val, dt, ctx)

    ja = ja_exibiu_principal
    if e_principal:
        if not ja:
            info = ft.IconButton(
                icon=ft.Icons.INFO_OUTLINE, icon_color=C.AMBER_400, icon_size=14,
                width=20, height=20, padding=0,
                on_click=lambda e, pl=p, w=val: ctx.abrir_auditoria(e, pl, w),
            )
            direita = ft.Row([ft.Text("👑 PRINCIPAL", size=9, weight="bold", color=C.AMBER_400), info], spacing=2)
            ja = True
        else:
            direita = ft.Container(content=ft.Text("👑", size=12, color=C.AMBER_400), padding=4)
        esquerda = _linha(ft.Icons.SECURITY, texto_hw, C.AMBER_400)
        bg = C.with_opacity(0.05, C.AMBER)
    elif tipo == "WINDOWS":
        if e_lan:
            icone, direita = ft.Icons.PUBLIC, _tag("🌐 LAN HOUSE", C.BLUE_900, C.WHITE)
        elif e_revenda:
            icone, direita = ft.Icons.RECYCLING, _tag("♻️ REVENDIDO", C.GREEN_900, C.WHITE)
        else:
            icone = ft.Icons.LINK
            direita = _tag("POSSÍVEL VÍNCULO", C.with_opacity(0.1, C.WHITE), C.WHITE54, padding=5)
        esquerda = _linha(icone, texto_hw, cor)
        bg = C.with_opacity(0.1, cor)
    else:
        if e_lan:
            icone, direita = ft.Icons.PUBLIC, _tag("🌐 LAN HOUSE", C.BLUE_900, C.WHITE)
        else:
            icone, direita = ft.Icons.MEMORY, _tag("🤝 COMPART.", C.with_opacity(0.3, cor), C.WHITE)
        esquerda = _linha(icone, texto_hw, cor)
        bg = C.with_opacity(0.1, cor)

    chip = ft.Container(
        content=ft.Row([esquerda, direita], alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
        height=34,
        padding=10,
        bgcolor=bg,
        border_radius=6,
        margin=5,
    )
    return chip, ja


def _badges(p, e_pc, nick_sim):
    badges = []
    if p.get("verificado"):
        badges.append(_badge("Verificado", ft.Icons.VERIFIED, C.BLUE_700, C.WHITE))
    assinatura = p.get("assinante_tipo", "Não")
    if assinatura != "Não":
        badges.append(_badge(assinatura, ft.Icons.STAR, C.AMBER_400, C.BLACK87))
    if e_pc:
        badges.append(_badge("PC Formatado", ft.Icons.RESTART_ALT, C.DEEP_ORANGE_800, C.WHITE))
    if nick_sim:
        badges.append(_badge("Nick Similar", ft.Icons.FINGERPRINT, C.PURPLE_600, C.WHITE))
    return badges


def _montar_card(p, ctx, e_pc, nick_sim):
    is_ban = p.get("banido", False)
    nick_raw = p["steam_id"] if p.get("nick", "-") == "-" else p["nick"]
    nick_exib = nick_raw[:18] + "..." if len(nick_raw) > 18 else nick_raw
    cor_status = C.RED_500 if is_ban else C.TEAL_400
    url = f"https://gamersclub.com.br/player/{p['gc_id']}" if p["gc_id"] != "Não encontrado" else None

    nome_link = ft.Container(
        content=ft.Text(
            nick_exib, size=18, weight="w900",
            color=C.BLUE_400 if url else C.WHITE,
            style=ft.TextStyle(decoration=ft.TextDecoration.UNDERLINE) if url else None,
        ),
        on_click=(lambda e, u=url: e.page.launch_url(u)) if url else None,
        tooltip="Abrir Perfil GC" if url else None,
    )
    header = ft.Row(
        [nome_link, ft.Row([
            ft.Container(bgcolor=cor_status, width=8, height=8, border_radius=4),
            ft.Text("Banido" if is_ban else "Ativo", size=12, weight="bold", color=cor_status),
        ], spacing=4)],
        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
    )

    badges = _badges(p, e_pc, nick_sim)
    badges_row = ft.Container(content=ft.Row(badges or [ft.Container(height=21)], spacing=5), height=25, margin=2)
    meta = ft.Column([
        ft.Text(p.get("nome", "-"), size=12, color=C.WHITE70),
        badges_row,
        ft.Text(f"Email: {p.get('email', '-')}", size=11, color=C.WHITE54),
        ft.Text(f"Titular PGTO: {p.get('titular_pagamento', '-')}", size=11, color=C.WHITE54),
        ft.Text(f"Desde: {p.get('criado_em', '-')}  •  Hrs CS: {p.get('horas_cs', '-')}", size=11, color=C.WHITE54),
    ], spacing=2)

    partidas = p.get("partidas_formatadas", "-")
    caixa_partidas = ft.Container(
        content=ft.Column([
            ft.Text("Partidas Recentes", size=10, weight="bold", color=C.WHITE38),
            ft.Text(partidas, size=11, color=C.TEAL_300 if "Apenas" not in partidas else C.ORANGE_300),
        ], spacing=2),
        padding=5,
        border=ft.border.only(left=ft.border.BorderSide(3, C.WHITE10)),
        margin=5,
    )
    topo = ft.Container(
        content=ft.Column([
            header,
            ft.Divider(height=10, color="transparent"),
            meta,
            ft.Divider(height=5, color="transparent"),
            caixa_partidas,
        ], spacing=0),
        height=250,
        alignment=ft.alignment.top_left,
    )

    controles_hw, ja_exibiu = [], False
    for tipo, val in ctx.matches:
        if val in p.get("hw", {}).get(tipo, []):
            chip, ja_exibiu = _chip(p, tipo, val, ctx, ja_exibiu)
            controles_hw.append(chip)
        else:
            controles_hw.append(ft.Container(height=34, margin=5))
    secao_hw = ft.Column(controles_hw, spacing=0)

    ocultos = []
    for tipo, valores in p.get("hw", {}).items():
        for val in valores:
            if (tipo, val) in ctx.matches:
                continue
            dt = parse_data_hw(p.get("hw_dates", {}).get(val))
            sufixo = f" ({formatar_data_hw(dt)})" if dt else ""
            ocultos.append(ft.Text(f"{tipo}: {val[:15]}...{sufixo}", size=10, color=C.WHITE38))
    if ocultos:
        secao_hw.controls.append(ft.ExpansionTile(
            title=ft.Text(f"👀 Ver {len(ocultos)} Secundários Ocultos", size=11, color=C.WHITE38),
            controls=[ft.Container(content=ft.Column(ocultos, spacing=2), padding=10)],
            collapsed_text_color=C.WHITE38,
            text_color=C.WHITE54,
            icon_color=C.WHITE38,
            tile_padding=0,
        ))

    cor_borda = ctx.cores_cluster.get(p["_sig"], C.WHITE10) if p["_sig"] != "Z_NoMatch" else C.WHITE10
    return ft.Container(
        content=ft.Column([topo, ft.Divider(height=10, color=C.WHITE10), secao_hw], spacing=0),
        bgcolor=BG_CARD,
        border_radius=12,
        padding=20,
        width=330,
        border=ft.border.all(1, C.RED_900 if is_ban else cor_borda),
    )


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
        self._alertas_feitos = []

        self._handlers = {
            "resultado": self._ev_resultado,
            "progresso": self._ev_progresso,
            "progresso_extra": self._ev_progresso_extra,
            "fim": self._ev_fim_varredura,
            "progresso_ban": self._ev_progresso_ban,
            "fim_ban": self._ev_fim_ban,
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
        }
        self._construir_controles()

    # ==========================================
    # CONSTRUÇÃO DOS CONTROLES
    # ==========================================

    def _construir_controles(self):
        # --- Scanner ---
        self.txt_ids = ft.TextField(**INPUT_STYLE_MULTI, min_lines=4, max_lines=6)
        self.txt_limite = ft.TextField(
            value="5", width=60, bgcolor=BG_INPUT, border_color="transparent", border_radius=8,
            focused_border_color=COLOR_TEAL, content_padding=10,
        )
        self.btn_iniciar = ft.ElevatedButton(
            TXT_BTN_SCAN, icon=ft.Icons.PLAY_ARROW_ROUNDED, style=BTN_INICIAR, height=48,
            tooltip="Inicia a varredura dos IDs informados", on_click=self._iniciar_varredura,
        )
        self.lbl_status = ft.Text("Ocioso.", color=C.TEAL_400, size=12)
        self.barra_scan = ft.ProgressBar(value=0, color=C.TEAL_500, bgcolor=BG_INPUT)
        self.matrix = ft.Row(wrap=True, spacing=20, vertical_alignment=ft.CrossAxisAlignment.START)
        self.chk_invisivel = ft.Switch(label="Modo Fantasma", value=True, active_color=C.TEAL_500)

        # --- Enforcement: escolha do modo e campos comuns ---
        self.cb_modo = ft.Dropdown(
            options=[ft.dropdown.Option(m) for m in (MODO_SMURF, MODO_SMURF_SEM_PUNICAO, MODO_COMPARTILHAMENTO, MODO_INVERSAO, MODO_TOXICIDADE, MODO_ALERTA)],
            value=MODO_SMURF, width=250, **DROPDOWN_STYLE,
        )
        self.cb_modo.on_change = self._on_mudar_modo
        self.btn_banir = ft.ElevatedButton(TXT_BTN_BANIR[MODO_SMURF], style=BTN_DANGER, on_click=self._on_banir)
        self.lbl_status_ban = ft.Text("Aguardando comandos...", color=C.WHITE54, size=12)
        self.barra_ban = ft.ProgressBar(value=0, color=C.RED_700, bgcolor=BG_INPUT)
        self.painel_execucao = ft.Column(spacing=4)
        self.chk_main_inativa = ft.Checkbox(label="Principal Inativa > 1 mês", value=False, fill_color=COLOR_WARN)
        self.txt_admin_id = ft.TextField(value=self.prefs.get("admin_id", ""), **INPUT_STYLE)
        self.txt_admin_id.on_blur = self._sincronizar_placar
        self.txt_admin_id.on_submit = self._sincronizar_placar
        self.txt_prova = ft.TextField(hint_text="Cole o link da prova", **INPUT_STYLE)
        # Só a Toxicidade tem link de prova; Smurf, Inversão, Compartilhamento e Alerta não usam
        self.bloco_prova = ft.Column(
            [_rotulo("LINK DA PROVA"), self.txt_prova, ft.Container(height=10)],
            spacing=10, visible=False,
        )
        self.cb_nivel = ft.Dropdown(
            options=[ft.dropdown.Option(key=v, text=t) for v, t in NIVEIS_PUNICAO],
            value=NIVEL_PADRAO, **DROPDOWN_STYLE,
        )
        self.col_nivel = ft.Column([_rotulo("NÍVEL DA PUNIÇÃO"), self.cb_nivel], expand=True)
        self.col_admin = ft.Column([_rotulo("SEU ID DE ADMIN"), self.txt_admin_id], expand=True)

        # --- Smurf: principal + smurfs ---
        self.txt_main_id = ft.TextField(**INPUT_STYLE)
        self.txt_obs_pri = ft.TextField(hint_text="Observação da Principal (Opcional)...", **INPUT_STYLE_OBS)
        self.box_obs_pri = ft.Container(content=self.txt_obs_pri, height=0, opacity=0, animate_size=250,
                                        clip_behavior=ft.ClipBehavior.HARD_EDGE)
        self.revela_pri = RevelarObs(self.page, self.txt_main_id, self.txt_obs_pri, self.box_obs_pri)

        self.txt_main_id.on_change = self._on_mudar_acao_principal

        self.txt_smurfs = ft.TextField(**INPUT_STYLE_MULTI, min_lines=3, max_lines=4)
        self.txt_obs_smu = ft.TextField(hint_text="Observação das Smurfs (Opcional)...", **INPUT_STYLE_OBS)
        self.box_obs_smu = ft.Container(content=self.txt_obs_smu, height=0, opacity=0, animate_size=250,
                                        clip_behavior=ft.ClipBehavior.HARD_EDGE)
        self.revela_smu = RevelarObs(self.page, self.txt_smurfs, self.txt_obs_smu, self.box_obs_smu)

        self.lbl_principal = ft.Text("ID / URL GC (PRINCIPAL - será punida)", weight=ft.FontWeight.BOLD, size=11, color=C.WHITE54)
        self.bloco_pri = ft.Container(
            content=ft.Column([
                ft.Row([
                    self.lbl_principal,
                    ft.Icon(ft.Icons.EDIT_NOTE, size=14, color=C.WHITE24),
                ], spacing=5),
                self.revela_pri.linha(56),
                self.box_obs_pri,
            ], spacing=5),
            padding=15,
        )
        self.bloco_smu = ft.Container(
            content=ft.Column([
                ft.Row([
                    ft.Text("IDs / URLs GC (SECUNDÁRIAS / SMURFS - Uma por linha)", weight=ft.FontWeight.BOLD, size=11, color=C.WHITE54),
                    ft.Icon(ft.Icons.EDIT_NOTE, size=14, color=C.WHITE24),
                ], spacing=5),
                self.revela_smu.linha(96),
                self.box_obs_smu,
            ], spacing=5),
            padding=5,
        )
        self.frame_smurf = ft.Column([self.bloco_pri, self.bloco_smu], visible=True)

        # --- Inversão: troca de punições entre duas contas ---
        self.txt_inv_atual = ft.TextField(hint_text="ID ou URL da conta com punição atual", **INPUT_STYLE)
        self.txt_inv_nova = ft.TextField(hint_text="ID ou URL da conta que vira smurf", **INPUT_STYLE)
        self.txt_nota_inv = ft.TextField(hint_text="Anotação: o que o jogador pediu", **INPUT_STYLE_OBS)
        self.frame_inv = ft.Column([
            _rotulo("CONTA COM PUNIÇÃO ATUAL (VIRA PRINCIPAL)"), self.txt_inv_atual,
            ft.Container(height=6),
            _rotulo("CONTA QUE VIRA SMURF (PERMABAN)"), self.txt_inv_nova,
            ft.Container(height=6),
            _rotulo("ANOTAÇÃO"), self.txt_nota_inv,
        ], visible=False)

        # --- Compartilhamento ---
        self.txt_comp_ids = ft.TextField(**INPUT_STYLE_MULTI, min_lines=5, max_lines=6)
        self.txt_obs_comp = ft.TextField(hint_text="Observação do Compartilhamento (Opcional)...", **INPUT_STYLE_OBS)
        self.box_obs_comp = ft.Container(content=self.txt_obs_comp, height=0, opacity=0, animate_size=250,
                                         clip_behavior=ft.ClipBehavior.HARD_EDGE)
        self.revela_comp = RevelarObs(self.page, self.txt_comp_ids, self.txt_obs_comp, self.box_obs_comp)
        self.bloco_comp = ft.Container(
            content=ft.Column([
                ft.Row([
                    ft.Text("IDs / URLs GC (COMPARTILHAMENTO)", weight=ft.FontWeight.BOLD, size=11, color=C.WHITE54),
                    ft.Icon(ft.Icons.EDIT_NOTE, size=14, color=C.WHITE24),
                ], spacing=5),
                self.revela_comp.linha(140),
                self.box_obs_comp,
            ], spacing=5),
            padding=5,
        )
        self.frame_comp = ft.Column([self.bloco_comp], visible=False)

        # --- Toxicidade: reportante, partida, motivo e jogadores com nível ---
        self.txt_reportante = ft.TextField(hint_text="ID ou URL do reportante", **INPUT_STYLE)
        self.txt_partida = ft.TextField(hint_text="ID ou URL da partida", **INPUT_STYLE)
        self.dd_motivo = ft.Dropdown(
            options=[ft.dropdown.Option(key=k, text=t) for k, t in MOTIVOS_PUNICAO],
            hint_text="Selecione o motivo", **DROPDOWN_STYLE,
        )
        self.txt_descricao = ft.TextField(hint_text="O que ele disse ou fez na partida", **INPUT_STYLE_OBS)
        self.lista_tox = ft.Column(spacing=8)
        self.frame_tox = ft.Column([
            _rotulo("REPORTANTE"), self.txt_reportante,
            ft.Container(height=6),
            _rotulo("PARTIDA"), self.txt_partida,
            ft.Container(height=6),
            _rotulo("MOTIVO DA PUNIÇÃO"), self.dd_motivo,
            ft.Container(height=6),
            _rotulo("DESCRIÇÃO"), self.txt_descricao,
            ft.Container(height=10),
        ], visible=False)

        # --- Alerta: tipo de alerta + descrição; os jogadores usam o mesmo bloco da toxicidade ---
        self.dd_alerta = ft.Dropdown(
            options=[ft.dropdown.Option(key=a["chave"], text=a["nome"]) for a in ALERTAS],
            hint_text="Selecione o tipo de alerta", **DROPDOWN_STYLE,
        )
        self.txt_alerta_ids = ft.TextField(
            **INPUT_STYLE_MULTI, min_lines=4, max_lines=8,
            hint_text="Um ID ou URL por linha. Todos recebem o mesmo alerta",
        )
        self.frame_alerta = ft.Column([
            _rotulo("TIPO DE ALERTA (MENSAGEM ENVIADA AO JOGADOR)"), self.dd_alerta,
            ft.Container(height=6),
            _rotulo("JOGADORES (UM POR LINHA)"), self.txt_alerta_ids,
        ], visible=False)

        # --- Jogadores e nível: compartilhado por Toxicidade e Alerta ---
        self.bloco_jogadores = ft.Column([
            _rotulo("JOGADORES E NÍVEL (OBRIGATÓRIO PARA CADA UM)"),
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
        txt = ft.TextField(value=id_inicial, hint_text="ID ou URL", expand=True, **INPUT_STYLE)
        # O nível só aparece nos modos que punem por jogador (Toxicidade); ver _on_mudar_modo
        dd = ft.Dropdown(options=OPCOES_NIVEL_TOX, hint_text="Nível", width=170, visible=False, **DROPDOWN_STYLE)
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
        cabecalho = ft.Column([
            ft.Text("Matrix de Investigação", weight=ft.FontWeight.BOLD, size=16),
            ft.Text("Introduza IDs ou URLs para desencadear a extração profunda de OSINT.", size=12, color=C.WHITE54),
            ft.Container(height=5),
            self.txt_ids,
            ft.Row([
                ft.Row([
                    ft.Text("Limite:"), self.txt_limite,
                ]),
                self.btn_iniciar,
            ], alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
            ft.Container(height=10),
            ft.Row([ft.Text("STATUS:", size=10, weight=ft.FontWeight.BOLD, color=C.WHITE54), self.lbl_status],
                   alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
            self.barra_scan,
        ])
        return ft.Container(
            content=ft.Column([
                ft.Container(content=cabecalho, bgcolor=BG_PANEL, padding=30, border_radius=12,
                             border=ft.border.all(1, BORDER_COLOR)),
                ft.Container(height=10),
                self.matrix,
            ], scroll=ft.ScrollMode.ADAPTIVE),
            padding=25,
        )

    def _painel_nuvem(self):
        return ft.Container(
            content=ft.Column([
                ft.Row([
                    ft.Text("RESULTADOS", weight=ft.FontWeight.BOLD, size=12, color=C.WHITE54),
                    ft.IconButton(ft.Icons.REFRESH, on_click=self._sincronizar_placar, icon_color=C.WHITE54),
                ], alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
                ft.Container(height=10),
                ft.Column([self.lbl_smurfs, ft.Text("SMURFS BANIDAS", size=11, weight=ft.FontWeight.BOLD, color=C.WHITE54)],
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
                ft.Tab(text="📊 Nuvem", content=self._painel_nuvem()),
                ft.Tab(text="📜 Sessão", content=ft.Container(content=self.lista_sessao, padding=15)),
                ft.Tab(text="🗂️ Links", content=ft.Container(content=self.lista_links, padding=15)),
            ]), expand=cheio,
        )
        tabs_tox = ft.Container(
            content=ft.Tabs(selected_index=0, expand=cheio, tabs=[
                ft.Tab(text="📊 Resumo", content=self._painel_tox_resumo()),
                ft.Tab(text="📜 Sessão", content=ft.Container(content=self.lista_sessao_tox, padding=15)),
                ft.Tab(text="🗂️ Links", content=ft.Container(content=self.lista_links_tox, padding=15)),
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
            content=ft.Column([
                ft.Text("AUTOMAÇÃO DE PUNIÇÕES", weight=ft.FontWeight.BOLD, size=16),
                ft.Container(height=5),
                self.cb_modo,
                ft.Container(height=10),
                self.frame_smurf,
                self.frame_inv,
                self.frame_comp,
                self.frame_tox,
                self.frame_alerta,
                ft.Container(height=10),
                self.bloco_jogadores,
                ft.Container(height=10),
                self.bloco_prova,
                ft.Row([self.col_admin, ft.Container(width=20), self.col_nivel]),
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
            ], scroll=ft.ScrollMode.ADAPTIVE),
            bgcolor=BG_PANEL, padding=35, border_radius=12,
            border=ft.border.all(1, BORDER_COLOR), expand=True,
        )
        if not com_painel:
            return ft.Container(content=ft.Row([esquerda]), padding=25)
        direita = self._painel_lateral(350)
        return ft.Container(content=ft.Row([esquerda, ft.Container(width=15), direita]), padding=25)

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
        return ft.Container(content=self._painel_lateral(None), padding=25, expand=True)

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
        self.lbl_status.value = "Análise concluída."
        self.barra_scan.value = 1
        self._toast("Busca finalizada!", "info")

    def _ev_progresso_ban(self, msg, atual, total):
        self.lbl_status_ban.value = msg
        self.barra_ban.value = atual / total if total > 0 else 0

    def _ev_alvo(self, id_, estado, detalhe=""):
        self.status_alvos[id_] = (estado, detalhe)
        self._renderizar_execucao()

    def _ev_fim_ban(self, smurfs, principais, main_id, executadas):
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
        self.page.open(ft.SnackBar(
            content=ft.Text(f"{icone} {mensagem}", weight=ft.FontWeight.BOLD, color=C.WHITE),
            bgcolor=cor,
        ))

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
            self.lbl_principal.value = ("ID / URL GC (PRINCIPAL - só recebe observação)" if modo == MODO_SMURF_SEM_PUNICAO
                                        else "ID / URL GC (PRINCIPAL - será punida)")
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
        self.resultados.clear()
        self.matrix.controls.clear()
        self.page.update()

        self._varredura = GargaWorker(
            ids, self.fila, self.evento_login,
            True, limite, self.chk_invisivel.value,  # análise cross-account (HWID) sempre ativa
        )
        self._varredura.start()

    def _renderizar_resultados(self):
        self.matrix.controls.clear()
        if not self.resultados:
            return

        apenas_win = True  # padrão do antigo filtro "Exibir": Matches apenas Windows (o filtro foi removido)
        hoje = datetime.now()
        freq = contar_hardware(self.resultados)
        clusters = agrupar_hardware_fisico(self.resultados)
        principais = windows_principais(self.resultados, freq, hoje)
        matches = matches_globais(freq, apenas_win)
        atribuir_assinaturas(self.resultados, matches)

        por_gc = {}
        for p in self.resultados:
            por_gc.setdefault(p["gc_id"], p)

        ctx = SimpleNamespace(
            freq=freq,
            clusters=clusters,
            principais=principais,
            antigas=mais_antiga_por_windows(self.resultados),
            matches=matches,
            cores_match={m: CORES_MATCH[i % len(CORES_MATCH)] for i, m in enumerate(matches)},
            cores_cluster=cores_clusters(self.resultados),
            por_gc=por_gc,
            abrir_auditoria=self._abrir_auditoria,
        )
        for p in self.resultados:
            e_pc = pc_formatado(p, clusters)
            nick_sim = nick_similar(p, ctx)
            self.matrix.controls.append(_montar_card(p, ctx, e_pc, nick_sim))

    def _abrir_auditoria(self, e, jogador, w_val):
        d = jogador.get("score_details", {})
        linhas = [
            ("✅ Selo Verificado", d.get("verificado", 0)),
            ("⭐ Assinatura", d.get("assinatura", 0)),
            ("⏱️ Horas CS", d.get("horas_cs", 0)),
            ("⚔️ Partidas (4m)", d.get("partidas_4m", 0)),
        ]
        dlg = ft.AlertDialog(
            title=ft.Text("📊 Auditoria do Algoritmo GC", size=16, weight=ft.FontWeight.BOLD),
            content=ft.Column([
                ft.Text(f"Hardware Âncora: {w_val[:15]}...", size=12, color=C.WHITE54),
                ft.Divider(height=1),
                *[ft.Text(f"{nome}: +{pts} pts", size=12) for nome, pts in linhas],
                ft.Divider(height=1),
                ft.Text(f"🏆 PONTUAÇÃO TOTAL: {d.get('total', 0)} pts", size=14,
                        weight=ft.FontWeight.BOLD, color=C.AMBER_400),
                ft.Text("Desempate por antiguidade no PC (Cronologia).", size=10, color=C.WHITE38),
            ], tight=True),
            actions=[ft.TextButton("Fechar", on_click=lambda _: self.page.close(dlg))],
        )
        self.page.open(dlg)

    # ==========================================
    # ENFORCEMENT: LEITURA E VALIDAÇÃO POR MODO
    # ==========================================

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
            self._toast("Conta com punição atual inválida!", "error")
            return None
        novas = self._ler_ids(self.txt_inv_nova.value)
        if novas is None:
            return None
        if not novas:
            self._toast("Informe a conta que vira smurf!", "error")
            return None
        if atual in novas:
            self._toast("As duas contas precisam ser diferentes.", "error")
            return None

        base.update(main_id=atual, smurfs_ids=novas, obs_principal=self.txt_nota_inv.value or "")
        resumo = [
            f"{atual}: desbanir e receber cartão {self._rotulo_nivel(self.cb_nivel.value)} como principal",
            "Vira smurf (permaban automático):",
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
        partida = extrair_numero_final(self.txt_partida.value)
        if not partida:
            self._toast("Partida inválida!", "error")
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
                "partida_txt": self.txt_partida.value.strip(),
                "reportante_id": reportante,
                "reportante_txt": self.txt_reportante.value.strip(),
            },
        )
        resumo = [
            f"Reportante: {reportante}",
            f"Partida: {partida}",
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

    def _config_alerta(self, base):
        """Alerta: envia a mensagem padrão a cada jogador. Não exige nível nem motivo."""
        alerta = next((a for a in ALERTAS if a["chave"] == self.dd_alerta.value), None)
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
            f"Mensagem: {alerta['nome']}",
            f"Assunto: {alerta['assunto']}",
            "Jogadores que receberão a mensagem:",
            *[f"  • {a}" for a in alvos],
        ]
        return base, resumo

    def _on_banir(self, e=None):
        resultado = self._ler_config_banimento()
        if resultado is not None:
            cfg, resumo = resultado
            self._confirmar_execucao(cfg, resumo)

    def _confirmar_execucao(self, cfg, resumo):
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
            self.page.close(dlg)
            self._iniciar_enforcement(cfg)

        ciente.on_change = ao_marcar
        btn_ok.on_click = executar

        dlg = ft.AlertDialog(
            modal=True,
            title=ft.Text(f"Confirmar: {cfg['modo']}", weight=ft.FontWeight.BOLD),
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

    def _iniciar_enforcement(self, cfg):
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
        )
        self._enforcer.start()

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
        if ja_enviado is not None and calcular_delta_planilha(total, ja_enviado) == 0:
            self._toast(f"Nada novo para enviar: a planilha já recebeu os {ja_enviado} bans de hoje.", "warning")
            return
        self.btn_planilha.text = "Enviando..."
        self.btn_planilha.disabled = True
        self.page.update()
        GargaSheetAPIWorker(self.cb_planilha.value, total, self.fila, admin_id=admin, ja_enviado=ja_enviado).start()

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
