"""Tela "Histórico" da equipe: quem baniu quem, quem deu cartão em quem, e o que ficou só como observação.

Lê o histórico COMPARTILHADO da nuvem (todos os membros veem o mesmo), gravado pelo motor a cada passo (Garga e
Análise). Cada registro vira um cartão: quando, quem fez, o que foi feito, em quem e com quem se liga (principal <->
secundárias, report, partida, reportante, motivo, prova). `descrever` é pura (sem Flet) e testada à parte.
"""
import threading
from datetime import datetime
from types import SimpleNamespace

import flet as ft

from .core import MOTIVOS_PUNICAO
from .styles import BG_CARD, BG_INPUT, BG_PANEL, BORDER_COLOR, C, DROPDOWN_STYLE, INPUT_STYLE

LIMITE_PADRAO = 300
FILTROS = [("todos", "Tudo"), ("ban", "Bans"), ("cartao", "Cartões"), ("observacao", "Observações"), ("alerta", "Alertas")]
_ACAO_POR_STATUS = {"banida": "ban", "punida": "cartao", "observada": "observacao", "enviado": "alerta"}
_MOTIVOS = dict(MOTIVOS_PUNICAO)
# (cor da barra lateral, ícone) por ação
_ESTILO = {
    "ban": ("#ef4444", ft.Icons.BLOCK_ROUNDED),
    "cartao": ("#e0c27a", ft.Icons.STYLE_ROUNDED),
    "desbanir_e_cartao": ("#e0c27a", ft.Icons.SWAP_HORIZ_ROUNDED),
    "observacao": ("#7aa2e0", ft.Icons.EDIT_NOTE_ROUNDED),
    "alerta": ("#5eead4", ft.Icons.MARK_EMAIL_READ_ROUNDED),
}


def _quando(valor):
    try:
        return datetime.fromisoformat(str(valor).replace("Z", "+00:00")).astimezone().strftime("%d/%m %H:%M")
    except (ValueError, TypeError):
        return "—"


def _acao_do_registro(registro):
    payload = registro.get("payload") or {}
    if payload.get("acao"):
        return payload["acao"]
    return _ACAO_POR_STATUS.get(str(payload.get("status", "")).strip().lower(), "")   # registros antigos, sem "acao"


def _nivel_txt(nivel):
    return "Ban" if str(nivel).lower() == "ban" else f"C{nivel}"


def descrever(registro):
    """Registro da nuvem -> dict(acao, quando, quem, tipo, titulo, detalhes[]). Funciona com registros antigos (só status)."""
    payload = registro.get("payload") or {}
    alvo = str(registro.get("alvo") or "—")
    acao = _acao_do_registro(registro)
    nivel = payload.get("nivel")
    if acao == "ban":
        titulo = f"Baniu {alvo}"
    elif acao == "cartao":
        titulo = f"Deu cartão {_nivel_txt(nivel)} em {alvo}" if nivel else f"Puniu {alvo}"
    elif acao == "desbanir_e_cartao":
        titulo = f"Desbaniu e deu cartão {_nivel_txt(nivel)} em {alvo}" if nivel else f"Desbaniu e puniu {alvo}"
    elif acao == "observacao":
        titulo = f"Lançou observação em {alvo} (sem punição)"
    elif acao == "alerta":
        titulo = f"Enviou alerta para {alvo}"
    else:
        titulo = f"{registro.get('tipo', '')} {alvo}: {payload.get('status', '')}".strip()

    detalhes = []
    principal = str(payload.get("principal") or "")
    if principal and principal != alvo:                      # esta é a secundária
        detalhes.append(f"Conta principal: {principal} — " + ("punida" if payload.get("principal_punida") else "sem punição"))
    secundarias = [str(s) for s in payload.get("secundarias") or []]
    if secundarias and principal == alvo:                    # esta é a principal
        detalhes.append(("Secundárias: " if len(secundarias) > 1 else "Secundária: ") + ", ".join(secundarias))
    if payload.get("principal_inativa"):
        detalhes.append("Principal inativa há mais de 1 mês")
    partes = []
    if payload.get("report_id"):
        partes.append(f"Report #{payload['report_id']}")
    if payload.get("partida"):
        partes.append(f"Partida {payload['partida']}")
    if payload.get("reportante"):
        partes.append(f"Reportante {payload['reportante']}")
    if partes:
        detalhes.append(" · ".join(partes))
    if payload.get("motivo_id"):
        detalhes.append("Motivo: " + _MOTIVOS.get(str(payload["motivo_id"]), str(payload["motivo_id"])))
    if payload.get("prova"):
        detalhes.append(f"Prova: {payload['prova']}")

    admin = str(registro.get("admin_id") or "")
    staff = str(registro.get("admin_nome") or payload.get("staff") or "")     # nome informado no app (servidor) > staff do payload
    quem = f"{staff} ({admin})" if staff and admin else (staff or admin or "—")
    return {"acao": acao, "quando": _quando(registro.get("criado_em")), "quem": quem,
            "tipo": str(registro.get("tipo") or ""), "titulo": titulo, "detalhes": detalhes}


