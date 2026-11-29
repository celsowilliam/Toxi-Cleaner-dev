"""Visões do Garga (janela única) e construção dos controles no Flet 0.28.3, com página falsa.
Sem GUI, sem rede e sem tocar nos dados reais (prefs/histórico/placar são substituídos)."""
import threading
import time
from types import SimpleNamespace

import flet as ft
import pytest

from modulos.garga import core, main as gmain, visoes
from modulos.garga.core import MODO_ALERTA, MODO_SMURF, MODO_TOXICIDADE, _novo_jogador
from modulos.garga.seletor_tipo import TIPOS, nome_do_tipo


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

    def close(self, controle):
        controle.open = False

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
    assert [v.id for v in vs] == ["garga.scanner", "garga.painel_smurf", "garga.enforcement", "garga.compartilhamento",
                                  "garga.toxicidade", "garga.alerta", "garga.registros", "garga.historico", "garga.config"]
    assert [v.rotulo for v in vs[:8]] == ["Scanner", "Painel de Smurf", "Smurf", "Compartilhamento", "Toxicidade", "Alerta",
                                          "Registros", "Histórico da equipe"]
    assert all(isinstance(v.controle, ft.Control) and v.icone for v in vs)
    assert vs[8].secao_config is True and not any(v.secao_config for v in vs[:8])
    assert vs[7].ao_mostrar is not None   # o histórico carrega da nuvem ao abrir
    # os módulos não mexem na janela nem fazem page.add
    assert page.adicionados == [] and page.title == "intocado" and page.bgcolor is None and page.theme is None


def test_painel_de_smurf_e_item_de_acao_que_abre_o_navegador_e_fecha_com_o_app(app_stub, monkeypatch):
    from modulos.garga.painel_smurf import servidor
    chamadas = []
    monkeypatch.setattr(servidor, "abrir_no_navegador", lambda invisivel, punir=None: chamadas.append(("abrir", invisivel(), punir)))
    monkeypatch.setattr(servidor, "encerrar", lambda: chamadas.append(("fechar",)))
    vs = {v.id: v for v in visoes.criar_visoes(app_stub, None)}
    painel = vs["garga.painel_smurf"]
    assert painel.acao is not None and not painel.grupo_menu and not painel.tela_de
    CRIADOS[-1].chk_invisivel.value = False
    painel.acao()
    painel.ao_fechar()
    assert chamadas == [("abrir", False, None), ("fechar",)]     # sem a ponte de punição: as rotas de punir dão 501


def test_punicao_e_uma_tela_so_com_todos_os_modos_no_dropdown(app_stub):
    vs = {v.id: v for v in visoes.criar_visoes(app_stub, None)}
    assert all(vs[i].tela_de == "garga.enforcement" for i in ("garga.compartilhamento", "garga.toxicidade", "garga.alerta"))
    assert {vs[i].grupo_menu for i in vs if i != "garga.scanner" and i in
            ("garga.enforcement", "garga.compartilhamento", "garga.toxicidade", "garga.alerta")} == {"Punição"}
    app = CRIADOS[-1]
    assert [t[0] for t in TIPOS] == [MODO_SMURF, core.MODO_SMURF_SEM_PUNICAO, core.MODO_COMPARTILHAMENTO, core.MODO_INVERSAO,
                                     MODO_TOXICIDADE, MODO_ALERTA]
    for modo, frame in ((MODO_TOXICIDADE, app.frame_tox), (MODO_ALERTA, app.frame_alerta), (MODO_SMURF, app.frame_smurf)):
        app.cb_modo.value = modo
        app._on_mudar_modo()
        assert frame.visible is True
    assert not hasattr(app, "mostrar_modo")  # a lógica de mover o formulário entre telas foi removida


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
    assert vs["garga.scanner"].ocupado() is False and vs["garga.enforcement"].ocupado() is False
    app._varredura = SimpleNamespace(is_alive=lambda: True)
    assert vs["garga.scanner"].ocupado() is True and vs["garga.enforcement"].ocupado() is False
    app._enforcer = SimpleNamespace(is_alive=lambda: True)
    assert vs["garga.enforcement"].ocupado() is True


def test_cores_de_fundo_e_borda_vem_do_tema_do_app():
    from app import tema
    from modulos.garga import styles

    assert (styles.BG_MAIN, styles.BG_PANEL, styles.BG_INPUT, styles.BG_CARD) == (
        tema.BG_BASE, tema.BG_SURFACE, tema.BG_INPUT, tema.BG_CARD)
    assert (styles.BORDER_COLOR, styles.BORDER_HOVER) == (tema.BORDER_COLOR, tema.BORDER_HOVER)


