"""Servidor local do Painel de Smurf: cada requisito de segurança do Cyber tem um teste que falha sem a proteção."""
import http.client
import json
import os

import pytest

from modulos.garga.painel_smurf import servidor


class ColetorFalso:
    criados = []

    def __init__(self, desde, ate, estado, hwid=True, ip=True, invisivel=True):
        self.args = (desde, ate, hwid, ip, invisivel)
        self.estado = estado
        ColetorFalso.criados.append(self)

    def start(self):
        self.estado.atualizar(estado="pronto", mensagem="1 par", pares=[{"id": 1, "steam_a": "a", "steam_b": "b"}])


@pytest.fixture
def painel(tmp_path):
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("<html>painel</html>", encoding="utf-8")
    (tmp_path / "assets" / "app.js").write_text("console.log(1)", encoding="utf-8")
    (tmp_path / "segredo.txt").write_text("nao servir", encoding="utf-8")
    ColetorFalso.criados = []
    p = servidor.PainelSmurf(porta=0, pasta=str(tmp_path), criar_coletor=ColetorFalso)
    url = p.iniciar()
    yield p, url
    p.encerrar()


def _req(p, metodo, caminho, corpo=None, cabecalhos=None, host=None):
    con = http.client.HTTPConnection("127.0.0.1", p.porta, timeout=5)
    h = {"Host": host or f"127.0.0.1:{p.porta}"}
    if corpo is not None:
        h.update({"Content-Type": "application/json", "Origin": p.origem})
    h.update(cabecalhos or {})
    con.request(metodo, caminho, body=None if corpo is None else json.dumps(corpo), headers=h)
    r = con.getresponse()
    dados = r.read()
    con.close()
    return r, dados


def _logar(p):
    r, dados = _req(p, "POST", "/api/sessao", {"chave": p.chave})
    assert r.status == 200 and r.getheader("Set-Cookie") is None          # sem cookie: não isola porta
    return {"X-Painel": json.loads(dados)["sessao"]}


def test_escuta_so_no_127_com_porta_aleatoria_e_chave_no_fragmento(painel):
    p, url = painel
    assert p._servidor.server_address[0] == "127.0.0.1" and p.porta not in (0, 80, 8080)
    assert url.startswith(f"http://127.0.0.1:{p.porta}/#k=") and len(p.chave) >= 40
    outro = servidor.PainelSmurf(porta=0, pasta=p.pasta, criar_coletor=ColetorFalso)
    outro.iniciar()
    try:
        assert outro.chave != p.chave
    finally:
        outro.encerrar()


def test_dados_exigem_sessao_e_chave_errada_nao_abre(painel):
    p, _ = painel
    assert _req(p, "GET", "/api/estado")[0].status == 401
    assert _req(p, "POST", "/api/sessao", {"chave": "errada"})[0].status == 403
    assert _req(p, "GET", "/api/estado", cabecalhos={"X-Painel": "chute"})[0].status == 401
    sessao = _logar(p)
    r, dados = _req(p, "GET", "/api/estado", cabecalhos=sessao)
    assert r.status == 200 and json.loads(dados)["ok"] is True
    cookie = {"Cookie": "painel_smurf=" + sessao["X-Painel"]}            # a sessão só vale no cabeçalho
    assert _req(p, "GET", "/api/estado", cabecalhos=cookie)[0].status == 401


def test_chave_do_link_vale_uma_vez_e_novo_clique_mantem_as_abas_abertas(painel):
    p, _ = painel
    chave = p.chave
    primeira = _logar(p)
    assert _req(p, "POST", "/api/sessao", {"chave": chave})[0].status == 403          # reutilizada
    p.iniciar()                                                                       # novo clique no menu
    assert _req(p, "GET", "/api/estado", cabecalhos=primeira)[0].status == 200       # aba antiga continua (F5, 2 abas)
    assert _logar(p) == primeira                                                      # mesma sessão para todas as abas
    assert _req(p, "POST", "/api/sessao", {"chave": chave})[0].status == 403          # chave antiga segue sem valer


