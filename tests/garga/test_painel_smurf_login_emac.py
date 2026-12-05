"""Painel de Smurf: com a sessão do EMAC caída, a janela do navegador aparece e o robô ESPERA o staff entrar.

Antes o navegador do Painel abria invisível, o EMAC pedia login e a busca só falhava com "entre pelo Scanner". Regras:
- a janela é mostrada na espera e escondida de novo ao entrar (modo fantasma);
- durante a espera NADA é recarregado (navegar derruba o login, como na verificação em duas etapas);
- fora do site do EMAC (Google, Steam, "verifique no celular") conta como ainda entrando;
- cancelar, prazo esgotado e janela fechada não leem nada."""
import pytest

from modulos.garga import core
from modulos.garga.painel_smurf import coletor

PAINEL = "https://ac.gcsys.ws/panel/smurfs"
LOGIN_EMAC = "https://ac.gcsys.ws/login"
GOOGLE = "https://accounts.google.com/v3/signin/challenge/dp"      # sem "login" nem "auth" na URL


class Pagina:
    """Segue um roteiro de URLs: cada leitura do estado avança um passo (a última se repete)."""

    def __init__(self, roteiro, fecha_no_passo=None):
        self.roteiro, self.i, self.gets, self.fecha_no_passo = list(roteiro), 0, [], fecha_no_passo
        self.url = roteiro[0]
        self.texto = "painel"

    def goto(self, url, **_):
        self.gets.append(url)
        # ao reabrir o painel depois de logar, a sessão vale; se ainda não logou, o EMAC manda ao login
        self.url = PAINEL if self.i >= len(self.roteiro) - 1 and self.roteiro[-1] == PAINEL else self.url

    def avancar(self):
        if self.fecha_no_passo is not None and self.i == self.fecha_no_passo:
            raise RuntimeError("Target page, context or browser has been closed")
        self.i = min(self.i + 1, len(self.roteiro) - 1)
        self.url = self.roteiro[self.i]


class Estado:
    def __init__(self):
        import threading
        self.cancelar = threading.Event()
        self.mensagens = []

    def atualizar(self, **campos):
        if "mensagem" in campos:
            self.mensagens.append(campos["mensagem"])


class CoreFalso:
    NavegadorFechado = core.NavegadorFechado
    _parece_fechamento = staticmethod(core._parece_fechamento)
    _precisa_login = staticmethod(core._precisa_login)

    def __init__(self, pagina):
        self.pagina, self.chamadas = pagina, []

    def _estado_sync(self, pagina):
        return (pagina.texto, "painel", pagina.url.lower())

    def _mostrar_janela_sync(self, pagina):
        self.chamadas.append("mostrar")

    def _ocultar_janela_sync(self, pagina):
        self.chamadas.append("ocultar")


def rodar(pagina, estado=None, invisivel=True, espera_max=600, ao_dormir=None):
    c, estado = CoreFalso(pagina), estado or Estado()
    passos = {"n": 0}

    def dormir(_):
        passos["n"] += 1
        if ao_dormir:
            ao_dormir(passos["n"])
        pagina.avancar()

    t = {"v": 0.0}

    def agora():
        t["v"] += 1.0
        return t["v"]

    coletor.garantir_login_emac(c, pagina, estado, invisivel=invisivel, espera_max=espera_max, passo=2.0,
                                dormir=dormir, agora=agora)
    return c, estado, passos["n"]


def test_sessao_valida_nao_mostra_janela_nem_espera():
    p = Pagina([PAINEL])
    c, estado, esperas = rodar(p)
    assert c.chamadas == [] and esperas == 0 and p.gets == [coletor.URL_PAINEL]


def test_pediu_login_mostra_a_janela_espera_e_esconde_ao_entrar():
    p = Pagina([LOGIN_EMAC, LOGIN_EMAC, LOGIN_EMAC, PAINEL])
    c, estado, esperas = rodar(p)
    assert c.chamadas == ["mostrar", "ocultar"] and esperas == 5     # entrou + 2 leituras seguidas de confirmação
    assert any("pediu login" in m for m in estado.mensagens)