def test_campo_link_da_prova_so_na_toxicidade(app_stub):
    app = gmain.GargaApp(app_stub)
    assert app.txt_prova.hint_text == "Cole o link da prova"
    assert "brigat" not in app.txt_prova.hint_text.lower()
    assert app.cb_modo.value == MODO_SMURF and app.bloco_prova.visible is False
    for modo, esperado in ((MODO_SMURF, False), (core.MODO_INVERSAO, False), (core.MODO_COMPARTILHAMENTO, False),
                           (MODO_TOXICIDADE, True), (MODO_ALERTA, False), (MODO_SMURF, False)):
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
    # Inversão, Compartilhamento e Alerta: sem campo de prova, nada digitado antes vale nem bloqueia
    app.txt_prova.value = "https://antigo"
    for modo, preenche in ((core.MODO_INVERSAO, lambda: (setattr(app.txt_inv_atual, "value", "111111"),
                                                         setattr(app.txt_inv_nova, "value", "222222"))),
                           (core.MODO_COMPARTILHAMENTO, lambda: setattr(app.txt_comp_ids, "value", "333333"))):
        app.cb_modo.value = modo
        app._on_mudar_modo()
        preenche()
        cfg, _ = app._ler_config_banimento()
        assert cfg["prova"] == "", modo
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


def test_grupos_e_resumo_da_toxicidade():
    from datetime import datetime
    assert [gmain.grupo_do_registro(t) for t in ("Smurf", "Principal", "Compartilhamento", "Toxicidade", "Alerta", None)] == [
        "smurf", "smurf", "smurf", "toxicidade", "toxicidade", "smurf"]
    hoje = datetime(2026, 10, 16, 15, 0)
    hist = [
        {"id": "1", "tipo": "Smurf", "status": "Banida", "data": "16/10/2026 10:00:00"},
        {"id": "2", "tipo": "Toxicidade", "status": "Punida", "nivel": "2", "data": "16/10/2026 10:05:00"},
        {"id": "3", "tipo": "Toxicidade", "status": "Punida", "nivel": "2", "data": "16/10/2026 10:06:00"},
        {"id": "4", "tipo": "Toxicidade", "status": "Banida", "nivel": "ban", "data": "16/10/2026 11:00:00"},
        {"id": "5", "tipo": "Toxicidade", "status": "Punida", "data": "16/10/2026 11:10:00"},       # antigo, sem nível
        {"id": "6", "tipo": "Alerta", "status": "Enviado", "data": "16/10/2026 12:00:00"},
        {"id": "7", "tipo": "Toxicidade", "status": "Punida", "nivel": "3", "data": "15/10/2026 12:00:00"},  # outro dia
    ]
    r = gmain.resumo_toxicidade(hist, hoje)
    assert (r["punidos"], r["banidos"], r["alertas"]) == (3, 1, 1)
    assert r["por_nivel"]["2"] == 2 and r["por_nivel"]["ban"] == 1 and r["por_nivel"]["sem"] == 1 and r["por_nivel"]["3"] == 0


def test_registros_separados_smurf_e_toxicidade_na_tela(app_stub):
    app = gmain.GargaApp(app_stub)
    painel = app._painel_lateral(None)
    assert app.seletor_registros.selected == {"smurf"}
    smurf, tox = app._tabs_registros["smurf"], app._tabs_registros["toxicidade"]
    assert smurf.visible is True and tox.visible is False
    app.historico_permanente = [
        {"id": "1", "tipo": "Smurf", "status": "Banida", "data": "01/01/2026 10:00:00"},
        {"id": "2", "tipo": "Toxicidade", "status": "Punida", "nivel": "2", "prova": "https://p/1", "data": "01/01/2026 10:00:00"},
    ]
    app.historico_sessao = [{"modo": core.MODO_SMURF, "main": "1", "smurfs": ["9"], "hora": "10:00"},
                            {"modo": MODO_TOXICIDADE, "main": "2", "smurfs": ["2"], "hora": "10:01"}]
    app._renderizar_registros()
    app._renderizar_historico()
    assert len(app.lista_links.controls) == 1 and len(app.lista_links_tox.controls) == 1
    assert len(app.lista_sessao.controls) == 1 and len(app.lista_sessao_tox.controls) == 1
    # seletor alterna os painéis
    app.seletor_registros.selected = {"toxicidade"}
    app.seletor_registros.on_change(None)
    assert smurf.visible is False and tox.visible is True
    app.seletor_registros.selected = {"smurf"}
    app.seletor_registros.on_change(None)
    assert smurf.visible is True and tox.visible is False


def test_registro_salvo_de_toxicidade_guarda_nivel_e_prova(app_stub, monkeypatch):
    chamadas = []
    monkeypatch.setattr(gmain, "registrar_historico", lambda *a, **k: chamadas.append((a, k)) or True)
    app = gmain.GargaApp(app_stub)
    app._ev_registro_salvo("123", "Toxicidade", "Punida", {"nivel": "3", "prova": "https://p/x"})
    app._ev_registro_salvo("456", "Smurf", "Banida")
    tox, smurf = app.historico_permanente
    assert tox["nivel"] == "3" and tox["prova"] == "https://p/x" and "nivel" not in smurf
    assert chamadas == []   # a nuvem é gravada pelo motor (com todo o contexto), não mais por este evento da tela


