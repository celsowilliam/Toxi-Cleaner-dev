"""Login sozinho nas leituras (ordem do Celso, 30/11): a janela vem para a frente, o staff entra, a janela some e a mesma
leitura continua. O robô nunca digita nem clica. Navegador falso; nada na GC ou no EMAC."""
import contextlib
import threading
from types import SimpleNamespace as N

import pytest

from app_unico import caminho_garga as cg
from app_unico import caminho_novo
from app_unico import leitura_report as lr
from app_unico.secoes.nucleo import api as nucleo
from modulos.garga import core
from modulos.garga.painel_smurf import coletor, contas, leitor_cruzamento, leitor_par, navegador, partidas
from toxigarga_core.seguranca import login

ALVO = "https://beta.gamersclub.com.br/admins/membros/view/111"
STEAM = "76561198000000001"


class Pagina:
    """Pede login até o "staff" entrar (depois de `passos` esperas). Qualquer ação na página é registrada."""

    def __init__(self, passos=2, urls=("https://gamersclub.com.br/auth/login",)):
        self.passos, self.url, self.urls = passos, "about:blank", list(urls)
        self.logado, self.eventos, self.vistos = False, [], []

    def goto(self, url, **_):
        self.eventos.append(("goto", url))
        self.url = url if self.logado else self.urls[0]

    def wait_for_timeout(self, _ms):
        self.vistos.append(login.aguardando())
        self.passos -= 1
        if self.passos <= 0:
            self.logado, self.url = True, "https://beta.gamersclub.com.br/historico"
        elif len(self.urls) > 1:
            self.urls.pop(0)
            self.url = self.urls[0]

    def inner_text(self, *_a, **_k):
        return "ok"

    def title(self):
        return "gc"

    def click(self, *_a, **_k):
        raise AssertionError("o robô não clica no login")

    fill = type_ = click


@pytest.fixture
def janela(monkeypatch):
    trilha = []
    monkeypatch.setattr(core, "_mostrar_janela_sync", lambda p: trilha.append("mostrar"))
    monkeypatch.setattr(core, "_ocultar_janela_sync", lambda p: trilha.append("esconder"))
    monkeypatch.setattr(core, "_estado_sync", lambda p, *a: ("ok", "gc", p.url.lower()))
    return trilha


def test_mostra_espera_esconde_e_volta_ao_alvo_sem_agir(janela):
    pagina = Pagina()
    pagina.goto(ALVO)
    core.esperar_login_na_janela(pagina, ALVO)
    assert janela == ["mostrar", "esconder"] and pagina.url == ALVO
    assert pagina.vistos and all(pagina.vistos) and not login.aguardando()
    assert [e[0] for e in pagina.eventos] == ["goto", "goto"]


@pytest.mark.parametrize("no_meio", ["https://steamcommunity.com/openid/x", "https://accounts.google.com/device",
                                     "https://beta.gamersclub.com.br/2fa"])
def test_fora_da_gc_ou_na_verificacao_continua_esperando(janela, no_meio):
    pagina = Pagina(passos=3, urls=("https://gamersclub.com.br/auth/login", no_meio))
    pagina.goto(ALVO)
    core.esperar_login_na_janela(pagina, ALVO)
    assert pagina.passos <= 0 and len(pagina.vistos) == 3


def test_sem_login_no_prazo_esconde_e_desiste(janela):
    pagina = Pagina(passos=10 ** 6)
    pagina.goto(ALVO)
    relogio = iter(range(0, 10 ** 6, 100))
    with pytest.raises(login.LoginNaoFeito):
        core.esperar_login_na_janela(pagina, ALVO, agora=lambda: next(relogio))
    assert janela == ["mostrar", "esconder"] and not login.aguardando()
    assert nucleo.login({}) == {"aguardando": False}


def test_janela_fechada_para_na_hora(janela, monkeypatch):
    pagina = Pagina(passos=10 ** 6)
    pagina.goto(ALVO)
    monkeypatch.setattr(core, "_estado_sync", lambda p, *a: (_ for _ in ()).throw(RuntimeError("Target closed")))
    with pytest.raises(core.NavegadorFechado):
        core.esperar_login_na_janela(pagina, ALVO)


