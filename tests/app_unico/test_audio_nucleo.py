"""Áudio de uma seção pelo núcleo (regra B): o servidor liga o índice nas seções e põe a `url` com o token `arquivo` na resposta."""
import os
import re
import socket
import time

import pytest

from app_unico.arquivos import IndiceArquivos
from app_unico.contrato import Registro, carregar_secoes
from app_unico.secoes.smurf_voz import adaptador
from app_unico.secoes.smurf_voz import api as voz
from app_unico.servidor import Servidor
from app_unico.tokens import Tokens

CMP = "smurf_00000001"
GC_A, GC_B = "1001001", "1001002"
CONTEUDO = bytes(range(256)) * 20


def _porta():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


class ReplayFalso:
    """O mínimo do `smurf.py` que `rota_audio` usa."""
    VALIDADE, LISTADAS, INICIAIS, MAX_JOGADORES = 7200, 3, 2, 4
    VENCIDA = "Passou dos 7 dias"

    def __init__(self, pasta):
        self.PASTA = str(pasta)
        self.dados = {CMP: {"id": CMP, "criada": time.time(), "usada": time.time(),
                            "perfis": [{"gc": GC_A, "estado": "pronta", "msg": "", "audio": "", "partidas": []},
                                       {"gc": GC_B, "estado": "pronta", "msg": "", "audio": "", "partidas": []}]}}

    def valido(self, cmp):
        return bool(re.fullmatch(r"smurf_[0-9a-f]{8}", str(cmp)))

    def ler(self, cmp):
        if cmp not in self.dados:
            raise FileNotFoundError
        return dict(self.dados[cmp])

    def caminho_audio(self, cmp, gc, nome):
        if not (self.valido(cmp) and str(gc).isdigit() and re.fullmatch(r"\d{5,}|perfil", str(nome))):
            return None
        return os.path.join(self.PASTA, cmp, str(gc), f"{nome}.mp3")


@pytest.fixture
def montagem(tmp_path, relogio):
    raiz = tmp_path / "arquivos"
    pasta_voz = raiz / "smurf_voz"
    (pasta_voz / CMP / GC_A).mkdir(parents=True)
    (pasta_voz / CMP / GC_A / "9000001.mp3").write_bytes(CONTEUDO)
    falso = ReplayFalso(pasta_voz)
    adaptador.definir_replay(falso)
    tokens = Tokens(agora=relogio)
    srv = Servidor(_porta(), carregar_secoes(), tokens, IndiceArquivos(str(raiz)), pasta_estatico=str(tmp_path / "sem_build"))
    srv.iniciar()
    yield srv, tokens, falso
    srv.parar()
    adaptador.definir_replay(None)
    voz.definir_indice(None)


@pytest.fixture
def cliente(montagem):
    srv, tokens, _ = montagem
    import http.client
    import json
    sessao = tokens.trocar_chave(tokens.nova_abertura())[0]

    def pedir(metodo, caminho, corpo=None, token=sessao, cab=None):
        c = http.client.HTTPConnection("127.0.0.1", srv.porta, timeout=10)
        h = {"Host": srv.host_exato}
        if metodo == "POST":
            h.update({"Origin": srv.origem_exata, "Content-Type": "application/json"})
        if token:
            h["Authorization"] = "Bearer " + token
        h.update(cab or {})
        c.request(metodo, caminho, json.dumps(corpo) if corpo is not None else None, h)
        r = c.getresponse()
        dados = r.read()
        saida = (r.status, {k.lower(): v for k, v in r.getheaders()}, dados)
        c.close()
        return saida
    return pedir


def _audio(cliente, **extra):
    s, _, corpo = cliente("POST", "/api/smurf_voz/audio", {"comparacao": CMP, "letra": "A", "nome": "9000001", **extra})
    import json
    return s, json.loads(corpo.decode())


# ---------------------------------------------------------------------------- o gancho
def test_o_servidor_liga_o_indice_nas_secoes_que_pedem(montagem):
    srv, _, _ = montagem
    assert voz._indice is srv.indice                                  # antes dava 503 `arquivos_indisponiveis`


def test_secao_sem_gancho_e_ignorada_e_secao_que_quebra_nao_derruba_as_outras(tmp_path):
    chamadas = []
    reg = Registro()
    ok = type("M", (), {"definir_indice": staticmethod(lambda i: chamadas.append(i))})
    quebra = type("M", (), {"definir_indice": staticmethod(lambda i: 1 / 0)})
    sem = type("M", (), {})
    reg.modulos.update({"boa": ok, "ruim": quebra, "sem": sem})
    indice = IndiceArquivos(str(tmp_path))
    assert reg.ligar_indice(indice) == ["boa"] and chamadas == [indice]


