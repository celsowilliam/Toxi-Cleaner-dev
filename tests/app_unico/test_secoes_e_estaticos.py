"""Contrato de rotas das seções, estáticos com CSP 'self' e a montagem do app (`python -m app_unico`)."""
import os
import sys
import types

import pytest

from app_unico import __main__ as principal
from app_unico import config
from app_unico.contrato import ErroDeRota, Registro, carregar_secoes
from app_unico.servidor import Servidor
from app_unico.tokens import Tokens



def porta_livre_qualquer():
    import socket
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


# ----------------------------------------------------------------------------------- contrato
def test_registro_aceita_ler_e_agir_e_recusa_nome_ruim_e_duplicata():
    r = Registro()
    r.adicionar("smurf", ler={"pares": lambda p: {}}, agir={"punir": lambda p: {}})
    assert r.buscar("smurf", "pares")[0] == "ler" and r.buscar("smurf", "punir")[0] == "agir"
    assert r.buscar("smurf", "nada") is None
    for secao, rotas in (("Smurf", {"a": print}), ("smurf-x", {"a": print}), ("smurf", {"A": print}), ("x", {"a": "nao_funcao"})):
        with pytest.raises(ValueError):
            Registro().adicionar(secao, ler=rotas)
    with pytest.raises(ValueError):
        r.adicionar("smurf", ler={"pares": lambda p: {}})


def test_descoberta_acha_o_nucleo_e_ignora_pasta_sem_api(tmp_path, monkeypatch):
    reg = carregar_secoes()
    assert reg.buscar("nucleo", "estado")[0] == "ler"
    assert reg.falhas == []


def test_secao_que_nao_importa_nao_derruba_o_app(tmp_path, monkeypatch):
    pacote = tmp_path / "pacote_teste"
    (pacote / "boa").mkdir(parents=True)
    (pacote / "quebrada").mkdir()
    (pacote / "sem_api").mkdir()
    (pacote / "invalida").mkdir()
    for d in ("boa", "quebrada", "sem_api", "invalida"):
        (pacote / d / "__init__.py").write_text("")
    (pacote / "__init__.py").write_text("")
    (pacote / "boa" / "api.py").write_text("ROTAS_LER = {'oi': lambda p: {'oi': 1}}\n")
    (pacote / "quebrada" / "api.py").write_text("raise RuntimeError('Steam 76561198000000001 na mensagem')\n")
    (pacote / "invalida" / "api.py").write_text("ROTAS_LER = {'Rota Ruim': lambda p: {}}\n")
    monkeypatch.syspath_prepend(str(tmp_path))
    reg = carregar_secoes("pacote_teste")
    assert reg.buscar("boa", "oi") is not None
    assert sorted(reg.falhas) == ["invalida", "quebrada"]
    assert "76561198000000001" not in " ".join(reg.falhas)


def test_erro_de_rota_vira_o_status_e_o_codigo_pedidos(app, registro, pedir, sessao):
    def nao_achei(params):
        raise ErroDeRota(404, "caso_nao_encontrado")
    registro.adicionar("outra", ler={"busca": nao_achei})
    r = pedir("POST", "/api/outra/busca", {}, token=sessao)
    assert r.status == 404 and r.json() == {"erro": "caso_nao_encontrado"}


def test_nucleo_estado_pela_api(app, pedir, tokens):
    app.registro.adicionar("nucleo2", ler={"x": lambda p: {}})
    sess = tokens.trocar_chave(tokens.nova_abertura())[0]
    reg = carregar_secoes()
    app.registro.adicionar("n", ler={"estado": reg.buscar("nucleo", "estado")[1]})
    r = pedir("POST", "/api/n/estado", {}, token=sess)
    assert r.status == 200 and r.json()["acoes_reais_ligadas"] is True and r.json()["versao"]


# ----------------------------------------------------------------------------------- estáticos
@pytest.fixture
def com_build(tmp_path, registro, tokens):
    est = tmp_path / "estatico"
    (est / "assets").mkdir(parents=True)
    (est / "index.html").write_text("<!doctype html><title>Build</title><script src='/assets/app.js'></script>")
    (est / "assets" / "app.js").write_text("console.log(1)")
    (est / "assets" / "dados.exe").write_bytes(b"MZ")
    (tmp_path / "fora.txt").write_text("SEGREDO")
    srv = Servidor(porta_livre_qualquer(), registro, tokens, None, pasta_estatico=str(est))
    srv.iniciar()
    yield srv
    srv.parar()


def _get(srv, caminho):
    import http.client
    c = http.client.HTTPConnection("127.0.0.1", srv.porta, timeout=10)
    c.putrequest("GET", caminho, skip_host=True)
    c.putheader("Host", srv.host_exato)
    c.endheaders()
    r = c.getresponse()
    return r.status, dict((k.lower(), v) for k, v in r.getheaders()), r.read()


def test_serve_o_build_quando_existe_e_o_placeholder_quando_nao(app, com_build):
    s, cab, corpo = _get(com_build, "/")
    assert s == 200 and b"Build" in corpo and cab["content-type"].startswith("text/html")
    s, cab, corpo = _get(com_build, "/assets/app.js")
    assert s == 200 and cab["content-type"].startswith("text/javascript")
    s, _, corpo = _get(app, "/")                                  # `app` não tem build: placeholder
    assert s == 200 and "App único".encode() in corpo
    assert _get(app, "/placeholder.js")[0] == 200 and _get(app, "/placeholder.css")[0] == 200