def test_a_tela_ve_o_aviso_enquanto_espera():
    assert nucleo.login({}) == {"aguardando": False}
    with login.em_espera():
        assert nucleo.login({}) == {"aguardando": True}
    assert nucleo.login({}) == {"aguardando": False}


# ----------------------------------------------------------------- Analisar
def test_o_analisar_abre_fora_da_tela_pede_login_e_continua(janela, monkeypatch):
    texto = "ANALISANDO REPORT ID 100\nJogadores reportados\nJogador: 111 - um\nResultado da analise:\nSalvar"
    pagina = Pagina()
    pagina.inner_text = lambda *a, **k: texto if pagina.logado else "sign in"
    pagina.locator = lambda s: N(count=lambda: 1)

    @contextlib.contextmanager
    def sessao():
        yield N(pages=[pagina])

    monkeypatch.setattr(lr, "_sessao", sessao)
    monkeypatch.setattr(core, "_pagina_em_login", lambda p: not p.logado)
    lida = lr._ler_no_navegador("100")
    assert lida.numero == "100" and lida.situacao == "pendente" and janela == ["mostrar", "esconder"]


@pytest.mark.parametrize("modulo", [lr, caminho_novo])
def test_as_leituras_abrem_a_janela_fora_da_tela(modulo):
    codigo = open(modulo.__file__, encoding="utf-8").read()
    assert "_args_navegador(True)" in codigo and "_args_navegador(False)" not in codigo


# ----------------------------------------------------------------- Smurf: ficha, Comparar e partidas
def ficha(onde=None):
    return {"emac": {"gc_id": "111", "nick": "n"}, "admin": None if onde else {}, "perfil_publico": {},
            "erros": {onde: "login"} if onde else {}, "steam64": STEAM}


@pytest.fixture
def smurf(monkeypatch):
    pedidos = []
    aberto = N(pagina=lambda: "pagina", login_ok=True)
    monkeypatch.setattr(navegador.sessao, "executar", lambda f, **k: f(aberto))
    monkeypatch.setattr(leitor_par, "pedir_login", lambda core_, a, p, onde, f, e, i=True: pedidos.append(onde))
    leitor_par.limpar_cache()
    yield pedidos
    leitor_par.limpar_cache()


@pytest.mark.parametrize("onde", ["admin", "emac"])
def test_a_ficha_que_cai_no_login_pede_e_le_de_novo(monkeypatch, smurf, onde):
    lidas = [ficha(onde), ficha()]
    monkeypatch.setattr(contas, "ler_conta", lambda p, s: lidas.pop(0))
    estado = leitor_par.EstadoPar()
    leitor_par.LeitorPar(1, [STEAM], estado).run()
    assert smurf == [onde] and lidas == [] and estado.foto()["estado"] == "pronto"


def test_id_da_gc_que_pede_login_tambem_continua(monkeypatch, smurf):
    vezes = []

    def resolver(pagina, gc):
        vezes.append(gc)
        if len(vezes) == 1:
            raise contas.Falha("login")
        return STEAM

    monkeypatch.setattr(contas, "resolver_steam", resolver)
    monkeypatch.setattr(contas, "ler_conta", lambda p, s: ficha())
    estado = leitor_par.EstadoPar()
    leitor_par.LeitorPar(None, ["gc:111"], estado).run()
    assert smurf == ["admin"] and vezes == ["111", "111"] and estado.foto()["estado"] == "pronto"


def test_ninguem_entrou_a_leitura_para_com_erro(monkeypatch, smurf):
    def falha(*a, **k):
        raise PermissionError("login")

    monkeypatch.setattr(leitor_par, "pedir_login", falha)
    monkeypatch.setattr(contas, "ler_conta", lambda p, s: ficha("admin"))
    estado = leitor_par.EstadoPar()
    leitor_par.LeitorPar(1, [STEAM], estado).run()
    assert estado.foto()["estado"] == "erro" and "entrou" in estado.foto()["mensagem"]