def texto_de_busca(registro, d=None):
    """Tudo o que dá para procurar num registro (IDs, admin, report, motivo...), em minúsculas."""
    d = d or descrever(registro)
    payload = registro.get("payload") or {}
    partes = [registro.get("alvo"), registro.get("admin_id"), d["quem"], d["tipo"], d["titulo"], *d["detalhes"],
              payload.get("principal"), *(payload.get("secundarias") or [])]
    return " ".join(str(p) for p in partes if p).lower()


def filtrar(registros, busca="", acao="todos"):
    busca = (busca or "").strip().lower()
    saida = []
    for r in registros:
        d = descrever(r)
        a = "cartao" if d["acao"] == "desbanir_e_cartao" else d["acao"]
        if acao != "todos" and a != acao:
            continue
        if busca and busca not in texto_de_busca(r, d):
            continue
        saida.append((r, d))
    return saida


def _cartao(d):
    cor, icone = _ESTILO.get(d["acao"], (C.WHITE38, ft.Icons.HISTORY_ROUNDED))
    linhas = [
        ft.Row([ft.Icon(icone, size=18, color=cor), ft.Text(d["titulo"], size=14, weight=ft.FontWeight.BOLD, color=C.WHITE, selectable=True),
                ft.Container(expand=True),
                ft.Container(content=ft.Text(d["tipo"], size=11, color=C.WHITE70),
                             bgcolor=BG_INPUT, border_radius=999, padding=ft.padding.symmetric(horizontal=10, vertical=2))],
               spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER),
        ft.Text(f"{d['quando']} · por {d['quem']}", size=11, color=C.WHITE54),
    ] + [ft.Text(t, size=12, color=C.WHITE70, selectable=True) for t in d["detalhes"]]
    return ft.Container(content=ft.Column(linhas, spacing=3), bgcolor=BG_CARD, border_radius=10,
                        padding=ft.padding.only(left=14, right=14, top=10, bottom=10),
                        border=ft.border.only(left=ft.border.BorderSide(4, cor)))


def _criar_leitor_padrao():
    """Leitor pelo código da equipe guardado no cofre deste PC (RPC; a tabela segue fechada). None se não conectado."""
    from toxigarga_core.cofre import pareamento
    from toxigarga_core.history import LeitorHistorico

    cfg = pareamento.carregar()
    return LeitorHistorico(cfg.url, cfg.chave, cfg.codigo) if cfg else None


