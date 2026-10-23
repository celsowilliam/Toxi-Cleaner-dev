"""Aplicação real das punições da Análise: tradução do payload para o motor do Garga e fluxo do diálogo.
Motor falso: nunca abre navegador nem toca na plataforma."""
import threading

import flet as ft
import pytest

from modulos.garga import core
from modulos.toxi import aplicar_punicoes as ap, visoes
from modulos.toxi.toxi_flet import BotWorker  # noqa: F401  (garante o import do módulo da tela)
from tests.toxi.test_analisar_ui import DADOS, _achar, _esperar
from tests.toxi.test_nome_obrigatorio import PaginaFalsa, WorkerFalso


def _payload(**k):
    base = {"report_id": 10, "partida": "28066362", "motivo": "ANTIJOGO", "prova": "https://youtu.be/x",
            "descricao": "xingou", "motivo_id": "4", "reportante_id": "1412514", "aplicavel": True,
            "jogadores": [{"id": "111", "acao": 3}, {"id": "222", "acao": "ban"}, {"id": "333", "acao": "nada"},
                          {"id": "444", "acao": "alerta"}]}
    base.update(k)
    return base


def test_so_cartao_e_ban_sao_aplicados_nada_e_alerta_ficam_de_fora():
    assert ap.jogadores_aplicaveis(_payload()) == [("111", "3"), ("222", "ban")]
    assert ap.ignorados(_payload()) == [("333", "Nada"), ("444", "Alerta (envie pelo Garga)")]


def test_config_vira_toxicidade_do_garga_com_nivel_por_jogador():
    cfg = ap.montar_config(_payload(), admin_id="9")
    assert cfg["modo"] == core.MODO_TOXICIDADE and cfg["smurfs_ids"] == ["111", "222"]
    assert cfg["nivel_por_alvo"] == {"111": "3", "222": core.NIVEL_BAN} and cfg["prova"] == "https://youtu.be/x"
    assert cfg["toxicidade"]["motivo_id"] == "4" and cfg["toxicidade"]["partida_id"] == "28066362"
    assert cfg["toxicidade"]["reportante_id"] == "1412514" and cfg["admin_id"] == "9"
    # o motor monta o plano real: cartão para um, ban para o outro
    plano = core.GargaEnforcer(fila_eventos=None, evento_login=None, **cfg)._montar_plano()
    assert [(a, ac[0]["tipo"]) for a, ac, _ in plano] == [("111", "punicao"), ("222", "ban")]
    assert plano[0][1][0]["nivel"] == "3" and plano[0][1][0]["reason"] == "4" and plano[0][1][0]["partida"] == "28066362"
    assert plano[0][1][0]["nota"].startswith("https://youtu.be/x - xingou")


@pytest.mark.parametrize("mudar,msg", [
    ({"prova": ""}, "prova"),
    ({"motivo_id": ""}, "motivo"),
    ({"jogadores": [{"id": "1", "acao": "nada"}, {"id": "2", "acao": "alerta"}]}, "nenhum jogador"),
    ({"jogadores": [{"id": "1", "acao": 2}, {"id": "1", "acao": 3}]}, "repetido"),
])
def test_config_invalida_e_barrada_antes_de_abrir_qualquer_coisa(mudar, msg):
    with pytest.raises(ap.ErroAplicacao) as e:
        ap.montar_config(_payload(**mudar))
    assert msg in str(e.value).lower()


def test_ban_nao_exige_motivo():
    cfg = ap.montar_config(_payload(motivo_id="", jogadores=[{"id": "222", "acao": "ban"}]))
    assert cfg["nivel_por_alvo"] == {"222": core.NIVEL_BAN}


