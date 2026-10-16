"""Visões do Garga (janela única) e construção dos controles no Flet 0.28.3, com página falsa.
Sem GUI, sem rede e sem tocar nos dados reais (prefs/histórico/placar são substituídos)."""
import threading
import time
from types import SimpleNamespace

import flet as ft
import pytest

from modulos.garga import core, main as gmain, visoes
from modulos.garga.core import MODO_ALERTA, MODO_SMURF, MODO_TOXICIDADE, _novo_jogador


CRIADOS = []


class GravaApp(gmain.GargaApp):
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        CRIADOS.append(self)


class PaginaFalsa:
    def __init__(self):
        self.window = SimpleNamespace()
        self.abertos, self.adicionados, self.atualizacoes = [], [], 0
        self.title = "intocado"
        self.bgcolor = None
        self.theme = None

    def update(self, *a, **k):
        self.atualizacoes += 1

    def add(self, *controles):
        self.adicionados.extend(controles)

    def open(self, controle):
        self.abertos.append(controle)

    def set_clipboard(self, *_):
        pass

    def launch_url(self, *_):
        pass


@pytest.fixture
def app_stub(monkeypatch):
    """GargaApp sem ler dados reais nem iniciar threads."""
    monkeypatch.setattr(gmain, "load_local_prefs", lambda: {"admin_id": "42", "planilha": "Celso"})
    monkeypatch.setattr(gmain, "load_history", lambda: [])
    monkeypatch.setattr(gmain, "save_history", lambda *_: True)
    monkeypatch.setattr(gmain, "registrar_historico", lambda *a, **k: True)
    monkeypatch.setattr(gmain.GargaApp, "iniciar_servicos", lambda self: None)
    monkeypatch.setattr(visoes, "GargaApp", GravaApp)
    return PaginaFalsa()


def test_criar_visoes_contrato_e_ordem(app_stub):
    page = app_stub
    vs = visoes.criar_visoes(page, ctx=None)
    assert [v.id for v in vs] == ["garga.scanner", "garga.enforcement", "garga.registros",
                                  "garga.toxicidade", "garga.alerta", "garga.config"]
    assert [v.rotulo for v in vs[:5]] == ["Scanner", "Punição", "Registros", "Toxicidade", "Alerta"]
    assert all(isinstance(v.controle, ft.Control) and v.icone for v in vs)
    assert vs[5].secao_config is True and not any(v.secao_config for v in vs[:5])
    # os módulos não mexem na janela nem fazem page.add
    assert page.adicionados == [] and page.title == "intocado" and page.bgcolor is None and page.theme is None


def test_formulario_vai_para_o_conteiner_da_visao_exibida(app_stub):
    vs = {v.id: v for v in visoes.criar_visoes(app_stub, None)}
    app = CRIADOS[-1]
    cs = {i: vs[i].controle for i in ("garga.enforcement", "garga.toxicidade", "garga.alerta")}
    assert len({id(c) for c in cs.values()}) == 3  # um contêiner por visão (o shell monta cada um)
    form = cs["garga.enforcement"].content
    assert form is not None and cs["garga.toxicidade"].content is None and cs["garga.alerta"].content is None

    vs["garga.toxicidade"].ao_mostrar()
    assert cs["garga.toxicidade"].content is form and cs["garga.enforcement"].content is None
    assert app.cb_modo.value == MODO_TOXICIDADE and app.frame_tox.visible and not app.frame_smurf.visible
    vs["garga.alerta"].ao_mostrar()
    assert cs["garga.alerta"].content is form and cs["garga.toxicidade"].content is None
    assert app.cb_modo.value == MODO_ALERTA and app.frame_alerta.visible and not app.frame_tox.visible
    vs["garga.enforcement"].ao_mostrar()  # volta e sai de Alerta/Toxicidade
    assert cs["garga.enforcement"].content is form and cs["garga.alerta"].content is None
    assert app.cb_modo.value == MODO_SMURF and app.frame_smurf.visible
    # o formulário nunca fica em dois contêineres ao mesmo tempo
    assert sum(c.content is form for c in cs.values()) == 1
    assert vs["garga.scanner"].controle is not form and vs["garga.registros"].controle is not form


def test_enforcement_nao_troca_modo_ja_escolhido(app_stub):
    vs = {v.id: v for v in visoes.criar_visoes(app_stub, None)}
    app = CRIADOS[-1]
    app.cb_modo.value = core.MODO_INVERSAO
    app._on_mudar_modo()
    vs["garga.enforcement"].ao_mostrar()
    assert app.cb_modo.value == core.MODO_INVERSAO


def test_modo_nao_muda_com_execucao_em_andamento(app_stub):
    vs = {v.id: v for v in visoes.criar_visoes(app_stub, None)}
    app = CRIADOS[-1]
    app._enforcer = SimpleNamespace(is_alive=lambda: True)
    vs["garga.toxicidade"].ao_mostrar()
    assert app.cb_modo.value == MODO_SMURF and vs["garga.toxicidade"].ocupado() is True