def test_reabrir_o_app_gera_outra_sessao(tmp_path):
    (tmp_path / "index.html").write_text("x", encoding="utf-8")
    p = servidor.PainelSmurf(porta=0, pasta=str(tmp_path), criar_coletor=ColetorFalso)
    p.iniciar()
    velha = _logar(p)
    p.encerrar()
    p.iniciar()
    try:
        assert _req(p, "GET", "/api/estado", cabecalhos=velha)[0].status == 401
    finally:
        p.encerrar()


def test_porta_fixa_e_se_ocupada_usa_outra(tmp_path):
    import socket
    (tmp_path / "index.html").write_text("x", encoding="utf-8")
    livre = socket.socket()
    livre.bind(("127.0.0.1", 0))
    porta = livre.getsockname()[1]
    livre.close()
    p = servidor.PainelSmurf(porta=porta, pasta=str(tmp_path), criar_coletor=ColetorFalso)
    try:
        assert p.iniciar().startswith(f"http://127.0.0.1:{porta}/#k=") and p.porta == porta
        outro = servidor.PainelSmurf(porta=porta, pasta=str(tmp_path), criar_coletor=ColetorFalso)
        try:
            outro.iniciar()
            assert outro.porta not in (None, porta)                  # ocupada: não briga, vai para outra porta
        finally:
            outro.encerrar()
    finally:
        p.encerrar()
    assert servidor.PORTA_PADRAO == 8770

def test_bind_exclusivo_e_tempo_limite_por_conexao(painel):
    import socket
    p, _ = painel
    assert servidor.ServidorExclusivo.allow_reuse_address is False
    assert servidor.Manipulador.timeout == servidor.TEMPO_CONEXAO
    intruso = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            assert p._servidor.socket.getsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE) == 1
        else:
            intruso.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        with pytest.raises(OSError):
            intruso.bind(("127.0.0.1", p.porta))
    finally:
        intruso.close()


def test_host_diferente_responde_421_contra_dns_rebinding(painel):
    p, _ = painel
    for host in ("evil.com", f"localhost:{p.porta}", f"evil.com:{p.porta}", "127.0.0.1"):
        assert _req(p, "GET", "/", host=host)[0].status == 421, host
        assert _req(p, "POST", "/api/sessao", {"chave": p.chave}, host=host)[0].status == 421, host


def test_post_exige_json_mesma_origem_e_nao_cross_site(painel):
    p, _ = painel
    sessao = _logar(p)
    corpo = {"desde": "2026-09-18T00:00", "ate": "2026-09-19T10:58"}
    ruins = [{"Origin": "https://evil.com"}, {"Origin": "null"}, {"Content-Type": "text/plain"},
             {"Sec-Fetch-Site": "cross-site"}, {"Sec-Fetch-Site": "same-site"}]
    for extra in ruins:
        assert _req(p, "POST", "/api/buscar", corpo, cabecalhos={**sessao, **extra})[0].status == 403, extra
    assert not ColetorFalso.criados
    assert _req(p, "POST", "/api/buscar", corpo, cabecalhos=sessao)[0].status == 202
    assert len(ColetorFalso.criados) == 1


def test_corpo_grande_e_get_nao_mudam_estado(painel):
    p, _ = painel
    sessao = _logar(p)
    grande = {"desde": "x" * (servidor.LIMITE_CORPO + 10)}
    assert _req(p, "POST", "/api/buscar", grande, cabecalhos=sessao)[0].status == 400
    assert _req(p, "GET", "/api/buscar?desde=2026-09-18T00:00&ate=2026-09-19T00:00", cabecalhos=sessao)[0].status == 404
    assert not ColetorFalso.criados


def test_nao_existe_rota_que_pune_ou_categoriza(painel):
    p, _ = painel
    sessao = _logar(p)
    for rota in ("/api/punir", "/api/banir", "/api/smurf", "/api/categorizar", "/api/resultado", "/api/remover_punicao"):
        assert _req(p, "POST", rota, {}, cabecalhos=sessao)[0].status == 404, rota
    import inspect
    fonte = inspect.getsource(servidor)
    assert "GargaEnforcer" not in fonte and "aplicar_punic" not in fonte