def test_executar_repassa_os_eventos_do_motor_e_nao_roda_se_invalido():
    class MotorFalso(threading.Thread):
        criados = []

        def __init__(self, fila_eventos, evento_login, **cfg):
            super().__init__(daemon=True)
            self.fila, self.cfg = fila_eventos, cfg
            MotorFalso.criados.append(self)

        def run(self):
            for jid in self.cfg["smurfs_ids"]:
                self.fila.put(("alvo", jid, "concluido", "Feito"))
            self.fila.put(("fim_ban", 1, 0, "Vários", []))

    vistos, pronto = [], threading.Event()
    ap.executar(_payload(), lambda ev: (vistos.append(ev), ev[0] == "fim_ban" and pronto.set()), enforcer_cls=MotorFalso)
    assert pronto.wait(3) and [e[0] for e in vistos] == ["alvo", "alvo", "fim_ban"]
    with pytest.raises(ap.ErroAplicacao):
        ap.executar(_payload(prova=""), lambda ev: None, enforcer_cls=MotorFalso)
    assert len(MotorFalso.criados) == 1   # a inválida nem chegou a criar o motor


# ---- diálogo da tela ----
@pytest.fixture
def toxi(monkeypatch):
    WorkerFalso.criados = []
    monkeypatch.setattr(visoes, "carregar_preferencias_usuario", lambda: {"nome": "Celso", "inicial": "Celso"})
    monkeypatch.setattr(visoes, "salvar_preferencias_usuario", lambda dados: None)
    monkeypatch.setattr(visoes, "carregar_config", lambda fila: {})
    monkeypatch.setattr(visoes, "BotWorker", WorkerFalso)
    monkeypatch.setattr(visoes, "ultima_limpeza_completa", lambda pasta, data: None)
    pagina = PaginaFalsa()
    t = visoes.construir(pagina)
    t.pagina = pagina
    t.iniciar_triagem(None)
    t.fila_eventos.put(("dados_report", 10, dict(DADOS)))
    t.fila_eventos.put(("resultado", 10, "válido ✅", "l", "", "5", "x", None))
    assert _esperar(lambda: 10 in t.paineis)
    p = t.paineis[10]
    p.definir_acao("24467", "2")
    p.definir_acao("235312", "ban")
    p.tf_prova.value = "https://youtu.be/x"
    p.recalcular()
    return t


def _botao(dlg, texto):
    return next(b for b in dlg.actions if getattr(b, "text", "") == texto)


def test_aplicar_so_depois_de_marcar_que_entendeu_e_so_com_clique(toxi, monkeypatch):
    chamadas = []
    monkeypatch.setattr(ap, "executar", lambda payload, ao_evento, admin_id="", enforcer_cls=None, invisivel=True, staff="": chamadas.append(payload))
    toxi.paineis[10].simular(None)
    dlg = toxi.pagina.abertos[-1]
    assert chamadas == [] and _botao(dlg, "Aplicar de verdade").disabled
    ciente = next(c for c in _achar(dlg.content, ft.Checkbox))
    ciente.value = True
    ciente.on_change(None)
    assert not _botao(dlg, "Aplicar de verdade").disabled and chamadas == []   # marcar não aplica
    _botao(dlg, "Aplicar de verdade").on_click(None)
    assert len(chamadas) == 1 and [j["acao"] for j in chamadas[0]["jogadores"]] == [2, "ban"]
    assert 10 not in toxi.analisados   # só conta como analisado quando terminar com sucesso


def test_sucesso_marca_analisado_e_falha_nao(toxi, monkeypatch):
    eventos = {}

    def falso(payload, ao_evento, admin_id="", enforcer_cls=None, invisivel=True, staff=""):
        eventos["cb"] = ao_evento

    monkeypatch.setattr(ap, "executar", falso)
    toxi.paineis[10].simular(None)
    dlg = toxi.pagina.abertos[-1]
    _botao(dlg, "Aplicar de verdade").on_click(None)
    cb = eventos["cb"]
    cb(("alvo", "24467", "concluido", "Feito"))
    cb(("alvo", "235312", "falhou", "Erro, ver logs"))
    cb(("fim_ban", 0, 0, "Vários", []))
    assert 10 not in toxi.analisados                      # um falhou: continua pendente para conferência
    assert [b.text for b in dlg.actions] == ["Fechar"]
    # segunda análise: tudo certo
    toxi.paineis[10].simular(None)
    dlg2 = toxi.pagina.abertos[-1]
    _botao(dlg2, "Aplicar de verdade").on_click(None)
    cb = eventos["cb"]
    cb(("alvo", "24467", "concluido", "Feito"))
    cb(("alvo", "235312", "concluido", "Feito"))
    cb(("fim_ban", 2, 0, "Vários", []))
    assert 10 in toxi.analisados