def construir(page, criar_leitor=None):
    """Controle da tela + `ao_mostrar` (carrega ao abrir). `criar_leitor()` é injetável nos testes."""
    criar_leitor = criar_leitor or _criar_leitor_padrao
    estado = {"registros": [], "carregando": False, "erro": ""}
    busca = ft.TextField(hint_text="Buscar por ID do jogador, admin, report, motivo…", expand=True, **INPUT_STYLE)
    filtro = ft.Dropdown(options=[ft.dropdown.Option(key=k, text=t) for k, t in FILTROS], value="todos", width=170,
                         **DROPDOWN_STYLE)
    status = ft.Text("", size=12, color=C.WHITE54)
    lista = ft.ListView(expand=True, spacing=8, padding=ft.padding.only(right=6))
    atualizar_btn = ft.IconButton(ft.Icons.REFRESH, tooltip="Atualizar da nuvem", icon_color=C.WHITE54)

    def _mensagem(titulo, texto, cor=C.WHITE54):
        return ft.Container(content=ft.Column([ft.Text(titulo, size=14, weight=ft.FontWeight.BOLD, color=C.WHITE),
                                               ft.Text(texto, size=12, color=cor, selectable=True)], spacing=4),
                            bgcolor=BG_CARD, border_radius=10, padding=16)

    def renderizar():
        if estado["erro"]:
            lista.controls = [_mensagem("Não foi possível carregar o histórico", estado["erro"], "#e0c27a")]
        else:
            achados = filtrar(estado["registros"], busca.value, filtro.value or "todos")
            lista.controls = [_cartao(d) for _r, d in achados] or [
                _mensagem("Nada por aqui", "Nenhum registro com esse filtro." if estado["registros"]
                          else "Ainda não há registros na nuvem.")]
            hora = datetime.now().strftime("%H:%M")
            status.value = f"{len(achados)} de {len(estado['registros'])} registros · atualizado às {hora}"
        try:
            page.update()
        except Exception:
            pass

    def _carregar_em_segundo_plano():
        try:
            leitor = criar_leitor()
            if leitor is None:
                estado["erro"] = ("Este PC ainda não está conectado à equipe. Vá em Configurações > Equipe e informe o código "
                                  "da equipe, o seu GCID e o seu nome (só na primeira vez).")
            else:
                estado["registros"] = leitor.listar(limite=LIMITE_PADRAO)
                estado["erro"] = ""
        except Exception as e:
            nome = type(e).__name__
            if nome == "SemPermissaoLeitura":
                estado["erro"] = ("O servidor não aceitou o código da equipe deste PC (provavelmente foi trocado). Em "
                                  "Configurações > Equipe, cole o código novo. Os registros continuam na fila local e são enviados depois.")
            elif nome == "ErroTemporario":
                estado["erro"] = "Sem conexão com a nuvem agora. Tente atualizar de novo em instantes."
            else:
                estado["erro"] = f"Falha ao ler a nuvem ({nome})."
        finally:
            estado["carregando"] = False
            atualizar_btn.disabled = False
            renderizar()

    def carregar(e=None):
        if estado["carregando"]:
            return
        estado["carregando"] = True
        atualizar_btn.disabled = True
        status.value = "Carregando da nuvem…"
        try:
            page.update()
        except Exception:
            pass
        threading.Thread(target=_carregar_em_segundo_plano, daemon=True).start()

    atualizar_btn.on_click = carregar
    busca.on_change = lambda e: renderizar()
    filtro.on_change = lambda e: renderizar()

    controle = ft.Container(
        content=ft.Column([
            ft.Text("Histórico da equipe", size=22, weight=ft.FontWeight.BOLD, color=C.WHITE),
            ft.Text("Quem baniu quem, quem deu cartão em quem e o que ficou só como observação. Vem da nuvem: todos os "
                    "membros veem o mesmo histórico.", size=12, color=C.WHITE54),
            ft.Row([busca, filtro, atualizar_btn], spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            status,
            lista,
        ], spacing=10, expand=True),
        bgcolor=BG_PANEL, padding=20, border_radius=12, border=ft.border.all(1, BORDER_COLOR), expand=True)
    return SimpleNamespace(controle=controle, ao_mostrar=carregar, carregar=carregar, renderizar=renderizar, lista=lista,
                           status=status, busca=busca, filtro=filtro, estado=estado)
