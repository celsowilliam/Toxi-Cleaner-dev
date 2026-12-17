"""Fixtures do app único: servidor real em 127.0.0.1 numa porta livre (a 8770 fixa só vale no app de verdade)."""
import http.client
import json
import socket
import types

import pytest

from app_unico.arquivos import IndiceArquivos
from app_unico.contrato import Registro
from app_unico.servidor import Servidor
from app_unico.tokens import Tokens

STEAM_FALSO = "76561198000000001"


def porta_livre_qualquer() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


class Relogio:
    def __init__(self, t=1_000_000.0):
        self.t = t

    def __call__(self):
        return self.t

    def avancar(self, s):
        self.t += s


@pytest.fixture(autouse=True)
def _nunca_acao_real(monkeypatch):
    """Com o 8c ligado, nenhum teste daqui abre o navegador do app nem roda o motor de punição de verdade."""
    def proibido(*a, **k):
        raise AssertionError("teste tentou abrir o navegador ou rodar o motor real")

    from app_unico import caminho_novo
    from modulos.garga import core

    monkeypatch.setattr(caminho_novo, "_sessao_leitura", proibido)
    monkeypatch.setattr(core.GargaEnforcer, "_abrir", proibido)      # o único jeito de o motor abrir o navegador


@pytest.fixture(autouse=True)
def _conclusoes_so_locais(monkeypatch, tmp_path_factory):
    """Nenhum teste grava as conclusões reais deste PC nem fala com a equipe."""
    from app_unico import conclusoes
    monkeypatch.setattr(conclusoes, "_pasta", str(tmp_path_factory.mktemp("conclusoes")))
    monkeypatch.setattr(conclusoes, "_criar_cliente", lambda: None)


@pytest.fixture(autouse=True)
def _guardados_em_pasta_de_teste(monkeypatch, tmp_path_factory):
    """Nenhum teste lê nem grava o cache real de reports deste PC."""
    from app_unico import guardados
    monkeypatch.setattr(guardados, "_pasta", str(tmp_path_factory.mktemp("guardados")))


@pytest.fixture(autouse=True)
def _presenca_nunca_na_nuvem(monkeypatch):
    """Nenhum teste daqui fala com a nuvem da equipe: sem cliente de mentira passado de propósito, é "não deu para saber"."""
    from toxigarga_core.history import presenca

    monkeypatch.setattr(presenca, "_cliente_padrao", lambda: None)


@pytest.fixture(autouse=True)
def _planilha_sem_janela_nem_vigia(monkeypatch):
    """Nenhum teste abre janela do Windows nem fica olhando o Replay de verdade."""
    from app_unico import avisos_planilha
    monkeypatch.setattr(avisos_planilha, "mostrar_janela", lambda *a: None)
    monkeypatch.setattr(avisos_planilha, "vigiar", lambda: None)
    from app_unico import pedido_veredito
    monkeypatch.setattr(pedido_veredito, "iniciar", lambda: None)


@pytest.fixture
def relogio():
    return Relogio()


@pytest.fixture
def chamadas():
    return []


@pytest.fixture
def registro(chamadas):
    reg = Registro()

    def ler_eco(params):
        chamadas.append(("ler", dict(params)))
        return {"eco": params.get("x", 0)}

    def ler_quebra(params):
        raise RuntimeError(f"página falsa com {STEAM_FALSO} e fulano@exemplo.test")

    def ler_nao_dict(params):
        return [1, 2]

    def acao_real(params):
        chamadas.append(("agir", dict(params)))           # NUNCA pode ser chamada no passo 0
        return {"ok": True}

    reg.adicionar("teste", ler={"eco": ler_eco, "quebra": ler_quebra, "lista": ler_nao_dict}, agir={"punir": acao_real})
    return reg


@pytest.fixture
def tokens(relogio):
    return Tokens(agora=relogio)


@pytest.fixture
def pasta_arquivos(tmp_path):
    p = tmp_path / "arquivos"
    p.mkdir()
    return p


@pytest.fixture
def indice(pasta_arquivos):
    return IndiceArquivos(str(pasta_arquivos))


@pytest.fixture
def app(registro, tokens, indice, tmp_path):
    estatico = tmp_path / "estatico_vazio"          # sem index.html: cai no placeholder
    estatico.mkdir()
    porta = porta_livre_qualquer()
    srv = Servidor(porta, registro, tokens, indice, pasta_estatico=str(estatico))
    srv.iniciar()
    yield srv
    srv.parar()


@pytest.fixture
def sessao(app, tokens):
    """Token `ler` já trocado pela chave de abertura."""
    chave = tokens.nova_abertura()
    token, _ = tokens.trocar_chave(chave)
    return token


class Resposta:
    def __init__(self, status, cab, corpo):
        self.status, self.cab, self.corpo = status, {k.lower(): v for k, v in cab}, corpo

    def json(self):
        return json.loads(self.corpo.decode("utf-8"))


@pytest.fixture
def pedir(app):
    def _pedir(metodo, caminho, corpo=None, host="auto", origem="auto", token=None, tipo="application/json",
               cabecalhos=None, bruto=None, content_length="auto"):
        conn = http.client.HTTPConnection("127.0.0.1", app.porta, timeout=10)
        h = {}
        h["Host"] = app.host_exato if host == "auto" else host
        if origem == "auto":
            if metodo == "POST":
                h["Origin"] = app.origem_exata
        elif origem is not None:
            h["Origin"] = origem
        if token:
            h["Authorization"] = "Bearer " + token
        if tipo and metodo in ("POST", "PUT"):
            h["Content-Type"] = tipo
        h.update(cabecalhos or {})
        dados = bruto if bruto is not None else (json.dumps(corpo).encode() if corpo is not None else None)
        if dados is not None and content_length == "auto":
            h["Content-Length"] = str(len(dados))
        elif content_length not in ("auto", None):
            h["Content-Length"] = str(content_length)
        conn.putrequest(metodo, caminho, skip_host=True, skip_accept_encoding=True)
        for k, v in h.items():
            conn.putheader(k, v)
        conn.endheaders(dados if dados is not None else None)
        r = conn.getresponse()
        res = Resposta(r.status, r.getheaders(), r.read())
        conn.close()
        return res
    return _pedir


@pytest.fixture(autouse=True)
def _sem_replay_de_verdade_nem_patch_no_processo(monkeypatch):
    """Abrir o app num teste não sobe o Replay real nem troca o `subprocess` do pytest."""
    from app_unico import replay_servidor, sem_console
    monkeypatch.setattr(replay_servidor, "iniciar", lambda: None)
    monkeypatch.setattr(sem_console, "aplicar", lambda: False)


@pytest.fixture(autouse=True)
def _sem_os_dados_reais_do_classico(monkeypatch, tmp_path):
    """Chamar o `main` num teste não aponta os dados para o ToxiBot de verdade."""
    from app_unico import __main__ as principal
    monkeypatch.setattr(principal, "PASTA_DO_CLASSICO", str(tmp_path / "sem_toxibot"))



@pytest.fixture(autouse=True)
def _sem_ler_nomes_antes(monkeypatch):
    """A leitura antecipada de nicks abre navegador: nos testes fica desligada."""
    from app_unico.secoes.limpar_toxi import api
    monkeypatch.setattr(api, "LER_NOMES_ANTES", False)