def test_so_simular_nao_chama_o_motor(toxi, monkeypatch):
    monkeypatch.setattr(ap, "executar", lambda *a, **k: pytest.fail("não deveria aplicar"))
    toxi.paineis[10].simular(None)
    _botao(toxi.pagina.abertos[-1], "Só simular").on_click(None)
    assert 10 in toxi.analisados


# ---- nick em tempo real: busca na chegada do report; falha vai para o log ----
class ServicoFalso:
    def __init__(self, resposta=None):
        self.pedidos, self.resposta, self.encerrado = [], resposta, 0

    def pedir(self, jid, entregar):
        self.pedidos.append(jid)
        if self.resposta is not None:
            entregar(self.resposta(jid))

    def encerrar(self, esperar=0):
        self.encerrado += 1


def _toxi_com_servico(monkeypatch, servico):
    WorkerFalso.criados = []
    monkeypatch.setattr(visoes, "carregar_preferencias_usuario", lambda: {"nome": "Celso", "inicial": "Celso"})
    monkeypatch.setattr(visoes, "salvar_preferencias_usuario", lambda dados: None)
    monkeypatch.setattr(visoes, "carregar_config", lambda fila: {})
    monkeypatch.setattr(visoes, "BotWorker", WorkerFalso)
    monkeypatch.setattr(visoes, "ultima_limpeza_completa", lambda pasta, data: None)
    monkeypatch.setattr(visoes.leitor_nick, "servico", servico)
    t = visoes.construir(PaginaFalsa())
    t.iniciar_triagem(None)
    return t


def test_nick_e_pedido_na_chegada_do_report_sem_clicar_em_nada(monkeypatch):
    servico = ServicoFalso()
    t = _toxi_com_servico(monkeypatch, servico)
    t.fila_eventos.put(("dados_report", 10, dict(DADOS, perfil_reportante="55")))
    assert _esperar(lambda: "55" in servico.pedidos)               # o reportante é pedido já na chegada (sem clique)
    t.fila_eventos.put(("resultado", 10, "Para analisar", "l", "", "5", "x", None))
    assert _esperar(lambda: 10 in t.paineis)
    assert servico.pedidos.count("55") >= 1 and "24467" not in servico.pedidos   # reportados já vinham com nick


def test_falha_na_leitura_do_nick_aparece_no_log_com_o_motivo(monkeypatch):
    servico = ServicoFalso(lambda jid: {"erro": "LeituraIndisponivel", "detalhe": "sessão expirada"})
    t = _toxi_com_servico(monkeypatch, servico)
    t.fila_eventos.put(("dados_report", 10, dict(DADOS, perfil_reportante="55")))
    t.fila_eventos.put(("resultado", 10, "Para analisar", "l", "", "5", "x", None))
    assert _esperar(lambda: 10 in t.paineis)
    assert _esperar(lambda: any("sessão expirada" in getattr(c, "value", "") for c in t.txt_logs.controls))


def test_aplicar_punicao_solta_o_navegador_do_nick_antes(monkeypatch):
    from modulos.toxi import leitor_nick
    soltou = []
    monkeypatch.setattr(leitor_nick.servico, "encerrar", lambda esperar=0: soltou.append(True))

    class Motor(threading.Thread):
        def __init__(self, fila_eventos, evento_login, **cfg):
            super().__init__(daemon=True)
            self.fila = fila_eventos

        def run(self):
            self.fila.put(("fim_ban", 0, 0, "Vários", []))

    ap.executar(_payload(), lambda ev: None, enforcer_cls=Motor)
    assert soltou == [True]