# ---------------------------------------------------------------------------- a rota de áudio de ponta a ponta
def test_audio_devolve_url_com_token_do_caso_e_toca(cliente):
    status, r = _audio(cliente)
    assert status == 200 and r["caso"] == CMP and r["url"].startswith("/arquivo/" + r["arquivo"] + "?t=") and r["expira_em"] > 0
    assert "mp3" not in r["arquivo"] and GC_A not in r["arquivo"] and "\\" not in r["url"]
    s, cab, corpo = cliente("GET", r["url"], token=None)
    assert s == 200 and corpo == CONTEUDO and cab["content-type"] == "audio/mpeg" and "content-disposition" not in cab
    assert cab["x-content-type-options"] == "nosniff" and "sandbox" in cab["content-security-policy"]


def test_audio_aceita_range_para_o_player(cliente):
    _, r = _audio(cliente)
    s, cab, corpo = cliente("GET", r["url"], token=None, cab={"Range": "bytes=100-199"})
    assert s == 206 and corpo == CONTEUDO[100:200] and cab["content-range"] == f"bytes 100-199/{len(CONTEUDO)}"


def test_token_do_audio_nao_abre_arquivo_de_outro_caso(montagem, cliente):
    srv, tokens, _ = montagem
    _, r = _audio(cliente)
    outro = srv.indice.registrar(os.path.join(srv.indice._raiz, "smurf_voz", CMP, GC_A, "9000001.mp3"), "smurf_00000002", "audio/mpeg")
    token = r["url"].split("?t=")[1]
    assert cliente("GET", f"/arquivo/{outro}?t={token}", token=None)[0] == 403


def test_token_do_audio_vence_em_10_minutos(montagem, cliente, relogio):
    _, r = _audio(cliente)
    relogio.avancar(601)
    assert cliente("GET", r["url"], token=None)[0] == 401


def test_o_front_pede_de_novo_e_ganha_token_novo(cliente):
    _, a = _audio(cliente)
    _, b = _audio(cliente)
    assert a["url"].split("?t=")[1] != b["url"].split("?t=")[1]
    assert cliente("GET", b["url"], token=None)[0] == 200


def test_sem_sessao_nao_ha_url(cliente):
    s, _, corpo = cliente("POST", "/api/smurf_voz/audio", {"comparacao": CMP, "letra": "A", "nome": "9000001"}, token=None)
    assert s == 401 and b"url" not in corpo


def test_audio_que_nao_existe_ou_de_letra_errada_nao_ganha_url(cliente):
    s, r = _audio(cliente, nome="9000002")
    assert s == 404 and "url" not in r
    s, r = _audio(cliente, letra="B")
    assert s == 404 and "url" not in r
    s, r = _audio(cliente, nome="../../x")
    assert s == 400 and "url" not in r


def test_caminho_que_o_front_manda_nunca_vira_arquivo(cliente):
    for nome in ("..\\..\\Windows\\win.ini", "C:\\Windows\\win.ini", "../smurf_00000002/x"):
        s, r = _audio(cliente, nome=nome)
        assert s in (400, 404) and "url" not in r


# ---------------------------------------------------------------------------- a regra do núcleo (qualquer seção)
def test_so_ganha_url_arquivo_que_existe_no_indice_e_e_do_mesmo_caso(tmp_path, relogio):
    raiz = tmp_path / "a"
    raiz.mkdir()
    (raiz / "x.mp3").write_bytes(b"abc")
    indice = IndiceArquivos(str(raiz))
    real = indice.registrar(str(raiz / "x.mp3"), "caso-1", "audio/mpeg")
    reg = Registro()
    reg.adicionar("t", ler={
        "certo": lambda p: {"arquivo": real, "caso": "caso-1"},
        "outro_caso": lambda p: {"arquivo": real, "caso": "caso-2"},
        "inventado": lambda p: {"arquivo": "idInexistente123456", "caso": "caso-1"},
        "sem_caso": lambda p: {"arquivo": real},
        "tipo_ruim": lambda p: {"arquivo": 7, "caso": ["caso-1"]},
    })
    tokens = Tokens(agora=relogio)
    srv = Servidor(_porta(), reg, tokens, indice, pasta_estatico=str(tmp_path / "x"))
    srv.iniciar()
    try:
        import http.client
        import json
        sess = tokens.trocar_chave(tokens.nova_abertura())[0]

        def post(rota):
            c = http.client.HTTPConnection("127.0.0.1", srv.porta, timeout=10)
            c.request("POST", f"/api/t/{rota}", "{}", {"Host": srv.host_exato, "Origin": srv.origem_exata,
                                                       "Content-Type": "application/json", "Authorization": "Bearer " + sess})
            return json.loads(c.getresponse().read().decode())
        assert "url" in post("certo")
        for rota in ("outro_caso", "inventado", "sem_caso", "tipo_ruim"):
            assert "url" not in post(rota), rota
    finally:
        srv.parar()