def test_punicao_de_toxicidade_nao_entra_no_placar_de_smurf():
    from types import SimpleNamespace
    assert core.INFO_TOX_PUNICAO["conta"] is None and core.INFO_TOX_BAN["conta"] is None
    eventos = []
    falso = SimpleNamespace(stats={"smurfs": 0, "principais": 0}, admin_id="1", fila=SimpleNamespace(put=eventos.append),
                            smurfs_executadas=[], prova="https://p/y", _nivel=lambda alvo: "4",
                            _historico_nuvem=lambda alvo, info: None)
    core.GargaEnforcer._registrar(falso, "999", core.INFO_TOX_PUNICAO)
    core.GargaEnforcer._registrar(falso, "998", core.INFO_TOX_BAN)
    assert falso.stats == {"smurfs": 0, "principais": 0}
    salvos = [e for e in eventos if e[0] == "registro_salvo"]
    assert salvos[0] == ("registro_salvo", "999", "Toxicidade", "Punida", {"nivel": "4", "prova": "https://p/y"})
    assert salvos[1][4]["nivel"] == "ban"


# --- Ban por Smurf: principal opcional e sem punição ---

def _enforcer(**k):
    base = dict(modo=MODO_SMURF, main_id="", smurfs_ids=["222"], obs_principal="", obs_smurfs="", admin_id="9",
                nivel_punicao="2 (10 dias)", main_inativa=False, fila_eventos=None, evento_login=None, invisivel=False)
    base.update(k)
    return core.GargaEnforcer(**base)


def _tipos(plano):
    return [(alvo, [a["tipo"] for a in acoes]) for alvo, acoes, _ in plano]


def test_a_smurf_com_principal_pune_as_duas_contas():
    # mesmo que alguém peça para não punir, o tipo "Ban por Smurf" sempre pune a principal informada
    for k in ({}, {"punir_principal": False}):
        plano = _enforcer(main_id="111", **k)._montar_plano()
        assert _tipos(plano) == [("222", ["ban"]), ("111", ["punicao"])]
        assert plano[0][2] is core.INFO_SMURF and plano[1][2] is core.INFO_PRINCIPAL
        assert plano[1][1][0]["reason"] == core.MOTIVO_SMURF_ID
        assert f"{core.GC_LINK_PUBLICO}/player/111" in plano[0][1][0]["nota"]


def test_b_smurf_sem_punicao_com_principal_e_um_ban_e_uma_observacao_sem_punicao():
    assert core.MODO_SMURF_SEM_PUNICAO != MODO_SMURF
    # mesmo pedindo punir_principal=True, neste tipo a principal nunca é punida
    plano = _enforcer(modo=core.MODO_SMURF_SEM_PUNICAO, main_id="111", punir_principal=True)._montar_plano()
    assert _tipos(plano) == [("222", ["ban"]), ("111", ["observacao"])]
    assert plano[0][2] is core.INFO_SMURF_SEM_PUNICAO and plano[0][2]["registro"] != core.INFO_SMURF["registro"]
    assert plano[1][2] is core.INFO_PRINCIPAL_OBS and plano[1][2]["conta"] is None  # fora do placar de punições
    assert plano[1][1][0]["texto"] == (
        f"Conta secundária: {core.GC_LINK_PUBLICO}/player/222 (sem punição na principal por conta do tempo)")
    assert f"{core.GC_LINK_PUBLICO}/player/111" in plano[0][1][0]["nota"]
    assert sum(a["tipo"] == "punicao" for _, ac, _ in plano for a in ac) == 0


def test_c_motor_sem_principal_so_bane_a_secundaria_caminho_oculto_da_tela():
    # caminho mantido no motor, mas a tela exige os dois IDs (ver teste da tela)
    for modo in (MODO_SMURF, core.MODO_SMURF_SEM_PUNICAO):
        plano = _enforcer(modo=modo)._montar_plano()
        assert _tipos(plano) == [("222", ["ban"])], modo
        assert "Conta principal" not in plano[0][1][0]["nota"]