def test_pedir_login_do_admin_abre_a_pagina_do_membro_e_so_espera_se_pedir(janela, monkeypatch):
    pagina = Pagina()
    monkeypatch.setattr(core, "_pagina_em_login", lambda p: not p.logado)
    estado = leitor_par.EstadoPar()
    leitor_par.pedir_login(core, N(login_ok=True), pagina, "admin", ficha(), estado)
    assert pagina.eventos[0] == ("goto", f"{core.GC_BASE}/admins/membros/view/111") and janela == ["mostrar", "esconder"]
    janela.clear()
    leitor_par.pedir_login(core, N(login_ok=True), pagina, "admin", ficha(), estado)        # já logado
    assert janela == []


@pytest.mark.parametrize("motivo", ["login", "redirecionado"])
def test_as_partidas_pedem_login_e_recomecam(monkeypatch, smurf, motivo):
    vezes = []

    def cruzar(pagina, ler, cruza, gcs, meses, estado):
        vezes.append(1)
        if len(vezes) == 1:
            raise partidas.Falha(motivo)
        estado.atualizar(estado="pronto", mensagem="", resultado={})

    monkeypatch.setattr(leitor_cruzamento, "cruzar_contas", cruzar)
    estado = leitor_cruzamento.EstadoCruzamento()
    leitor_cruzamento.LeitorCruzamento([STEAM], ["111"], 4, estado).run()
    assert smurf == ["admin"] and len(vezes) == 2 and estado.foto()["estado"] == "pronto"


# ----------------------------------------------------------------- Punir
@pytest.fixture
def punir(monkeypatch):
    pedidos = []

    @contextlib.contextmanager
    def sessao():
        yield N(pages=["pagina"])

    monkeypatch.setattr(caminho_novo, "_sessao_leitura", sessao)
    monkeypatch.setattr(leitor_par, "pedir_login", lambda core_, a, p, onde, f, e, i=True: pedidos.append(onde))
    return pedidos


@pytest.mark.parametrize("onde", ["admin", "emac"])
def test_punir_le_as_contas_depois_do_login(monkeypatch, punir, onde):
    lidas = [ficha(onde), ficha()]
    lidas[1]["admin"] = {"banido": False}
    monkeypatch.setattr(contas, "ler_conta", lambda p, s: lidas.pop(0))
    r = cg._ler_contas_real([STEAM])
    assert punir == [onde] and r[STEAM] == {"id": "111", "nick": "n", "banido": False, "steam": STEAM}


def test_punir_que_continua_no_login_nao_devolve_conta(monkeypatch, punir):
    monkeypatch.setattr(contas, "ler_conta", lambda p, s: ficha("admin"))
    with pytest.raises(cg.ContaNaoLida) as e:
        cg._ler_contas_real([STEAM])
    assert e.value.codigo == "login" and punir == ["admin"]


def test_conferencia_na_hora_tambem_pede_login(monkeypatch, punir):
    vezes = []

    def abrir(pagina, url, gc):
        vezes.append(url)
        if len(vezes) == 1:
            raise contas.Falha("login")

    monkeypatch.setattr(contas, "_abrir", abrir)
    monkeypatch.setattr(core, "_id_do_perfil_aberto", lambda p: "111")
    monkeypatch.setattr(contas, "ban_do_admin", lambda d: {"banido": False})

    @contextlib.contextmanager
    def sessao():
        yield N(pages=[N(evaluate=lambda js: {})])

    monkeypatch.setattr(caminho_novo, "_sessao_leitura", sessao)
    assert cg._conferir_real(["111"]) == {"111": {"id": "111", "banido": False}}
    assert punir == ["admin"] and len(vezes) == 2


def test_o_scanner_marca_o_aviso_no_laco_dele():
    import inspect
    codigo = inspect.getsource(core.GargaWorker._aguardar_login)
    assert "em_espera()" in codigo and "__exit__" in codigo and "_ocultar_janela" in codigo
    assert coletor and threading