def test_so_serve_arquivos_da_lista_fixa(painel):
    p, _ = painel
    assert _req(p, "GET", "/")[0].status == 200
    assert _req(p, "GET", "/assets/app.js")[0].status == 200
    for caminho in ("/segredo.txt", "/../servidor.py", "/assets/", "/%2e%2e/servidor.py", "/assets/../index.html"):
        assert _req(p, "GET", caminho)[0].status == 404, caminho


def test_cabecalhos_de_seguranca_e_sem_cors(painel):
    p, _ = painel
    for caminho in ("/", "/api/estado"):
        r, _ = _req(p, "GET", caminho)
        assert r.getheader("Cache-Control") == "no-store"
        assert r.getheader("X-Content-Type-Options") == "nosniff"
        assert r.getheader("Referrer-Policy") == "no-referrer"
        assert "frame-ancestors 'none'" in r.getheader("Content-Security-Policy")
        assert r.getheader("Access-Control-Allow-Origin") is None
    assert _req(p, "OPTIONS", "/api/buscar")[0].status == 405


def test_busca_valida_intervalo_e_nao_roda_duas_ao_mesmo_tempo(painel):
    p, _ = painel
    sessao = _logar(p)
    r, dados = _req(p, "POST", "/api/buscar", {"desde": "2026-09-19T00:00", "ate": "2026-09-18T00:00"}, cabecalhos=sessao)
    assert r.status == 400 and "antes" in json.loads(dados)["erro"]
    p.estado.atualizar(estado="buscando")
    assert _req(p, "POST", "/api/buscar", {"desde": "2026-09-18T00:00", "ate": "2026-09-19T00:00"},
                cabecalhos=sessao)[0].status == 409


def test_erro_interno_nao_vaza_stack_trace(painel, monkeypatch):
    p, _ = painel
    sessao = _logar(p)
    monkeypatch.setattr(p.estado, "foto", lambda: 1 / 0)
    r, dados = _req(p, "GET", "/api/estado", cabecalhos=sessao)
    assert r.status == 500 and b"Traceback" not in dados and b"ZeroDivision" not in dados


def test_ficar_parado_nao_desliga_o_painel():
    import inspect
    fonte = inspect.getsource(servidor.PainelSmurf)
    assert "ocioso" not in fonte and "encerrar()" not in fonte.split("def encerrar")[0]

def test_estatico_compilado_existe_e_esta_no_empacotamento():
    pasta = servidor.pasta_estatica()
    mapa = servidor.arquivos_permitidos(pasta)
    assert "/" in mapa and any(k.endswith(".js") for k in mapa)
    raiz = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    with open(os.path.join(raiz, "ToxiCleaner.spec"), encoding="utf-8") as f:
        assert "modulos/garga/painel_smurf/estatico" in f.read()
    with open(mapa["/"], encoding="utf-8") as f:
        html = f.read()
    assert "http://" not in html and "https://" not in html          # sem CDN: tudo local


def test_dois_cliques_seguidos_os_dois_links_valem_uma_vez(painel):
    p, _ = painel
    k1 = p.chave
    p.iniciar()
    k2 = p.chave
    for k in (k1, k2):
        assert _req(p, "POST", "/api/sessao", {"chave": k})[0].status == 200
        assert _req(p, "POST", "/api/sessao", {"chave": k})[0].status == 403


def test_sessao_vence_em_12_h_e_o_menu_renova(painel, monkeypatch):
    p, _ = painel
    sessao = _logar(p)
    p.sessao_criada -= servidor.VALIDADE_SESSAO_SEG + 1
    assert _req(p, "GET", "/api/estado", cabecalhos=sessao)[0].status == 401
    p.iniciar()
    nova = _logar(p)
    assert nova != sessao and _req(p, "GET", "/api/estado", cabecalhos=nova)[0].status == 200