def test_tela_smurf_exige_principal_e_secundaria_nos_dois_tipos(app_stub):
    app = gmain.GargaApp(app_stub)
    app.txt_admin_id.value = "42"
    avisos = []
    app._toast = lambda msg, tipo="info": avisos.append(msg)
    for modo in (MODO_SMURF, core.MODO_SMURF_SEM_PUNICAO):
        app.cb_modo.value = modo
        app._on_mudar_modo()
        # falta a principal -> bloqueia e diz qual campo faltou
        app.txt_main_id.value, app.txt_smurfs.value = "", "222222"
        assert app._ler_config_banimento() is None and "principal" in avisos[-1].lower(), modo
        # principal inválida
        app.txt_main_id.value = "lixo"
        assert app._ler_config_banimento() is None and "inválido" in avisos[-1].lower(), modo
        # falta a secundária
        app.txt_main_id.value, app.txt_smurfs.value = "111111", ""
        assert app._ler_config_banimento() is None and "secundária" in avisos[-1].lower(), modo
        # os dois preenchidos
        app.txt_smurfs.value = "222222"
        cfg, resumo = app._ler_config_banimento()
        assert cfg["main_id"] == "111111" and cfg["smurfs_ids"] == ["222222"], modo
    # sem punição: o enforcer não pune a principal; normal: pune (nível visível); a diferença está no seletor
    assert cfg["modo"] == core.MODO_SMURF_SEM_PUNICAO and cfg["punir_principal"] is False and "SEM punição" in resumo[0]
    assert app.col_nivel.visible is False and app.chk_main_inativa.visible is False
    app.cb_modo.value = MODO_SMURF
    app._on_mudar_modo()
    cfg, resumo = app._ler_config_banimento()
    assert cfg["punir_principal"] is True and "cartão" in resumo[0] and app.col_nivel.visible is True
    assert [t[0] for t in TIPOS][:2] == [MODO_SMURF, core.MODO_SMURF_SEM_PUNICAO]


def _ev(v):
    from types import SimpleNamespace
    return SimpleNamespace(data=v)


def test_observacao_abre_pelo_mouse_com_folga_antes_de_fechar(app_stub):
    import time
    app = gmain.GargaApp(app_stub)
    for revela, caixa in ((app.revela_pri, app.box_obs_pri), (app.revela_smu, app.box_obs_smu),
                          (app.revela_comp, app.box_obs_comp)):
        assert revela.botao in revela.linha(80).controls and caixa.height == 0
        assert revela.botao.height == revela.principal.height == 80   # botão acompanha a altura do campo
        revela.ATRASO_FECHAR = 0.15
        revela.ao_hover_botao(_ev("true"))
        assert caixa.height == revela.ALTURA and caixa.opacity == 1
        revela.ao_hover_botao(_ev("false"))                    # tira o mouse do botão...
        assert caixa.height == revela.ALTURA                   # ...mas a caixa espera (dá para descer devagar)
        revela.ao_hover_caixa(_ev("true"))                     # chegou na caixa a tempo: não fecha
        time.sleep(0.3)
        assert caixa.height == revela.ALTURA
        revela.ao_hover_caixa(_ev("false"))
        assert caixa.height == revela.ALTURA                   # ainda na folga
        time.sleep(0.35)
        assert caixa.height == 0 and caixa.opacity == 0        # passou a folga sem voltar: recolhe
        revela.fechar()


def test_clique_fixa_a_observacao_e_outro_clique_recolhe(app_stub):
    app = gmain.GargaApp(app_stub)
    revela, caixa = app.revela_pri, app.box_obs_pri
    revela.ATRASO_FECHAR = 0
    revela.ao_hover_botao(_ev("true"))
    revela.ao_clicar_botao()                                   # clique: fixa
    revela.ao_hover_botao(_ev("false"))                        # mouse sai: continua aberta
    assert revela.fixo and caixa.height == revela.ALTURA
    revela.ao_hover_botao(_ev("true"))
    revela.ao_clicar_botao()                                   # clica de novo, com o mouse em cima: recolhe na hora
    assert not revela.fixo and caixa.height == 0


def test_com_texto_recolhida_o_botao_fica_com_contorno_branco(app_stub):
    app = gmain.GargaApp(app_stub)
    revela, caixa = app.revela_smu, app.box_obs_smu
    revela.ATRASO_FECHAR = 0
    revela.ao_clicar_botao()                                   # fixa e escreve
    revela.obs.value = "pedido do jogador"
    revela.atualizar()
    assert caixa.height == revela.ALTURA and revela.botao.bgcolor is None   # aberta: sem destaque
    revela.ao_clicar_botao()                                   # recolhe com texto escrito
    assert caixa.height == 0
    assert revela.botao.border.top.color == gmain.C.WHITE and revela.botao.border.top.width == 2
    assert revela.seta.color == gmain.C.WHITE and revela.botao.bgcolor is not None   # contorno branco + fundo claro
    revela.obs.value = ""
    revela.atualizar()
    assert revela.botao.border.top.width == 1 and revela.botao.bgcolor is None          # sem texto: botão normal
    revela.fechar()


# --- histórico em nuvem: quem fez o quê em quem ---
@pytest.fixture
def nuvem(monkeypatch):
    from modulos.garga import nucleo
    gravados = []
    monkeypatch.setattr(nucleo, "registrar_historico",
                        lambda tipo, alvo, status="", admin_id="", payload_extra=None:
                        gravados.append(dict(tipo=tipo, alvo=alvo, status=status, admin_id=admin_id, **(payload_extra or {}))))
    return gravados


