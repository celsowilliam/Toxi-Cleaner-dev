"""Login com a conta da GC e o portão por pessoa. Servidor falso, cofre de teste: nada sai deste PC."""
import json
import threading
import urllib.parse
import urllib.request

import pytest

from app_unico import acesso, config
from app_unico.contrato import ErroDeRota, carregar_secoes
from toxigarga_core.cofre.segredos import CofreSegredos
from toxigarga_core.history import conta as contas
from toxigarga_core.history.erros import ErroTemporario

URL = "https://teste.supabase.co"


class Servidor:
    def __init__(self):
        self.pedidos, self.fora, self.email = [], False, "fulano@gamersclub.com.br"
        self.acesso = {"ok": True, "email": self.email, "dono": False, "principal": False, "funcoes": ["punir"]}
        self.status_rpc = 200

    def __call__(self, metodo, url, cab, corpo, prazo):
        if self.fora:
            raise ErroTemporario("sem rede")
        self.pedidos.append((url.replace(URL, ""), cab["Authorization"], json.loads(corpo)))
        if "/auth/v1/token" in url:
            return 200, json.dumps({"access_token": "tok", "refresh_token": "ren", "expires_in": 3600, "user": {"email": self.email}})
        return self.status_rpc, json.dumps(self.acesso)


@pytest.fixture
def mundo(tmp_path):
    agora = [1000.0]
    servidor = Servidor()
    cofre = CofreSegredos(tmp_path / "s.dat", proteger=lambda b: b, desproteger=lambda b: b)
    conta = contas.Conta(cofre=cofre, servidor=lambda: (URL, "anon"), transporte=servidor, agora=lambda: agora[0], porta=0)
    return conta, servidor, agora


def _entrar(conta, errado=False):
    def abrir(url):
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
        assert q["provider"] == ["google"] and q["code_challenge_method"] == ["s256"]
        volta = q["redirect_to"][0]

        def navegador():
            if errado:
                try:
                    urllib.request.urlopen(volta.rsplit("/", 1)[0] + "/outro?code=intruso", timeout=5)
                except OSError:
                    pass
            urllib.request.urlopen(volta + "?code=abc", timeout=5).read()

        threading.Thread(target=navegador, daemon=True).start()

    conta.entrar(abrir=abrir, espera=10)


def test_entrar_com_pkce_so_aceita_a_volta_certa(mundo):
    conta, servidor, _ = mundo
    _entrar(conta, errado=True)
    assert conta.email() == servidor.email
    corpo = servidor.pedidos[0][2]
    assert corpo["auth_code"] == "abc" and len(corpo["code_verifier"]) >= 43


def test_conta_de_fora_do_dominio_nao_fica(mundo):
    conta, servidor, _ = mundo
    servidor.email = "x@gmail.com"
    with pytest.raises(contas.ErroConta, match="conta_fora_do_dominio"):
        _entrar(conta)
    assert conta.email() == "" and conta.token() is None


def test_acao_real_nunca_usa_a_copia_e_leitura_vale_12h(mundo):
    conta, servidor, agora = mundo
    _entrar(conta)
    assert conta.acesso(ao_vivo=True)["funcoes"] == ["punir"]
    servidor.fora = True
    assert conta.acesso(ao_vivo=True) is None
    assert conta.acesso(ao_vivo=False)["funcoes"] == ["punir"]
    agora[0] -= 10                                   # relógio voltado
    assert conta.acesso(ao_vivo=False) is None
    agora[0] += contas.VALIDADE_CACHE_S + 100
    assert conta.acesso(ao_vivo=False) is None


def test_removido_no_servidor_perde_tambem_a_copia(mundo):
    conta, servidor, _ = mundo
    _entrar(conta)
    conta.acesso(ao_vivo=True)
    servidor.acesso = {"ok": False, "erro": "acesso_negado"}
    assert conta.acesso(ao_vivo=False) is None
    servidor.fora = True
    assert conta.acesso(ao_vivo=False) is None


def test_sem_login_as_chamadas_da_equipe_seguem_com_a_chave_publica(mundo, monkeypatch):
    conta, _, _ = mundo
    assert contas.portador("anon") == "anon"
    monkeypatch.setattr(contas, "_ativa", conta)
    assert contas.portador("anon") == "anon"
    _entrar(conta)
    assert contas.portador("anon") == "tok"


class Falsa:
    def __init__(self, funcoes):
        self.funcoes, self.vivos = funcoes, []

    def acesso(self, ao_vivo):
        self.vivos.append(ao_vivo)
        return None if self.funcoes is None else {"funcoes": self.funcoes}


def test_desligado_nao_consulta_nada():
    assert config.BLOQUEIO_POR_PESSOA_LIGADO is False
    conta = Falsa(None)
    acesso.exigir("punir", "rascunho", {}, "ler", conta=conta)
    acesso.exigir("acao", "confirmar", {"tipo": "garga.punir"}, "agir", conta=conta)
    assert conta.vivos == []


@pytest.mark.parametrize("secao,corpo,funcoes,ok", [
    ("punir", {}, ["punir"], True), ("punir", {}, ["emac"], False), ("punir", {}, None, False),
    ("replay", {}, ["punir"], False), ("reports_semana", {}, ["report_jogo"], True),
    ("acao", {"tipo": "toxi.punir"}, ["limpar_toxi"], False), ("acao", {"tipo": "toxi.punir"}, ["punir"], True),
    ("acao", {"tipo": "desconhecido"}, ["punir"], False), ("secao_nova", {}, ["punir"], False), ("conta", {}, None, True),
])
def test_ligado_exige_a_funcao(monkeypatch, secao, corpo, funcoes, ok):
    monkeypatch.setattr(config, "BLOQUEIO_POR_PESSOA_LIGADO", True)
    chamar = lambda: acesso.exigir(secao, "x", corpo, "ler", conta=Falsa(funcoes))
    if ok:
        chamar()
    else:
        with pytest.raises(ErroDeRota):
            chamar()


def test_toda_secao_do_app_esta_no_portao():
    assert {s for s, _, _ in carregar_secoes().listar()} - set(acesso.SECOES) == set()


def test_sem_internet_com_o_token_vencido_a_leitura_segue_valendo(mundo):
    conta, servidor, agora = mundo
    _entrar(conta)
    conta.acesso(ao_vivo=True)
    agora[0] += 2 * 3600                             # o token (1 h) venceu
    servidor.fora = True
    assert conta.acesso(ao_vivo=False)["funcoes"] == ["punir"]
    assert conta.acesso(ao_vivo=True) is None


@pytest.mark.parametrize("original,funcoes,ok", [("garga.punir", ["punir"], True), ("garga.punir", ["limpar_toxi"], False),
                                                 ("toxi.resultado", ["limpar_toxi"], True), ("", ["punir"], False)])
def test_resolver_incerta_pede_a_funcao_da_acao_original(monkeypatch, original, funcoes, ok):
    monkeypatch.setattr(config, "BLOQUEIO_POR_PESSOA_LIGADO", True)
    monkeypatch.setattr(acesso, "pendencias", lambda: [{"id": 7, "tipo": original}] if original else [])
    chamar = lambda: acesso.exigir("acao", "confirmar", {"tipo": "registro.resolver", "id": 7}, "agir", conta=Falsa(funcoes))
    if ok:
        chamar()
    else:
        with pytest.raises(ErroDeRota):
            chamar()