def test_estatico_so_do_pacote_sem_sair_nem_adivinhar_tipo(com_build):
    for ruim in ("/../fora.txt", "/%2e%2e/fora.txt", "/..%5cfora.txt", "/assets/../../fora.txt", "/assets/dados.exe",
                 "/%00", "/assets", "/nao_existe.js"):
        s, _, corpo = _get(com_build, ruim)
        assert s == 404 and b"SEGREDO" not in corpo, ruim


def test_estatico_tem_csp_self_e_nenhuma_pagina_carrega_de_fora(com_build):
    s, cab, corpo = _get(com_build, "/")
    csp = cab["content-security-policy"]
    for diretiva in ("default-src 'self'", "script-src 'self'", "connect-src 'self'", "object-src 'none'", "frame-ancestors 'none'"):
        assert diretiva in csp
    # única exceção (passo 7): o iframe das páginas do Replay, nesta porta local e em nenhuma outra diretiva
    resto = csp.replace("frame-src http://127.0.0.1:8773 http://127.0.0.1:8771", "")
    assert "http" not in resto and "unsafe" not in csp and "*" not in csp
    assert cab["cache-control"] == "no-store"


def test_placeholder_nao_usa_script_inline_nem_cdn():
    pasta = config.PASTA_PLACEHOLDER
    html = open(os.path.join(pasta, "index.html"), encoding="utf-8").read()
    assert "http://" not in html and "https://" not in html and "<script>" not in html
    js = open(os.path.join(pasta, "placeholder.js"), encoding="utf-8").read()
    assert "localStorage" not in js and "sessionStorage" not in js          # E3: nada de dado guardado


# ----------------------------------------------------------------------------------- montagem
def test_montar_sobe_o_servidor_com_as_secoes_e_sem_janela(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "Local"))
    porta = porta_livre_qualquer()
    srv, tokens = principal.montar(porta, str(tmp_path / "arquivos"))
    assert srv.registro.buscar("nucleo", "estado") and srv.porta == porta
    srv.iniciar()
    try:
        import http.client, json
        chave = tokens.nova_abertura()
        c = http.client.HTTPConnection("127.0.0.1", porta, timeout=10)
        c.request("POST", "/api/sessao", json.dumps({"chave": chave}), {"Host": f"127.0.0.1:{porta}", "Origin": f"http://127.0.0.1:{porta}", "Content-Type": "application/json"})
        assert c.getresponse().status == 200
    finally:
        srv.parar()


def test_main_com_a_segunda_instancia_sai_sem_abrir_nada(monkeypatch):
    avisos = []

    class Falsa:
        def adquirir(self):
            return False

        def avisar_a_primeira(self):
            avisos.append(1)

        def liberar(self):
            pass
    monkeypatch.setattr(principal, "InstanciaUnica", Falsa)
    monkeypatch.setattr(principal, "escolher_porta", lambda: pytest.fail("não podia nem escolher porta"))
    assert principal.main([]) == 0 and avisos == [1]


def test_importar_o_replay_ao_abrir_vem_ligado():
    assert principal.config.IMPORTAR_REPLAY_AO_ABRIR is True       # decisão do Celso (28/11/2026); a chave desliga


@pytest.mark.parametrize("primeira,ligado", [(True, True), (True, False), (False, True)])
def test_main_so_importa_o_replay_na_primeira_instancia_e_com_a_chave(monkeypatch, primeira, ligado):
    ordem = []

    class Falsa:
        def adquirir(self):
            return primeira

        def avisar_a_primeira(self):
            pass

        def ouvir_reaberturas(self, _):
            pass

        def liberar(self):
            pass

    class Srv:
        def iniciar(self):
            ordem.append("servidor")

        def parar(self):
            pass

        def url_abertura(self, _):
            return ""

    class Tk:
        def nova_abertura(self):
            return ""

    class Janela:
        def abrir(self, _):
            ordem.append("janela")

    monkeypatch.setattr(principal, "InstanciaUnica", Falsa)
    monkeypatch.setattr(principal, "escolher_porta", lambda: (8779, None))
    monkeypatch.setattr(principal, "montar", lambda porta: (Srv(), Tk()))
    monkeypatch.setattr(principal, "Casca", Janela)
    monkeypatch.setattr(principal.logs, "configurar", lambda pasta: ordem.append("logs"))
    monkeypatch.setattr(principal.partida_dados, "importar_ao_abrir", lambda: ordem.append("importar"))
    monkeypatch.setattr(principal.config, "IMPORTAR_REPLAY_AO_ABRIR", ligado)
    assert principal.main([]) == 0
    assert ordem == (["logs", "servidor"] + ["importar"] * ligado + ["janela"] if primeira else [])


def test_csp_do_app_so_deixa_em_iframe_as_paginas_do_replay():
    from app_unico import config
    from app_unico.secoes.partida import paginas
    from app_unico.servidor import CSP
    diretivas = [d.strip() for d in CSP.split(";")]
    assert [d for d in diretivas if d.startswith("frame-src")] == ["frame-src http://127.0.0.1:8773 http://127.0.0.1:8771"]
    assert "frame-ancestors 'none'" in diretivas
    assert paginas.PORTA == config.PORTA_PAGINAS
    assert config.PORTA_PAGINAS not in (config.PORTA_PADRAO, config.PORTA_RESERVA, 8771)      # outra origem
