"""Páginas do Replay em origem separada: só leitura, lista fechada, token por partida e as regras do inventário.

Usa os modelos HTML REAIS do Replay GC (se mudarem de um jeito que quebre a casca, estes testes avisam) e dados falsos.
"""
import base64
import datetime
import hashlib
import http.client
import json
import logging
import os
import re
import shutil
import subprocess
import time

import pytest

from app_unico.contrato import ErroDeRota
from app_unico.secoes.partida import api, leitura, paginas

PARTIDA, OUTRA = "9000001", "9000002"
SID = "76561198000000001"
HOSTIL = '</script><img src=x onerror="alert(1)">\u2028'
REPLAY_REAL = leitura.pasta_replay()
MODELOS = os.path.join(REPLAY_REAL, "replay_modelo")
pytestmark = pytest.mark.skipif(not os.path.isfile(os.path.join(MODELOS, "index.html")), reason="sem o Replay GC ao lado")


def envelhece(caminho, segundos=60):
    t = time.time() - segundos
    os.utime(caminho, (t, t))


def grava(caminho, conteudo):
    os.makedirs(os.path.dirname(caminho), exist_ok=True)
    with open(caminho, "wb") as f:
        f.write(conteudo if isinstance(conteudo, bytes) else conteudo.encode("utf-8"))
    envelhece(caminho)
    return caminho


def data_js(partida=PARTIDA, **extra):
    d = {"partida": partida, "mapa": "de_mirage", "ordem": [SID], "jogadores": {SID: {"nome": HOSTIL, "gc": "111"}},
         "falas": {SID: [{"ini": 2, "fim": 3, "texto": HOSTIL, "p": [[2, "oi"]]}]},
         "log": [{"texto": "ligou de 203.0.113.9"}], **extra}
    return "window.DATA=" + json.dumps(d) + ";"


@pytest.fixture
def dados(tmp_path, monkeypatch):
    raiz = tmp_path / "dados"
    monkeypatch.setenv("APP_UNICO_REPLAY_DADOS", str(raiz))
    monkeypatch.setattr(leitura, "PRAZO_S", 0.3)
    monkeypatch.setattr(leitura, "QUIETO_S", 0.5)
    monkeypatch.setattr(paginas, "PORTA", 0)                  # porta livre só nos testes
    leitura.cache.limpa()
    p = raiz / f"replay_{PARTIDA}"
    grava(str(p / "data.js"), data_js())
    grava(str(p / "versao.js"), "window.__VERSAO={q:123};")
    grava(str(p / "app.js"), 'window.APP={"porta":8771,"token":"SEGREDO-DO-CLASSICO","historico":{"111":[1]}};')
    grava(str(p / "info.json"), json.dumps({"mapa": "de_mirage", "demo": "2020-01-02__x__9__de_mirage.dem",
                                            "conferencia": ["A demo é de outro dia."]}))
    grava(str(p / "mapa.png"), b"\x89PNG\r\n\x1a\nxxxx")
    grava(str(p / "audio" / f"{SID}.mp3"), b"0123456789")
    grava(str(p / "provas" / "links.json"), json.dumps({"a": "https://exemplo.test/a", "b": "javascript:alert(1)", "c": ""}))
    grava(str(raiz / "chats" / PARTIDA / "chat.json"), json.dumps({
        "id": PARTIDA, "mensagens": [{"nome": HOSTIL, "texto": "ip 198.51.100.7"}],
        "logs": 'L 01/01/2026 - 10:00:00: "Fulano<1><[U:1:1]><CT>" say "oi"'}))
    yield raiz
    api.encerrar()


def abrir(aba="replay", partida=PARTIDA):
    return api.rota_abrir({"partida": partida, "aba": aba})