def test_nao_recarrega_a_pagina_enquanto_o_staff_entra():
    p = Pagina([LOGIN_EMAC, LOGIN_EMAC, LOGIN_EMAC, LOGIN_EMAC, PAINEL])
    rodar(p)
    # um goto para abrir e um para confirmar depois de logar: nenhum no meio da espera
    assert p.gets == [coletor.URL_PAINEL, coletor.URL_PAINEL]


def test_verificacao_do_celular_no_google_nao_encerra_a_espera():
    # a tela do Google não tem "login" nem "auth" na URL: sem checar o host o robô acharia que já entrou
    assert core._precisa_login("verifique", GOOGLE, "verifique no celular") is False   # o gatilho do bug
    p = Pagina([LOGIN_EMAC, GOOGLE, GOOGLE, GOOGLE, PAINEL])
    c, estado, esperas = rodar(p)
    assert esperas == 6 and c.chamadas == ["mostrar", "ocultar"] and len(p.gets) == 2


def test_pagina_de_passagem_que_parece_logada_por_um_instante_nao_encerra_a_espera():
    """No teste real (05/12) a volta do login pelo Steam passou por uma página do EMAC que não pedia login por 1 leitura e
    depois voltou ao login: dar por logado ali fazia a leitura falhar. Só 3 leituras seguidas valem."""
    p = Pagina([LOGIN_EMAC, PAINEL, LOGIN_EMAC, LOGIN_EMAC, PAINEL])
    c, estado, esperas = rodar(p)
    assert esperas == 6 and c.chamadas == ["mostrar", "ocultar"]


def test_fora_do_modo_fantasma_nao_mexe_na_janela_ao_final():
    p = Pagina([LOGIN_EMAC, PAINEL])
    c, _e, _n = rodar(p, invisivel=False)
    assert c.chamadas == ["mostrar"]


def test_cancelar_esconde_a_janela_e_nao_navega_mais():
    p, estado = Pagina([LOGIN_EMAC] * 10), Estado()
    c = CoreFalso(p)
    with pytest.raises(coletor.BuscaCancelada):
        coletor.garantir_login_emac(c, p, estado, True, 600, 2.0, lambda _s: estado.cancelar.set(), lambda: 0.0)
    assert c.chamadas == ["mostrar", "ocultar"]
    assert p.gets == [coletor.URL_PAINEL]       # só a abertura: depois do cancelar nada é carregado


def test_prazo_esgotado_vira_permission_error_e_esconde_a_janela():
    p = Pagina([LOGIN_EMAC] * 50)
    c = CoreFalso(p)
    with pytest.raises(PermissionError):
        coletor.garantir_login_emac(c, p, Estado(), True, 5, 2.0, lambda _s: p.avancar(), iter(range(0, 1000, 2)).__next__)
    assert c.chamadas == ["mostrar", "ocultar"]


def test_janela_fechada_pelo_usuario_nao_fica_esperando():
    p = Pagina([LOGIN_EMAC] * 5, fecha_no_passo=1)

    class CoreFecha(CoreFalso):
        def _estado_sync(self, pagina):
            if pagina.i >= 1:
                raise RuntimeError("Target page, context or browser has been closed")
            return super()._estado_sync(pagina)

    c = CoreFecha(p)
    with pytest.raises(core.NavegadorFechado):
        coletor.garantir_login_emac(c, p, Estado(), True, 600, 2.0, lambda _s: p.avancar(), lambda: 0.0)


def test_entrou_mas_a_sessao_nao_vale_ao_confirmar():
    class PaginaTeimosa(Pagina):
        def goto(self, url, **_):
            self.gets.append(url)
            self.url = LOGIN_EMAC if len(self.gets) >= 2 else self.url

    p = PaginaTeimosa([LOGIN_EMAC, PAINEL])
    with pytest.raises(PermissionError):
        rodar(p)
