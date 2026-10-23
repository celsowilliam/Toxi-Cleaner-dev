"""Conexão do PC com a equipe: UMA vez, o admin informa o código da equipe, o seu GCID e o seu nome.

Fica em Configurações > Equipe e, enquanto o PC não estiver conectado, num diálogo OBRIGATÓRIO com o mesmo formulário (sem "Agora não").
O código vai direto para o cofre DPAPI do PC depois de o servidor validá-lo; nunca é exibido de volta, logado nem
guardado em arquivo comum. Não há identificação do PC: o servidor registra o admin (GCID + nome), só como rótulo.
Não existe troca/rotação do código aqui: isso é feito pelo dono, por SQL, fora do app (docs/ROTACAO_CODIGO.md).
"""
from __future__ import annotations

import os
import threading
from types import SimpleNamespace
from typing import Callable, Optional

import flet as ft

from app import tema as T

LARGURA_CARTAO = 420


def _estado_padrao():
    from toxigarga_core.cofre import pareamento

    cfg = None
    try:
        cfg = pareamento.carregar()
    except Exception:
        pass
    return cfg


def _parear_padrao(texto, gcid, nome):
    from toxigarga_core.cofre import pareamento

    return pareamento.parear(texto, gcid, nome)


def _desparear_padrao():
    from toxigarga_core.cofre import pareamento

    pareamento.desparear()


def _notificar_padrao():
    from toxigarga_core.history import conexao

    conexao.notificar_mudanca()


def _estilo_campo():
    """Os três campos com o mesmo estilo/altura; rótulo sempre visível (label) e ajuda curta embaixo."""
    return dict(filled=True, bgcolor=T.BG_INPUT, border_radius=10, border_color=T.BORDER_COLOR,
                focused_border_color=T.BORDER_FOCUS, content_padding=ft.padding.symmetric(horizontal=14, vertical=14),
                text_size=14, label_style=ft.TextStyle(size=12, color=T.TEXT_MUTED),
                helper_style=ft.TextStyle(size=11, color=T.TEXT_MUTED),
                error_style=ft.TextStyle(size=11, color=T.COLOR_DANGER))