class Pedido:
    def __init__(self, url):
        m = re.match(r"http://127\.0\.0\.1:(\d+)(/p/[^/]+/)([^#]*)", url)
        self.porta, self.base, self.pagina = int(m[1]), m[2], m[3]

    def __call__(self, nome=None, metodo="GET", cab=None, host=None, cru=None, corpo=None):
        c = http.client.HTTPConnection("127.0.0.1", self.porta, timeout=10)
        c.putrequest(metodo, cru if cru is not None else self.base + (self.pagina if nome is None else nome),
                     skip_host=True, skip_accept_encoding=True)
        c.putheader("Host", host or f"127.0.0.1:{self.porta}")
        for k, v in (cab or {}).items():
            c.putheader(k, v)
        if corpo is not None:
            c.putheader("Content-Length", str(len(corpo)))
        c.endheaders(corpo)
        r = c.getresponse()
        saida = r.status, {k.lower(): v for k, v in r.getheaders()}, r.read()
        c.close()
        return saida


def arvore(raiz):
    saida = {}
    for d, _, nomes in os.walk(raiz):
        for n in nomes:
            c = os.path.join(d, n)
            with open(c, "rb") as f:
                saida[c] = (hashlib.sha256(f.read()).hexdigest(), os.stat(c).st_mtime_ns)
    return saida


# ------------------------------------------------------------------ rota do app
def test_abrir_devolve_url_em_outra_porta_com_token(dados):
    r = abrir()
    assert re.fullmatch(r"http://127\.0\.0\.1:\d+/p/[A-Za-z0-9_-]{43}/index\.html", r["url"])
    assert abrir("chat")["url"].endswith(f"/chat.html#id={PARTIDA}")
    assert abrir()["url"] != r["url"]


def test_porta_fixa_fora_das_outras():
    assert paginas.PORTA not in (8770, 8771, 8772)


def test_porta_ocupada_nao_sorteia_outra(dados, monkeypatch):
    primeiro = paginas.Paginas(0)
    try:
        monkeypatch.setattr(paginas, "PORTA", primeiro.porta)
        with pytest.raises(ErroDeRota) as e:
            abrir()
        assert (e.value.status, e.value.codigo) == (503, "porta_ocupada")
    finally:
        primeiro.parar()


@pytest.mark.parametrize("params,codigo", [
    ({"partida": "../x", "aba": "replay"}, "partida_invalida"), ({"partida": "", "aba": "replay"}, "partida_invalida"),
    ({"partida": PARTIDA, "aba": "smurf"}, "aba_invalida"), ({"partida": OUTRA, "aba": "replay"}, "sem_replay"),
    ({"partida": OUTRA, "aba": "chat"}, "sem_chat")])
def test_abrir_recusa(dados, params, codigo):
    with pytest.raises(ErroDeRota) as e:
        api.rota_abrir(params)
    assert e.value.codigo == codigo


def test_partida_limpa(dados):
    grava(str(dados / f"replay_{OUTRA}" / "resumo.json"), "{}")
    with pytest.raises(ErroDeRota) as e:
        abrir(partida=OUTRA)
    assert e.value.codigo == "replay_limpo"


# ------------------------------------------------------------------ páginas e cabeçalhos
@pytest.mark.parametrize("aba", sorted(paginas.PAGINAS))
def test_pagina_real_com_csp_por_hash(dados, aba):
    p = Pedido(abrir(aba)["url"])
    status, cab, corpo = p()
    assert status == 200 and cab["content-type"].startswith("text/html")
    politica = cab["content-security-policy"]
    scripts = re.search(r"script-src ([^;]+)", politica)[1]
    assert "unsafe" not in scripts and "*" not in politica and "http:" not in scripts
    for trecho in ("default-src 'none'", "connect-src 'self';", "form-action 'none'", "base-uri 'none'",
                   "frame-ancestors http://127.0.0.1:8770 http://127.0.0.1:8772", "sandbox allow-scripts allow-same-origin"):
        assert trecho in politica
    assert "allow-top-navigation" not in politica and "allow-popups" not in politica
    html = corpo.decode("utf-8")
    embutidos = re.findall(r"<script>(.*?)</script>", html, re.S)
    assert embutidos
    for s in embutidos:
        assert "'sha256-" + base64.b64encode(hashlib.sha256(s.encode()).digest()).decode() + "'" in scripts
    assert html.index('src="casca.js"') < html.index("<script>")
    assert not re.search(r"<[a-z][^<>`$]*\son[a-z]+=\"", html.split("<script", 1)[0])        # sem handler que o CSP quebraria
    assert cab["cross-origin-resource-policy"] == "same-origin" and cab["cache-control"] == "no-store"
    assert cab["x-content-type-options"] == "nosniff" and cab["referrer-policy"] == "no-referrer"
    assert not any(k.startswith("access-control") for k in cab)