# ---- serviço de nick (navegador falso) ----
class _Pagina:
    pass


def _servico(nicks, ocioso=5.0, falha=None):
    from modulos.toxi.leitor_nick import ServicoNick
    registro = {"abertos": 0, "fechados": 0, "lidos": []}

    def abrir():
        registro["abertos"] += 1
        return type("S", (), {"pagina": _Pagina(), "fechar": lambda self: registro.__setitem__("fechados", registro["fechados"] + 1)})()

    def ler(sessao, jid):
        registro["lidos"].append(jid)
        if falha and falha(jid):
            raise RuntimeError("rede")
        return nicks.get(jid)

    return ServicoNick(abrir=abrir, ler=ler, ocioso=ocioso), registro


def _pedir(servico, jid):
    chegou = {}
    ev = threading.Event()
    servico.pedir(jid, lambda info: (chegou.update(info), ev.set()))
    return chegou, ev


def test_servico_reusa_um_navegador_cacheia_e_so_le_uma_vez():
    s, reg = _servico({"1": "Alfa", "2": "Beta"})
    a, ea = _pedir(s, "1")
    b, eb = _pedir(s, "2")
    assert ea.wait(3) and eb.wait(3)
    assert a == {"nick": "Alfa"} and b == {"nick": "Beta"} and reg["abertos"] == 1   # um navegador para todos
    c, ec = _pedir(s, "1")                                                           # cache: resposta imediata
    assert ec.is_set() and c == {"nick": "Alfa"} and reg["lidos"].count("1") == 1
    s.encerrar()
    assert reg["fechados"] == 1


def test_servico_atende_o_pedido_mais_recente_primeiro():
    import time
    s, reg = _servico({str(i): f"N{i}" for i in range(1, 6)})
    gate = threading.Event()
    original = s._ler

    def lento(sessao, jid):
        if jid == "1":
            gate.wait(2)          # segura o primeiro enquanto os outros entram na fila
        return original(sessao, jid)

    s._ler = lento
    _, e1 = _pedir(s, "1")
    time.sleep(0.2)
    esperas = [_pedir(s, str(i))[1] for i in (2, 3, 4, 5)]
    gate.set()
    assert e1.wait(3) and all(e.wait(3) for e in esperas)
    assert reg["lidos"] == ["1", "5", "4", "3", "2"]     # depois do primeiro, o mais recente passa na frente
    s.encerrar()


def test_servico_falha_nao_entra_no_cache_e_a_proxima_tentativa_funciona():
    estado = {"falhar": True}
    s, reg = _servico({"1": "Alfa"}, falha=lambda jid: estado["falhar"])
    r, e = _pedir(s, "1")
    assert e.wait(3) and r["erro"] == "RuntimeError" and "rede" in r["detalhe"] and s.em_cache("1") is None
    estado["falhar"] = False
    r2, e2 = _pedir(s, "1")
    assert e2.wait(3) and r2 == {"nick": "Alfa"} and reg["abertos"] == 2    # erro de navegador: fechou e reabriu
    s.encerrar()


def test_servico_fecha_o_navegador_sozinho_quando_fica_ocioso():
    import time
    s, reg = _servico({"1": "Alfa"}, ocioso=0.3)
    _, e = _pedir(s, "1")
    assert e.wait(3)
    for _ in range(30):
        if reg["fechados"] == 1:
            break
        time.sleep(0.1)
    assert reg["fechados"] == 1                      # devolveu o lock do Garga
    r, e2 = _pedir(s, "9")                           # um pedido novo reabre sem problema
    assert e2.wait(3) and reg["abertos"] == 2
    s.encerrar()