def construir_formulario(page, ao_conectar: Optional[Callable[[], None]] = None, carregar=_estado_padrao,
                         parear=_parear_padrao, desparear=_desparear_padrao, notificar=_notificar_padrao,
                         sincrono=False, titulo=True):
    """Cartão centrado (largura máxima ~420): ícone, título, três campos em coluna, botão largo e estados claros.
    Funções injetáveis (testes sem cofre nem rede). Devolve SimpleNamespace(controle, ...)."""
    estilo = _estilo_campo()
    campo_codigo = ft.TextField(label="Código da equipe", hint_text="XXXXX-XXXXX-XXXXX-XXXXX", password=True,
                                can_reveal_password=True, **estilo)
    AJUDA_CODIGO = "Código único da equipe. Fica guardado só neste PC, protegido pelo Windows."
    AJUDA_STRING = "Cole a string de pareamento (começa com TG1.). Ela já traz o servidor e o código."
    ajuda_codigo = ft.Text(AJUDA_CODIGO, size=11, color=T.TEXT_MUTED)
    link_string = ft.TextButton("Tenho uma string de pareamento", style=ft.ButtonStyle(color=T.TEXT_MUTED),
                                height=28)

    def _alternar_string(e=None):
        modo_string = link_string.text.startswith("Tenho")
        campo_codigo.label = "String de pareamento" if modo_string else "Código da equipe"
        campo_codigo.hint_text = "TG1.…" if modo_string else "XXXXX-XXXXX-XXXXX-XXXXX"
        ajuda_codigo.value = AJUDA_STRING if modo_string else AJUDA_CODIGO
        link_string.text = "Voltar a digitar só o código" if modo_string else "Tenho uma string de pareamento"
        _atualizar()

    link_string.on_click = _alternar_string
    campo_gcid = ft.TextField(label="Seu GCID", hint_text="só números (4 a 8 dígitos)",
                              keyboard_type=ft.KeyboardType.NUMBER, **estilo)
    campo_nome = ft.TextField(label="Seu nome", hint_text="como a equipe te conhece", **estilo)
    campos = {"codigo": campo_codigo, "gcid": campo_gcid, "nome": campo_nome}

    status = ft.Text("", size=13, weight=ft.FontWeight.W_600, color=T.TEXT_MUTED, text_align=ft.TextAlign.CENTER)
    msg_icone = ft.Icon(ft.Icons.CHECK_CIRCLE_ROUNDED, size=18, color=T.COLOR_SUCCESS, visible=False)
    anel = ft.ProgressRing(width=16, height=16, stroke_width=2, color=T.COLOR_BRAND, visible=False)
    msg = ft.Text("", size=12, color=T.TEXT_MUTED, expand=True)
    linha_msg = ft.Row([msg_icone, anel, msg], spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER)
    btn_conectar = ft.FilledButton("Conectar", icon=ft.Icons.LINK_ROUNDED, height=48, expand=True,
                                   style=ft.ButtonStyle(bgcolor=T.COLOR_BRAND, color=T.BG_BASE,
                                                        shape=ft.RoundedRectangleBorder(radius=10)))
    btn_desconectar = ft.TextButton("Desconectar este PC", icon=ft.Icons.LINK_OFF_ROUNDED, visible=False,
                                    style=ft.ButtonStyle(color=T.TEXT_MUTED))

    def _definir_msg(texto, tipo="info"):
        """tipo: info | carregando | erro | sucesso. O erro também marca o campo certo (sob o campo)."""
        texto = (texto[:1].upper() + texto[1:]) if texto else texto
        msg.value = texto
        msg.color = {"erro": T.COLOR_DANGER, "sucesso": T.COLOR_SUCCESS}.get(tipo, T.TEXT_MUTED)
        anel.visible = tipo == "carregando"
        msg_icone.visible = tipo in ("erro", "sucesso")
        msg_icone.name = ft.Icons.ERROR_OUTLINE_ROUNDED if tipo == "erro" else ft.Icons.CHECK_CIRCLE_ROUNDED
        msg_icone.color = T.COLOR_DANGER if tipo == "erro" else T.COLOR_SUCCESS
        for c in campos.values():
            c.error_text = None
        if tipo == "erro":
            baixo = texto.lower()
            if "gcid" in baixo:
                alvo = "gcid"
            elif "nome" in baixo:
                alvo = "nome"
            elif "código" in baixo or "string" in baixo:   # formato / recusado pelo servidor
                alvo = "codigo"
            else:
                alvo = None
            if alvo:
                campos[alvo].error_text = texto

    def _atualizar_status():
        cfg = carregar()
        if cfg:
            status.value = f"Conectado como {cfg.nome} (GCID {cfg.gcid})"
            status.color = T.COLOR_SUCCESS
            campo_gcid.value, campo_nome.value = cfg.gcid, cfg.nome
            ajuda_codigo.value = "Deixe vazio para manter o código atual. Digite o código novo se ele foi trocado."
            btn_conectar.text = "Salvar"
            btn_desconectar.visible = True
        else:
            status.value = "Este PC ainda não está conectado à equipe"
            status.color = T.COLOR_WARN
            btn_conectar.text = "Conectar"
            btn_desconectar.visible = False

    def _atualizar():
        try:
            page.update()
        except Exception:
            pass

    def _fazer(texto, gcid, nome):
        try:
            parear(texto, gcid, nome)
        except Exception as e:      # ErroPareamento já vem sem o código; qualquer outra só mostra o tipo
            _definir_msg(str(e) if "ErroPareamento" in [c.__name__ for c in type(e).__mro__] else f"Falha ao conectar ({type(e).__name__})", "erro")
        else:
            campo_codigo.value = ""
            _definir_msg("Conectado.", "sucesso")
            try:
                notificar()
            except Exception:
                pass
            if ao_conectar:
                ao_conectar()
        finally:
            btn_conectar.disabled = False
            _atualizar_status()
            _atualizar()

    def _conectar(e=None):
        texto = (campo_codigo.value or "").strip()
        if not texto:                       # sem string nova: reaproveita o código já guardado (só troca o GCID/nome)
            cfg = carregar()
            if cfg is None:
                _definir_msg("Digite o código da equipe.", "erro")
                _atualizar()
                return
            from toxigarga_core.cofre import pareamento

            texto = pareamento.montar_string(cfg.url, cfg.chave, cfg.codigo)
        _definir_msg("Validando com o servidor…", "carregando")
        btn_conectar.disabled = True
        _atualizar()
        if sincrono:
            _fazer(texto, campo_gcid.value, campo_nome.value)
        else:
            threading.Thread(target=_fazer, args=(texto, campo_gcid.value, campo_nome.value), daemon=True).start()

    def _desconectar(e=None):
        try:
            desparear()
            notificar()
        except Exception:
            pass
        campo_codigo.value = campo_gcid.value = campo_nome.value = ""
        _definir_msg("Este PC foi desconectado.")
        _atualizar_status()
        _atualizar()

    btn_conectar.on_click = _conectar
    btn_desconectar.on_click = _desconectar
    _atualizar_status()
    cabeca = []
    if titulo:
        cabeca = [
            ft.Container(content=ft.Icon(ft.Icons.GROUPS_ROUNDED, size=34, color=T.COLOR_ACCENT), width=64, height=64,
                         bgcolor=T.BG_INPUT, border_radius=32, alignment=ft.alignment.center),
            ft.Text("Conectar à equipe", size=20, weight=ft.FontWeight.BOLD, color=T.TEXT_MAIN),
            ft.Text("Informe uma vez. Seu GCID e seu nome aparecem no histórico e no placar.", size=12,
                    color=T.TEXT_MUTED, text_align=ft.TextAlign.CENTER),
        ]
    controle = ft.Container(
        width=LARGURA_CARTAO,
        content=ft.Column(
            cabeca + [status, ft.Column([campo_codigo, ft.Container(ajuda_codigo, padding=ft.padding.only(left=4)),
                                         ft.Row([link_string], alignment=ft.MainAxisAlignment.START)],
                                        spacing=4, tight=True), campo_gcid, campo_nome,
                      ft.Row([btn_conectar]), linha_msg,
                      ft.Row([btn_desconectar], alignment=ft.MainAxisAlignment.CENTER)],
            spacing=14, tight=True, horizontal_alignment=ft.CrossAxisAlignment.CENTER))
    return SimpleNamespace(controle=controle, status=status, campo_codigo=campo_codigo, campo_gcid=campo_gcid,
                           campo_nome=campo_nome, ajuda_codigo=ajuda_codigo, link_string=link_string, msg=msg, msg_icone=msg_icone, anel=anel, btn_conectar=btn_conectar,
                           btn_desconectar=btn_desconectar, conectar=_conectar,
                           desconectar=_desconectar, atualizar_status=_atualizar_status)