def test_os_modelos_ainda_tem_o_que_a_casca_usa():
    def le(n):
        with open(os.path.join(MODELOS, n), encoding="utf-8") as f:
            return f.read()

    index, voz, chat = le("index.html"), le("voz.html"), le("chat.html")
    for alvo in paginas.ABA_DO_REPLAY.values():
        assert f'data-aba="{alvo}"' in index
    assert "/voz/audio/" in voz and 'id="p-id"' in voz and 'id="p-ok"' in voz and 'id="p-res"' in voz
    assert 'id="id"' in chat and "location.hash" in chat
    for html, pagina in ((index, "index.html"), (voz, "voz.html"), (chat, "chat.html")):
        for seletor in re.findall(r"#([A-Za-z][\w-]*)", paginas.ESCONDER[pagina]):
            assert seletor in html, seletor
    assert 'localStorage.getItem(CHAVE_VOL)' in index and '"volumes_" + D.partida' in index


def test_audio_da_voz_vira_relativo(dados):
    html = Pedido(abrir("voz")["url"])()[2].decode()
    assert "/voz/audio/" not in html.replace("voz/audio/", "") and "`voz/audio/" in html


def test_casca_diz_so_leitura_e_nao_aponta_para_o_classico(dados):
    js = Pedido(abrir("log")["url"])("casca.js")[2].decode()
    assert paginas.AVISO in js or "S\\u00f3 leitura" in js
    assert '"abaLog"' in js and "8771" not in js
    node = shutil.which("node")
    if node:
        r = subprocess.run([node, "--check", "-"], input=js.encode(), capture_output=True)
        assert r.returncode == 0, r.stderr


# ------------------------------------------------------------------ só leitura, lista fechada, token
@pytest.mark.parametrize("metodo", ["POST", "PUT", "DELETE", "PATCH", "OPTIONS"])
@pytest.mark.parametrize("nome", ["api/prova", "api/resto", "api/gerar_prova", "api/voz/prova", "api/chat/ler", "data.js"])
def test_toda_escrita_recusada_sem_tocar_em_nada(dados, metodo, nome):
    p = Pedido(abrir()["url"])
    antes = arvore(dados)
    status, cab, corpo = p(nome, metodo=metodo, corpo=b'{"id":"9000001","token":"x"}')
    assert status == 405 and json.loads(corpo) == paginas.AVISO and cab["allow"] == "GET, HEAD"
    assert not any(k.startswith("access-control") for k in cab)
    assert arvore(dados) == antes


def test_nao_encaminha_para_ninguem():
    for modulo in (api, leitura, paginas):
        with open(modulo.__file__, encoding="utf-8") as f:
            codigo = f.read()
        assert not re.search(r"urllib\.request|http\.client|requests|socket\.|subprocess|os\.startfile|8771\b", codigo)
        assert not re.search(r"os\.(replace|remove|rename|unlink|makedirs|mkdir)\(|import shutil|open\([^)]*[\"'][wax]b?[\"']", codigo)