def _executar_registro(enf, plano_idx=None):
    """Roda `_registrar` de cada passo do plano, como o motor faz depois de aplicar na plataforma."""
    from types import SimpleNamespace
    enf.fila = SimpleNamespace(put=lambda ev: None)
    for alvo, _acoes, info in enf._montar_plano():
        core.GargaEnforcer._registrar(enf, alvo, info)


def test_nuvem_smurf_com_principal_registra_ban_da_secundaria_e_punicao_da_principal(nuvem, monkeypatch):
    monkeypatch.setattr(core, "update_local_score", lambda *a: (0, 0))
    enf = _enforcer(main_id="111", admin_id="42", nivel_punicao="3 (30 dias)")
    _executar_registro(enf)
    sec, pri = nuvem
    assert (sec["tipo"], sec["alvo"], sec["status"], sec["admin_id"], sec["acao"]) == ("Smurf", "222", "Banida", "42", "ban")
    assert sec["principal"] == "111" and sec["principal_punida"] is True and "nivel" not in sec
    assert (pri["tipo"], pri["alvo"], pri["status"], pri["acao"], pri["nivel"]) == ("Principal", "111", "Punida", "cartao", "3")
    assert pri["secundarias"] == ["222"] and pri["punida"] is True and pri["modo"] == core.MODO_SMURF


def test_nuvem_smurf_sem_punicao_registra_ban_e_observacao_sem_nivel(nuvem, monkeypatch):
    monkeypatch.setattr(core, "update_local_score", lambda *a: (0, 0))
    enf = _enforcer(modo=core.MODO_SMURF_SEM_PUNICAO, main_id="111", admin_id="42")
    _executar_registro(enf)
    sec, pri = nuvem
    assert (sec["tipo"], sec["acao"], sec["principal_punida"]) == ("Smurf (sem punição)", "ban", False)
    assert (pri["tipo"], pri["status"], pri["acao"], pri["punida"]) == ("Principal (observação)", "Observada", "observacao", False)
    assert "nivel" not in pri and pri["secundarias"] == ["222"]       # observação: nenhum cartão


def test_nuvem_toxicidade_da_analise_leva_report_partida_reportante_nivel_e_quem_operou(nuvem):
    enf = core.GargaEnforcer(
        modo=core.MODO_TOXICIDADE, main_id="", smurfs_ids=["7", "8"], obs_principal="", obs_smurfs="", admin_id="42",
        nivel_punicao="2", main_inativa=False, fila_eventos=None, evento_login=None, invisivel=True,
        nivel_por_alvo={"7": "3", "8": core.NIVEL_BAN}, prova="https://youtu.be/x",
        toxicidade={"motivo_id": "5", "descricao": "d", "partida_id": "999", "partida_txt": "999",
                    "reportante_id": "55", "reportante_txt": "55"},
        contexto={"origem": "analise", "report_id": "186033", "staff": "Celso"})
    _executar_registro(enf)
    cartao, ban = nuvem
    assert (cartao["tipo"], cartao["alvo"], cartao["status"], cartao["nivel"], cartao["acao"]) == ("Toxicidade", "7", "Punida", "3", "cartao")
    assert (ban["status"], ban["nivel"], ban["acao"]) == ("Banida", "ban", "ban")
    for r in (cartao, ban):
        assert (r["origem"], r["report_id"], r["staff"], r["partida"], r["reportante"], r["prova"], r["admin_id"]) ==             ("analise", "186033", "Celso", "999", "55", "https://youtu.be/x", "42")
    assert cartao["motivo_id"] == "5"


def test_nuvem_falha_ao_gravar_nunca_derruba_o_motor(monkeypatch):
    from modulos.garga import nucleo
    monkeypatch.setattr(nucleo, "registrar_historico", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("sem rede")))
    enf = _enforcer(main_id="111")
    core.GargaEnforcer._historico_nuvem(enf, "222", core.INFO_SMURF)   # não levanta


def test_menu_abre_cada_tipo_e_inversao_fica_dentro_de_smurf(app_stub):
    vs = {v.id: v for v in visoes.criar_visoes(app_stub, None)}
    app = CRIADOS[-1]
    seletor = app.cb_modo
    assert [r.controls[0].value for r in seletor.opcoes.content.controls] == [
        MODO_SMURF, core.MODO_SMURF_SEM_PUNICAO, core.MODO_INVERSAO]
    for vid, modo, quadro in (("garga.toxicidade", MODO_TOXICIDADE, app.frame_tox), ("garga.alerta", MODO_ALERTA, app.frame_alerta),
                              ("garga.compartilhamento", core.MODO_COMPARTILHAMENTO, app.frame_comp),
                              ("garga.enforcement", MODO_SMURF, app.frame_smurf)):
        vs[vid].ao_mostrar()
        assert seletor.value == modo and quadro.visible is True, vid
        assert seletor.opcoes.visible is (vid == "garga.enforcement")