def test_modo_fantasma_fica_so_na_visao_de_config(app_stub):
    vs = {v.id: v for v in visoes.criar_visoes(app_stub, None)}
    app = CRIADOS[-1]

    def contem(controle, alvo):
        if controle is alvo:
            return True
        filhos = []
        for attr in ("content", "controls", "tabs"):
            v = getattr(controle, attr, None)
            filhos += v if isinstance(v, list) else ([v] if v is not None else [])
        return any(contem(f, alvo) for f in filhos)

    assert contem(vs["garga.config"].controle, app.chk_invisivel)
    for i in ("garga.scanner", "garga.enforcement", "garga.registros"):
        assert not contem(vs[i].controle, app.chk_invisivel)


def test_standalone_continua_igual(app_stub):
    page = app_stub
    app = gmain.GargaApp(page)
    app._montar_layout()
    cab, abas = page.adicionados
    assert isinstance(abas, ft.Tabs) and [t.text for t in abas.tabs] == ["🔍 Scanner Matrix", "🔨 Punição"]
    assert app.chk_invisivel is not None and callable(gmain.executar)


def test_encerrar_para_o_loop_e_e_idempotente(app_stub):
    app = gmain.GargaApp(app_stub)
    t = threading.Thread(target=app._loop_eventos, daemon=True)
    t.start()
    app.encerrar()
    app.encerrar()
    t.join(2)
    assert not t.is_alive() and app.evento_login.is_set()


def test_encerrar_fecha_navegador_do_enforcement(app_stub):
    fechado = []
    app = gmain.GargaApp(app_stub)
    app._enforcer = SimpleNamespace(_ctx=SimpleNamespace(close=lambda: fechado.append(1)), is_alive=lambda: True)
    app.encerrar()
    assert fechado == [1]


def _jogador(gc, win, nick):
    p = _novo_jogador(gc)
    p.update(nick=nick, nome=nick, email=f"{nick}@x.com", criado_em="01/09/2026 10:00:00",
             horas_cs="120", verificado=True, assinante_tipo="Premium")
    p["hw"] = {"WINDOWS": [win], "SYSTEM UUID": ["UUID-1"], "HOSTNAME": ["PC-01"]}
    p["hw_dates"] = {win: "2026-09-01 10:00:00"}
    p["partidas_lista"] = []
    return p


def test_renderiza_cards_e_registros_no_flet_028(app_stub):
    app = gmain.GargaApp(app_stub)
    app._montar_layout()
    app.resultados = [_jogador("111111", "W1", "alfa"), _jogador("222222", "W1", "alfa2"),
                      _jogador("333333", "W9", "beta")]
    app._renderizar_resultados()
    assert app.matrix.controls  # cards construídos sem TypeError de API
    app.historico_permanente.append({"id": "1", "tipo": "Smurf", "status": "Banida", "data": "01/01/2026"})
    app._renderizar_registros()
    app.historico_sessao.append({"modo": MODO_TOXICIDADE, "main": "1", "smurfs": ["2"], "hora": "10:00"})
    app._renderizar_historico()
    assert app.lista_links.controls and app.lista_sessao.controls


def test_dialogos_e_toasts(app_stub):
    page = app_stub
    app = gmain.GargaApp(page)
    app._ev_popup_aviso("Aviso")
    app._toast("ok", "success")
    app._alertas_feitos = [("123", "Alerta 1", "https://x/y")]
    app._ev_alerta_feito("123", "Alerta 1", "https://x/y")
    app._mostrar_resumo_alertas()
    assert page.abertos  # AlertDialog/SnackBar construídos


def test_confirmacao_linhas_tox_cartoes_e_execucao(app_stub):
    page = app_stub
    app = gmain.GargaApp(page)
    app._montar_layout()
    app._confirmar_execucao({"modo": MODO_SMURF, "prova": "https://prova"}, ["Principal: 1", "Smurfs: 2"])
    app._confirmar_execucao({"modo": MODO_TOXICIDADE, "prova": ""}, ["Jogador: 3"])
    assert len(page.abertos) == 2
    app._adicionar_linha_tox(id_inicial="123")
    app._adicionar_linha_tox()
    app._atualizar_lista_tox()
    assert len(app.lista_tox.controls) == 3  # 1 linha inicial + 2
    for modo in (core.MODO_COMPARTILHAMENTO, core.MODO_INVERSAO, MODO_TOXICIDADE, MODO_ALERTA, MODO_SMURF):
        app._cartao_sessao({"modo": modo, "main": "1", "smurfs": ["2", "3"], "hora": "10:00"})
    app._ev_alvo("123", "executando", "x")
    app._ev_alvo("123", "concluido")
    app._ev_alvo("456", "falhou", "erro")
    app._renderizar_execucao()
    app._on_mudar_modo()
    app._mostrar_placar(3, 4)
    app._ev_pedir_login()
    app._restaurar_botoes()