def test_navegar_por_tudo_nao_muda_a_origem(dados):
    antes = arvore(dados)
    for aba, nomes in (("replay", ["", "casca.js", "data.js", "app.js", "versao.js", "mapa.png", f"audio/{SID}.mp3", "viva"]),
                       ("voz", ["api/voz", "api/estado", f"api/voz/partida/{PARTIDA}", f"voz/audio/{PARTIDA}/{SID}.mp3"]),
                       ("chat", [f"api/chat/partida/{PARTIDA}"])):
        p = Pedido(abrir(aba)["url"])
        for n in nomes:
            assert p(n or None)[0] == 200, n
    api.rota_lista({})
    assert arvore(dados) == antes


def test_host_exato(dados):
    p = Pedido(abrir()["url"])
    for host in ("localhost:%d" % p.porta, "127.0.0.1", "mau.exemplo.test", "127.0.0.1:8770"):
        assert p(host=host)[0] == 421
        assert p("api/prova", metodo="POST", host=host, corpo=b"{}")[0] == 421


@pytest.mark.parametrize("nome", [
    "../data.js", "..%2f..%2fvereditos_report.json", "%2e%2e/info.json", "audio/../info.json", "info.json", "resumo.json",
    "app.js.bak", "cache/voz.json", "provas/links.json", "vereditos_report.json", "audio\\..\\info.json", "data.js/",
    "audio/1.mp3", "audio", "", "api/smurf", "api/report", "api/drives", "voz.html", "/etc/passwd", "C:/Windows/win.ini"])
def test_fora_da_lista_nao_existe(dados, nome):
    assert Pedido(abrir()["url"])(nome)[0] == 404


def test_token_errado_preso_a_partida_e_a_aba(dados):
    grava(str(dados / f"replay_{OUTRA}" / "data.js"), data_js(OUTRA))
    grava(str(dados / f"replay_{OUTRA}" / "audio" / f"{SID}.mp3"), b"outra")
    p = Pedido(abrir("voz")["url"])
    assert p(cru="/p/" + "A" * 43 + "/voz.html")[0] == 403
    assert p(cru="/data.js")[0] == 404 and p(cru="/")[0] == 404
    assert p(f"api/voz/partida/{OUTRA}")[0] == 403
    assert p(f"voz/audio/{OUTRA}/{SID}.mp3")[0] == 403
    assert p("data.js")[0] == 404                       # rota de outra aba
    assert p(f"api/chat/partida/{PARTIDA}")[0] == 404


def test_token_vence_parado_e_no_maximo():
    t = [0.0]
    f = paginas.Fichas(lambda: t[0])
    a = f.emitir(PARTIDA, "replay")
    t[0] += paginas.OCIOSO_S - 1
    assert f.usar(a)                                     # uso renova
    t[0] += paginas.OCIOSO_S + 1
    assert f.usar(a) is None
    b = f.emitir(PARTIDA, "replay")
    inicio = t[0]
    while t[0] - inicio <= paginas.MAXIMO_S - 600:
        t[0] += 600
        assert f.usar(b)
    t[0] = inicio + paginas.MAXIMO_S + 1
    assert f.usar(b) is None
    for _ in range(paginas.MAX_TOKENS + 5):
        f.emitir(PARTIDA, "replay")
    assert len(f.itens) == paginas.MAX_TOKENS


# ------------------------------------------------------------------ conteúdo hostil
def test_data_js_e_reescrito_como_dado_puro(dados):
    p = Pedido(abrir()["url"])
    corpo = p("data.js")[2].decode("ascii")
    assert corpo.startswith("window.DATA={") and "203.0.113.9" not in corpo and "[ip]" in corpo
    assert json.loads(corpo[len("window.DATA="):-1])["jogadores"][SID]["nome"] == HOSTIL


@pytest.mark.parametrize("conteudo", [
    "alert(1);", "window.DATA={};alert(1)//}", "window.DATA=" + json.dumps({"partida": PARTIDA, "ordem": ['"><x'], "jogadores": {}}) + ";",
    data_js(OUTRA)])
def test_data_js_adulterado_nao_sai(dados, conteudo):
    grava(str(dados / f"replay_{PARTIDA}" / "data.js"), conteudo)
    status, _, corpo = Pedido(abrir()["url"])("data.js")
    assert status in (404, 502) and b"alert" not in corpo