def test_toda_opcao_tem_explicacao_e_mantem_o_valor_do_motor(app_stub):
    visoes.criar_visoes(app_stub, None)
    app = CRIADOS[-1]
    assert all(nome.strip() and explicacao.strip() for _, nome, explicacao in TIPOS)
    assert len({nome for _, nome, _ in TIPOS}) == len(TIPOS)
    for modo, _, explicacao in TIPOS:
        app.cb_modo.value = modo
        assert app.cb_modo.explicacao.value == explicacao
    app.cb_modo.value = MODO_SMURF
    chamadas = []
    app.cb_modo.on_change = lambda: chamadas.append(app.cb_modo.value)
    app.cb_modo.ir_para("Toxicidade")
    app.cb_modo.ir_para("Toxicidade")   # abrir de novo o escolhido não refaz a tela
    assert chamadas == [MODO_TOXICIDADE] and app.cb_modo.value == "Toxicidade"
    assert nome_do_tipo(core.MODO_SMURF_SEM_PUNICAO) == "Smurf sem punir a principal"
    assert nome_do_tipo("Modo antigo") == "Modo antigo"


def test_tipo_desconhecido_nao_muda_o_que_vai_executar(app_stub):
    visoes.criar_visoes(app_stub, None)
    seletor = CRIADOS[-1].cb_modo
    with pytest.raises(StopIteration):
        seletor.value = core.MODO_RESULTADO
    assert seletor.value == MODO_SMURF


def test_voltar_para_smurf_mantem_a_opcao_escolhida(app_stub):
    visoes.criar_visoes(app_stub, None)
    seletor = CRIADOS[-1].cb_modo
    seletor.opcoes.value = core.MODO_INVERSAO
    seletor._mudou_opcao(None)
    seletor.ir_para("Alerta")
    seletor.ir_para("Smurf")
    assert seletor.value == core.MODO_INVERSAO and CRIADOS[-1].frame_inv.visible is True


def test_trocar_categoria_abre_os_campos_do_tipo(app_stub):
    visoes.criar_visoes(app_stub, None)
    app = CRIADOS[-1]
    app.cb_modo.ir_para("Toxicidade")
    assert app.frame_tox.visible and app.bloco_jogadores.visible and not app.frame_smurf.visible
    assert app.linhas_tox[0]["dd"].visible and app.btn_banir.text == "APLICAR PUNIÇÃO"
    assert any(o.key == "ban" and o.text == "Ban permanente" for o in app.linhas_tox[0]["dd"].options)


def _app_alerta(app_stub):
    visoes.criar_visoes(app_stub, None)
    app = CRIADOS[-1]
    app.cb_modo.ir_para("Alerta")
    app.dd_alerta.value = "denuncia_ok"
    app.txt_alerta_ids.value = "123456"
    return app


def test_edicao_do_alerta_vai_para_o_envio_e_nao_muda_o_texto_padrao(app_stub):
    app = _app_alerta(app_stub)
    original = dict(gmain.ALERTAS[0])
    assert app._salvar_mensagem(" Título novo ", "Texto novo\n") is True
    cfg, resumo = app._ler_config_banimento()
    assert cfg["toxicidade"]["assunto"] == "Título novo" and cfg["toxicidade"]["texto"] == "Texto novo"
    assert "editada" in resumo[0] and "Assunto: Título novo" in resumo and "Texto: Texto novo" in resumo
    assert gmain.ALERTAS[0] == original and "editada" in app.btn_ver_alerta.text


def test_sem_edicao_o_alerta_sai_com_o_texto_padrao(app_stub):
    app = _app_alerta(app_stub)
    cfg, resumo = app._ler_config_banimento()
    assert cfg["toxicidade"]["assunto"] == gmain.ALERTAS[0]["assunto"] and cfg["toxicidade"]["texto"] == gmain.ALERTAS[0]["texto"]
    assert "editada" not in resumo[0] and not any(linha.startswith("Texto:") for linha in resumo)


def test_edicao_do_alerta_exige_titulo_e_texto_e_igual_ao_padrao_nao_conta(app_stub):
    app = _app_alerta(app_stub)
    assert app._salvar_mensagem("", "x") is False and app._salvar_mensagem("x", "  ") is False
    assert app._mensagem_editada is None
    assert app._salvar_mensagem(gmain.ALERTAS[0]["assunto"], gmain.ALERTAS[0]["texto"]) is True
    assert app._mensagem_editada is None


def test_edicao_do_alerta_some_ao_trocar_de_tipo_e_depois_do_envio(app_stub):
    app = _app_alerta(app_stub)
    app._salvar_mensagem("A", "B")
    app.dd_alerta.value = "padrao"
    app._mudou_alerta()
    assert app._mensagem_editada is None and app._alerta_escolhido()["assunto"] == gmain.ALERTAS[2]["assunto"]
    app._salvar_mensagem("A", "B")
    app._limpar_campos(MODO_ALERTA)
    assert app._mensagem_editada is None and app.btn_ver_alerta.text == gmain.TXT_VER_ALERTA