def test_visao_vem_do_contrato_do_shell_e_ocupado_reflete_robos(app_stub):
    from app.contexto import Visao

    vs = {v.id: v for v in visoes.criar_visoes(app_stub, None)}
    assert all(isinstance(v, Visao) for v in vs.values())
    app = CRIADOS[-1]
    assert vs["garga.scanner"].ocupado() is False and vs["garga.alerta"].ocupado() is False
    app._varredura = SimpleNamespace(is_alive=lambda: True)
    assert vs["garga.scanner"].ocupado() is True and vs["garga.alerta"].ocupado() is False
    app._enforcer = SimpleNamespace(is_alive=lambda: True)
    assert vs["garga.alerta"].ocupado() is True and vs["garga.toxicidade"].ocupado() is True


def test_cores_de_fundo_e_borda_vem_do_tema_do_app():
    from app import tema
    from modulos.garga import styles

    assert (styles.BG_MAIN, styles.BG_PANEL, styles.BG_INPUT, styles.BG_CARD) == (
        tema.BG_BASE, tema.BG_SURFACE, tema.BG_INPUT, tema.BG_CARD)
    assert (styles.BORDER_COLOR, styles.BORDER_HOVER) == (tema.BORDER_COLOR, tema.BORDER_HOVER)


def test_campo_link_da_prova_oculto_so_no_ban_por_smurf(app_stub):
    app = gmain.GargaApp(app_stub)
    assert app.txt_prova.hint_text == "Cole o link da prova"
    assert "brigat" not in app.txt_prova.hint_text.lower()
    assert app.cb_modo.value == MODO_SMURF and app.bloco_prova.visible is False
    for modo, esperado in ((MODO_SMURF, False), (core.MODO_INVERSAO, True), (core.MODO_COMPARTILHAMENTO, True),
                           (MODO_TOXICIDADE, True), (MODO_ALERTA, True), (MODO_SMURF, False)):
        app.cb_modo.value = modo
        app._on_mudar_modo()
        assert app.bloco_prova.visible is esperado, modo
    # o campo e o rótulo estão dentro do bloco que alterna
    assert app.txt_prova in app.bloco_prova.controls


def test_validacao_da_prova_por_modo(app_stub):
    app = gmain.GargaApp(app_stub)
    app.txt_admin_id.value = "42"
    # Ban por Smurf: link nunca exigido; texto digitado antes em outro modo é ignorado (campo oculto)
    app.cb_modo.value = MODO_SMURF
    app._on_mudar_modo()
    app.txt_main_id.value, app.txt_smurfs.value = "111111", "222222"
    app.txt_prova.value = ""
    cfg, _resumo = app._ler_config_banimento()
    assert cfg["prova"] == ""
    app.txt_prova.value = "https://antigo"
    cfg, _ = app._ler_config_banimento()
    assert cfg["prova"] == ""
    # Toxicidade continua exigindo o link
    app.cb_modo.value = MODO_TOXICIDADE
    app._on_mudar_modo()
    app.txt_prova.value = ""
    assert app._ler_config_banimento() is None


def test_scanner_sem_cross_account_nem_exibir_e_botao_iniciar(app_stub):
    app = gmain.GargaApp(app_stub)
    assert not hasattr(app, "chk_busca") and not hasattr(app, "filtro")

    def textos(c, acc):
        acc.append(getattr(c, "label", None) or getattr(c, "value", None) or "")
        for attr in ("content", "controls"):
            v = getattr(c, attr, None)
            for f in (v if isinstance(v, list) else ([v] if v is not None else [])):
                textos(f, acc)
        return acc
    visivel = " | ".join(str(t) for t in textos(app._layout_scanner(), []))
    assert "Cross-Account" not in visivel and "Exibir" not in visivel and "Limite" in visivel
    b = app.btn_iniciar
    assert b.text == "Iniciar" and b.icon == ft.Icons.PLAY_ARROW_ROUNDED and b.disabled is not True
    # ocupado e volta ao normal
    app._btn_iniciar_estado(gmain.TXT_BTN_SCAN_OCUPADO, ft.Icons.HOURGLASS_BOTTOM_ROUNDED, True)
    assert b.text == "Varrendo..." and b.disabled is True
    app._restaurar_botoes()
    assert b.text == "Iniciar" and b.disabled is False and b.on_click == app._iniciar_varredura


def test_varredura_usa_cross_account_sempre_ativa_e_lista_apenas_windows(app_stub, monkeypatch):
    capturado = {}

    class WorkerFalso:
        def __init__(self, ids, fila, ev, busca_profunda, limite, invisivel):
            capturado.update(busca=busca_profunda)

        def start(self):
            pass
    monkeypatch.setattr(gmain, "GargaWorker", WorkerFalso)
    app = gmain.GargaApp(app_stub)
    app.txt_ids.value = "2512789"
    app._iniciar_varredura()
    assert capturado["busca"] is True and app.btn_iniciar.text == "Varrendo..." and app.btn_iniciar.disabled