def test_servico_encerrar_avisa_quem_estava_esperando():
    s, reg = _servico({"1": "Alfa", "2": "Beta"})
    gate = threading.Event()
    original = s._ler
    s._ler = lambda sessao, jid: (gate.wait(2), original(sessao, jid))[1]
    r1, e1 = _pedir(s, "1")
    r2, e2 = _pedir(s, "2")
    threading.Timer(0.2, gate.set).start()
    s.encerrar()
    assert e1.wait(3) and e2.wait(3)
    assert sorted([r1.get("erro", "ok"), r2.get("erro", "ok")]) == ["Encerrado", "ok"]   # um terminou, o que esperava foi avisado
    assert reg["fechados"] == 1


def test_modo_fantasma_do_dialogo_chega_ao_motor(toxi, monkeypatch):
    recebidos = []
    monkeypatch.setattr(ap, "executar", lambda payload, ao_evento, admin_id="", enforcer_cls=None, invisivel=True, staff="":
                        recebidos.append(invisivel))
    toxi.paineis[10].simular(None)
    dlg = toxi.pagina.abertos[-1]
    fantasma = next(c for c in _achar(dlg.content, ft.Switch))
    assert fantasma.value is True                       # ligado por padrão: o navegador fica escondido
    _botao(dlg, "Aplicar de verdade").on_click(None)
    assert recebidos == [True]
    toxi.paineis[10].simular(None)
    dlg2 = toxi.pagina.abertos[-1]
    next(c for c in _achar(dlg2.content, ft.Switch)).value = False
    _botao(dlg2, "Aplicar de verdade").on_click(None)
    assert recebidos == [True, False]


def test_config_leva_o_modo_fantasma_ao_enforcer():
    assert ap.montar_config(_payload(), invisivel=True)["invisivel"] is True
    assert ap.montar_config(_payload())["invisivel"] is False
    assert "--window-position=-32000,-32000" in core._args_navegador(True)   # fantasma = janela fora da tela


def test_navegacao_do_motor_nao_espera_o_load_completo_nem_2_5s_fixos():
    import inspect
    fonte = inspect.getsource(core.GargaEnforcer._ir_para)
    assert 'wait_until="domcontentloaded"' in fonte and "ESPERA_ESTABILIZAR_INICIAL" in fonte
    assert core.ESPERA_ESTABILIZAR_INICIAL < 2500
    # o envio do ban/punição continua com a espera de 2 s depois do clique (não aborta o POST)
    assert "wait_for_timeout(2000)" in inspect.getsource(core.GargaEnforcer._aplicar_ban)
    assert "wait_for_timeout(2000)" in inspect.getsource(core._submeter_punicao)


# --- Aegis: validação de IDs e do link da prova ---
def _payload_ok(**extra):
    base = {"jogadores": [{"id": "123456", "acao": 1}], "prova": "https://exemplo.invalid/p", "motivo_id": "1"}
    base.update(extra)
    return base


def test_id_com_barra_ou_texto_e_recusado():
    import pytest
    from modulos.toxi import aplicar_punicoes as ap
    for ruim in ("12/../x", "12?x=1", "abc", ""):
        p = _payload_ok(jogadores=[{"id": ruim, "acao": "ban"}])
        with pytest.raises(ap.ErroAplicacao):
            ap.montar_config(p)


def test_prova_so_http_https():
    import pytest
    from modulos.toxi import aplicar_punicoes as ap
    for ruim in ("javascript:alert(1)", "file:///c:/x", "texto solto", "http://"):
        with pytest.raises(ap.ErroAplicacao):
            ap.montar_config(_payload_ok(prova=ruim, jogadores=[{"id": "123456", "acao": "ban"}]))
    assert ap.montar_config(_payload_ok(jogadores=[{"id": "123456", "acao": "ban"}]))["prova"].startswith("https://")


def test_partida_e_reportante_so_numeros():
    import pytest
    from modulos.toxi import aplicar_punicoes as ap
    with pytest.raises(ap.ErroAplicacao):
        ap.montar_config(_payload_ok(jogadores=[{"id": "123456", "acao": "ban"}], partida="9/../1"))