def test_botao_ver_mensagem_mostra_titulo_e_texto_do_tipo_escolhido(app_stub):
    app = _app_alerta(app_stub)
    abertos = []
    app.page.open = abertos.append
    app._abrir_mensagem_alerta()
    campos = [c for c in abertos[0].content.controls if isinstance(c, ft.TextField)]
    assert [c.value for c in campos] == [gmain.ALERTAS[0]["assunto"], gmain.ALERTAS[0]["texto"]]


def test_tipo_nao_troca_com_a_punicao_rodando(app_stub, monkeypatch):
    vs = {v.id: v for v in visoes.criar_visoes(app_stub, None)}
    app = CRIADOS[-1]
    app.cb_modo.ir_para("Smurf")
    assert app.cb_modo.value in (MODO_SMURF, core.MODO_SMURF_SEM_PUNICAO)
    antes = app.cb_modo.value
    monkeypatch.setattr(app, "ocupado_enforcement", lambda: True)
    app.cb_modo.travado = app.ocupado_enforcement
    avisos = []
    app.cb_modo.ao_bloquear = lambda: avisos.append(1)
    vs["garga.toxicidade"].ao_mostrar()                 # menu lateral no meio da punição
    app.cb_modo._mudou_opcao(None)
    assert app.cb_modo.value == antes and app.frame_smurf.visible and avisos
    monkeypatch.setattr(app, "ocupado_enforcement", lambda: False)
    app.cb_modo.travado = app.ocupado_enforcement
    vs["garga.toxicidade"].ao_mostrar()
    assert app.cb_modo.value == MODO_TOXICIDADE


def test_seletor_ligado_ao_robo_da_punicao(app_stub):
    visoes.criar_visoes(app_stub, None)
    app = CRIADOS[-1]
    assert app.cb_modo.travado == app.ocupado_enforcement and callable(app.cb_modo.ao_bloquear)


def test_menu_bloqueado_volta_para_o_item_do_tipo_em_execucao(app_stub, monkeypatch):
    navegados = []
    ctx = SimpleNamespace(navegar=navegados.append)
    vs = {v.id: v for v in visoes.criar_visoes(app_stub, ctx)}
    app = CRIADOS[-1]
    vs["garga.enforcement"].ao_mostrar()
    monkeypatch.setattr(app, "ocupado_enforcement", lambda: True)
    app.cb_modo.travado = app.ocupado_enforcement
    vs["garga.alerta"].ao_mostrar()
    assert navegados == ["garga.enforcement"] and app.frame_smurf.visible


def test_toxicidade_sem_partida_e_aceita_e_partida_errada_nao(app_stub):
    app = gmain.GargaApp(app_stub)
    app.txt_admin_id.value = "42"
    app.cb_modo.value = MODO_TOXICIDADE
    app._on_mudar_modo()
    app.txt_prova.value = "https://prova"
    app.txt_reportante.value = "2705272"
    app.dd_motivo.value = app.dd_motivo.options[0].key
    app.txt_descricao.value = "xingou"
    app.linhas_tox[0]["txt"].value = "https://beta.gamersclub.com.br/player/2766875"
    app.linhas_tox[0]["dd"].value = app.linhas_tox[0]["dd"].options[0].key
    app.txt_partida.value = ""
    cfg, resumo = app._ler_config_banimento()
    assert cfg["toxicidade"]["partida_id"] == "" and cfg["toxicidade"]["partida_txt"] == ""
    assert any("sem partida" in str(r) for r in resumo)
    app.txt_partida.value = "https://gamersclub.com.br/lobby/partida/12345678"
    cfg, _ = app._ler_config_banimento()
    assert cfg["toxicidade"]["partida_id"] == "12345678"
    app.txt_partida.value = "sem número"
    assert app._ler_config_banimento() is None


# ------------------------------------------------------------------ Banir: confirmação extra e um robô só
def _app_banir(app_stub, monkeypatch):
    app = gmain.GargaApp(app_stub)
    iniciados, avisos = [], []
    monkeypatch.setattr(app, "_ler_config_banimento", lambda: ({"modo": MODO_SMURF, "prova": ""}, ["resumo"]))
    monkeypatch.setattr(app, "_toast", lambda msg, tipo="info": avisos.append(msg))

    def iniciar(cfg):
        iniciados.append(cfg)
        app._enforcer = SimpleNamespace(is_alive=lambda: True)
    monkeypatch.setattr(app, "_iniciar_enforcement", iniciar)
    return app, iniciados, avisos


def _abrir_confirmacao(app):
    """Clica em Banir e devolve (diálogo, caixa "Entendo", botão Executar)."""
    app._on_banir()
    dlg = app.page.abertos[-1]
    return dlg, dlg.content.controls[-1], dlg.actions[1]


def _confirmar(ciente, botao):
    ciente.value = True
    ciente.on_change(None)
    botao.on_click(None)