def secao(page, **kw):
    """Cartão da página Configurações, com o formulário centrado. Devolve (container, formulario)."""
    form = construir_formulario(page, titulo=False, **kw)
    cartao = ft.Container(
        content=ft.Column([ft.Text("EQUIPE", size=11, weight=ft.FontWeight.BOLD, color=T.TEXT_MUTED,
                                   style=ft.TextStyle(letter_spacing=1.4)),
                           ft.Row([form.controle], alignment=ft.MainAxisAlignment.CENTER)], spacing=16),
        bgcolor=T.BG_SURFACE, padding=22, border_radius=14, border=ft.border.all(1, T.BORDER_COLOR))
    return cartao, form


def _revalidar_padrao(cfg) -> str:
    """Pergunta ao servidor se o código guardado ainda vale: 'ok' | 'revogado' | 'indisponivel' (sem internet, erro do
    servidor ou qualquer outra falha: NÃO bloqueia o staff)."""
    try:
        from toxigarga_core.history import AcessoNegado, ClienteEquipe

        ClienteEquipe(cfg.url, cfg.chave, cfg.codigo, cfg.gcid, cfg.nome, timeout=10.0).validar()
        return "ok"
    except AcessoNegado:
        return "revogado"
    except Exception:
        return "indisponivel"