def test_app_js_nunca_leva_o_token_nem_o_historico_do_classico(dados):
    corpo = Pedido(abrir()["url"])("app.js")[2].decode()
    assert "SEGREDO" not in corpo and "porta" not in corpo and "javascript:" not in corpo
    assert json.loads(corpo[len("window.APP="):-1]) == {"drives": [], "provas": {"a": "https://exemplo.test/a", "c": ""}, "historico": {}}


def test_chat_sem_ip_com_eventos_e_sem_texto_cru(dados):
    d = json.loads(Pedido(abrir("chat")["url"])(f"api/chat/partida/{PARTIDA}")[2])
    assert "logs" not in d and d["log"][0]["tipo"] == "chat" and "198.51.100.7" not in json.dumps(d)


def test_chat_ausente_nao_entra_em_laco(dados):
    url = abrir("chat")["url"]
    os.remove(dados / "chats" / PARTIDA / "chat.json")
    status, _, corpo = Pedido(url)(f"api/chat/partida/{PARTIDA}")
    assert status == 200 and "erro" in json.loads(corpo)


def test_audio_aceita_range(dados):
    p = Pedido(abrir()["url"])
    status, cab, corpo = p(f"audio/{SID}.mp3", cab={"Range": "bytes=2-4"})
    assert (status, corpo, cab["content-range"]) == (206, b"234", "bytes 2-4/10")
    assert p(f"audio/{SID}.mp3", cab={"Range": "bytes=50-"})[0] == 416


# ------------------------------------------------------------------ arquivo parado e links
def test_arquivo_em_gravacao_nao_e_aberto(dados, monkeypatch):
    caminho = str(dados / f"replay_{PARTIDA}" / "data.js")
    p = Pedido(abrir()["url"])
    leitura.cache.limpa()
    abertos = []
    original = leitura._bytes
    monkeypatch.setattr(leitura, "_bytes", lambda c, n: abertos.append(c) or original(c, n))
    os.utime(caminho)                                    # acabou de mudar
    monkeypatch.setattr(leitura, "QUIETO_S", 30)
    assert p("data.js")[0] == 503 and caminho not in abertos
    monkeypatch.setattr(leitura, "QUIETO_S", 0.5)
    envelhece(caminho)
    with open(caminho + ".tmp", "wb"):
        pass
    assert p("data.js")[0] == 503 and caminho not in abertos


def test_arquivo_fica_livre_para_a_troca_do_classico(dados):
    p = Pedido(abrir()["url"])
    for nome in ("data.js", f"audio/{SID}.mp3"):
        assert p(nome)[0] == 200
        alvo = str(dados / f"replay_{PARTIDA}" / nome)
        grava(alvo + ".novo", b"x")
        os.replace(alvo + ".novo", alvo)


def test_juncao_e_link_fisico_recusados(dados, tmp_path):
    fora = tmp_path / "fora"
    grava(str(fora / f"{SID}.mp3"), b"segredo")
    p = Pedido(abrir()["url"])
    pasta = dados / f"replay_{PARTIDA}" / "audio"
    shutil.rmtree(pasta)
    os.link(grava(str(fora / "alvo.bin"), b"segredo"), str(dados / f"replay_{PARTIDA}" / "mapa_lower.png"))
    assert p("mapa_lower.png")[0] == 404
    if os.name != "nt":
        os.symlink(fora, pasta)
    else:
        r = subprocess.run(["cmd", "/c", "mklink", "/J", str(pasta), str(fora)], capture_output=True)
        assert r.returncode == 0
    try:
        status, _, corpo = p(f"audio/{SID}.mp3")
        assert status == 404 and b"segredo" not in corpo
    finally:
        os.rmdir(pasta) if os.name == "nt" else os.remove(pasta)