def test_banir_so_abre_a_confirmacao_e_executa_depois_do_aceite(app_stub, monkeypatch):
    app, iniciados, _ = _app_banir(app_stub, monkeypatch)
    _, ciente, botao = _abrir_confirmacao(app)
    assert iniciados == [] and botao.text == "Executar" and botao.disabled is True and ciente.value is False
    ciente.value = True
    ciente.on_change(None)
    assert botao.disabled is False and iniciados == []          # marcar a caixa ainda não executa
    botao.on_click(None)
    assert len(iniciados) == 1


def test_cancelar_a_confirmacao_nao_executa(app_stub, monkeypatch):
    app, iniciados, _ = _app_banir(app_stub, monkeypatch)
    dlg, _, _ = _abrir_confirmacao(app)
    dlg.actions[0].on_click(None)
    assert iniciados == []


def test_banir_com_punicao_rodando_nao_abre_confirmacao(app_stub, monkeypatch):
    app, iniciados, avisos = _app_banir(app_stub, monkeypatch)
    app._enforcer = SimpleNamespace(is_alive=lambda: True)
    app._on_banir()
    assert iniciados == [] and app.page.abertos == [] and "rodando" in avisos[-1]


def test_confirmar_com_punicao_que_comecou_depois_nao_inicia_outra(app_stub, monkeypatch):
    app, iniciados, avisos = _app_banir(app_stub, monkeypatch)
    _, ciente, botao = _abrir_confirmacao(app)
    app._enforcer = SimpleNamespace(is_alive=lambda: True)
    _confirmar(ciente, botao)
    assert iniciados == [] and "rodando" in avisos[-1]


def test_executar_duas_vezes_nao_repete_nem_depois_de_o_robo_terminar(app_stub, monkeypatch):
    app, iniciados, _ = _app_banir(app_stub, monkeypatch)
    _, ciente, botao = _abrir_confirmacao(app)
    _confirmar(ciente, botao)
    app._enforcer = None                                        # o robô já terminou: só o uso único segura
    botao.on_click(None)
    assert len(iniciados) == 1


def test_confirmacao_antiga_empilhada_nao_executa(app_stub, monkeypatch):
    """Duplo clique em Banir abre dois diálogos: só o mais novo vale, e o de baixo não pune de novo."""
    app, iniciados, _ = _app_banir(app_stub, monkeypatch)
    _, ciente1, botao1 = _abrir_confirmacao(app)
    _, ciente2, botao2 = _abrir_confirmacao(app)
    _confirmar(ciente2, botao2)
    app._enforcer = None
    _confirmar(ciente1, botao1)
    assert len(iniciados) == 1


def test_duplo_clique_no_meio_da_partida_do_robo_nao_inicia_outro(app_stub, monkeypatch):
    """O segundo clique chega enquanto o primeiro ainda está montando o robô (o `_enforcer` ainda não existe)."""
    app, iniciados, _ = _app_banir(app_stub, monkeypatch)
    inicio = app._iniciar_enforcement
    _, ciente, botao = _abrir_confirmacao(app)

    def iniciar_com_segundo_clique(cfg):
        monkeypatch.setattr(app, "_iniciar_enforcement", inicio)
        _, c2, b2 = _abrir_confirmacao(app)                     # até uma confirmação nova, no meio, não passa
        _confirmar(c2, b2)
        inicio(cfg)
    monkeypatch.setattr(app, "_iniciar_enforcement", iniciar_com_segundo_clique)
    _confirmar(ciente, botao)
    assert len(iniciados) == 1


def test_formulario_invalido_nao_abre_confirmacao_e_o_clique_seguinte_funciona(app_stub, monkeypatch):
    app, iniciados, _ = _app_banir(app_stub, monkeypatch)
    monkeypatch.setattr(app, "_ler_config_banimento", lambda: None)
    app._on_banir()
    assert iniciados == [] and app.page.abertos == []
    monkeypatch.setattr(app, "_ler_config_banimento", lambda: ({"modo": MODO_SMURF, "prova": ""}, []))
    _, ciente, botao = _abrir_confirmacao(app)
    _confirmar(ciente, botao)
    assert len(iniciados) == 1


def test_a_trava_e_solta_se_o_inicio_do_robo_falhar(app_stub, monkeypatch):
    app, iniciados, _ = _app_banir(app_stub, monkeypatch)
    inicio = app._iniciar_enforcement

    def falhar(cfg):
        raise RuntimeError("falhou")
    monkeypatch.setattr(app, "_iniciar_enforcement", falhar)
    _, ciente, botao = _abrir_confirmacao(app)
    with pytest.raises(RuntimeError):
        _confirmar(ciente, botao)
    monkeypatch.setattr(app, "_iniciar_enforcement", inicio)
    _, ciente, botao = _abrir_confirmacao(app)
    _confirmar(ciente, botao)
    assert len(iniciados) == 1