def _remover_codigo_padrao():
    from toxigarga_core.cofre import pareamento

    pareamento.desparear()


def exigir_conexao(page, carregar=_estado_padrao, revalidar=_revalidar_padrao, remover_codigo=_remover_codigo_padrao,
                   sincrono=False, **kw):
    """Conexão OBRIGATÓRIA: enquanto este PC não estiver conectado (e o código validado), um diálogo modal sem botão de
    saída cobre o app (clicar fora ou Esc não fecham: se fechar, reabre). Depois de validado uma vez e guardado no cofre,
    o app abre direto nas próximas vezes, mesmo sem internet; só volta a bloquear se o servidor disser que o código foi
    revogado/trocado. ATENÇÃO: é bloqueio de INTERFACE; a proteção real dos dados é o servidor (as RPC só respondem com
    o código válido). Nunca levanta. Devolve SimpleNamespace(bloqueado(), bloquear(motivo), verificar())."""
    estado = {"dlg": None, "motivo": ""}

    def conectado():
        try:
            return carregar() is not None
        except Exception:
            return False

    def _fechar():
        dlg = estado["dlg"]
        if dlg is not None:
            dlg.open = False
        estado["dlg"] = None
        try:
            page.update()
        except Exception:
            pass

    def _abrir(motivo=""):
        if estado["dlg"] is not None:
            return
        dlg = ft.AlertDialog(modal=True, bgcolor=T.BG_SURFACE, shape=ft.RoundedRectangleBorder(radius=14))
        form = construir_formulario(page, ao_conectar=_fechar, carregar=carregar, sincrono=sincrono, **kw)
        if motivo:
            form.status.value = motivo
            form.status.color = T.COLOR_DANGER
        dlg.content = form.controle
        dlg.content_padding = ft.padding.only(left=28, right=28, top=24, bottom=24)

        def _reabrir(e=None):          # Esc / clique fora: não sai enquanto não estiver conectado
            if estado["dlg"] is dlg and not conectado():
                dlg.open = True
                try:
                    page.update()
                except Exception:
                    pass

        dlg.on_dismiss = _reabrir
        estado["dlg"], estado["form"] = dlg, form
        page.open(dlg)

    def bloquear(motivo=""):
        try:
            _abrir(motivo)
        except Exception:
            pass

    def _revogado():
        try:
            cfg = carregar()
            remover_codigo()
        except Exception:
            cfg = None
        bloquear("O código da equipe foi trocado ou revogado. Digite o código novo para continuar.")
        form = estado.get("form")
        if cfg is not None and form is not None:      # o admin só redigita o código
            form.campo_gcid.value, form.campo_nome.value = cfg.gcid, cfg.nome
            try:
                page.update()
            except Exception:
                pass

    def verificar():
        """Sem conexão: bloqueia. Conectado: confere o código com o servidor em segundo plano (rede fora = libera)."""
        try:
            cfg = carregar()
        except Exception:
            cfg = None
        if cfg is None:
            bloquear()
            return

        def _conferir():
            if revalidar(cfg) == "revogado":
                _revogado()

        if sincrono:
            _conferir()
        else:
            threading.Thread(target=_conferir, daemon=True).start()

    controle = SimpleNamespace(bloqueado=lambda: estado["dlg"] is not None, bloquear=bloquear, verificar=verificar,
                               revogado=_revogado, estado=estado)
    verificar()
    return controle