# ------------------------------------------------------------------ regras do inventário
def test_conferir_id_e_demo(dados):
    assert abrir()["partida"]["conferir"] is True
    grava(str(dados / f"replay_{PARTIDA}" / "data.js"), data_js(conferencia=["A demo é de outro dia."]))
    d = json.loads(Pedido(abrir()["url"])("data.js")[2][len("window.DATA="):-1])      # o aviso na página sai de D.conferencia
    assert d["conferencia"] == ["A demo é de outro dia."]
    grava(str(dados / f"replay_{PARTIDA}" / "info.json"), json.dumps({"conferencia": []}))
    assert abrir()["partida"]["conferir"] is False


@pytest.mark.parametrize("dia,vencida", [(1, False), (7, False), (8, True), (30, True)])
def test_demo_vence_em_7_dias(dia, vencida):
    hoje = datetime.date(2026, 3, 31)
    nome = f"{hoje - datetime.timedelta(days=dia)}__1200__x.dem"
    assert leitura.demo(nome, hoje) == {"data": str(hoje - datetime.timedelta(days=dia)), "dias": dia, "vencida": vencida}
    assert leitura.demo("Fran1.dem")["vencida"] is None


def test_demo_vencida_nao_impede_o_replay_salvo(dados):
    r = abrir()
    assert r["partida"]["demo"]["vencida"] is True and Pedido(r["url"])("data.js")[0] == 200


CABECALHO = "Semana;IDGC;idPartida;Motivo\n"


def test_desfoque_so_com_todos_os_reportados_decididos(dados):
    grava(str(dados / "partidas_report_toxi.csv"),
          CABECALHO + f"S1;111;{PARTIDA};TOXICIDADE\nS1;222;{PARTIDA};ANTIJOGO\nS1;333;{PARTIDA};CHEATER\n")
    arq = str(dados / "vereditos_report.json")
    assert abrir()["partida"]["veredito"] == {"vereditos": [], "pendentes": 2, "desfocar": False}
    grava(arq, json.dumps({f"S1|111|{PARTIDA}": {"decisao": "Cartão 3"}}))
    v = abrir()["partida"]["veredito"]
    assert (v["pendentes"], v["desfocar"], v["vereditos"]) == (1, False, [{"decisao": "Cartão 3", "tom": "forte"}])
    grava(arq, json.dumps({f"S1|111|{PARTIDA}": {"decisao": "Cartão 3"}, f"S1|222|{PARTIDA}": {"decisao": "Nada"}}))
    assert api.rota_lista({})["partidas"][0]["veredito"]["desfocar"] is True


def test_vereditos_ilegiveis_nao_viram_sem_veredito(dados):
    grava(str(dados / "vereditos_report.json"), "{cortado")
    r = abrir()
    assert r["partida"]["veredito"] is None and r["erro_vereditos"] == "ilegivel"


@pytest.mark.parametrize("decisao,tom", [("Nada", "nada"), ("Alerta", "alerta"), ("Cartão 1", "cartao"), ("Cartão 2", "cartao"),
                                         ("Cartão 4", "forte"), ("Ban", "grave")])
def test_tom_igual_ao_do_classico(decisao, tom):
    assert leitura.tom(decisao) == tom


def test_lista_sem_nick_nem_id_de_jogador(dados):
    texto = json.dumps(api.rota_lista({}), ensure_ascii=False)
    assert PARTIDA in texto and SID not in texto and "alert(1)" not in texto and '"111"' not in texto


# ------------------------------------------------------------------ logs
def test_logs_sem_id_token_nem_caminho(dados, caplog):
    caplog.set_level(logging.DEBUG, logger="app_unico")
    url = abrir()["url"]
    p = Pedido(url)
    for n in (None, "data.js", f"audio/{SID}.mp3", "nada"):
        p(n)
    p("api/prova", metodo="POST", corpo=b"{}")
    token = p.base.split("/")[2]
    assert "partida data -> 200" in caplog.text
    for proibido in (PARTIDA, SID, token, "data.js", str(dados)):
        assert proibido not in caplog.text
