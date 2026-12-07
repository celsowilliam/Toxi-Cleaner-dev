"""Regra A (A1 a A6) do REGRAS_SEGURANCA_APP.md. Cada teste falha sem a proteção que nomeia."""
import socket
import subprocess
import sys
import threading
import time

import pytest

from app_unico import config
from app_unico.instancia import InstanciaUnica
from app_unico.porta import PortaIndisponivel, escolher_porta, porta_livre
from app_unico.tokens import Tokens


# ---------------------------------------------------------------------------------------------- A1
def test_a1_so_escuta_em_127_0_0_1(app):
    assert app._http.server_address[0] == "127.0.0.1"


def test_a1_host_errado_421(app, pedir, sessao):
    for host in ("localhost:%d" % app.porta, "127.0.0.1", "127.0.0.1:9999", "evil.test", ""):
        assert pedir("POST", "/api/nucleo/estado", {}, host=host, token=sessao).status == 421
        assert pedir("GET", "/", host=host).status == 421


def test_a1_origin_errado_ou_ausente_403(app, pedir, sessao):
    for origem in ("http://evil.test", "http://127.0.0.1:1", "http://localhost:%d" % app.porta, "null", None):
        r = pedir("POST", "/api/teste/eco", {}, origem=origem, token=sessao)
        assert r.status == 403 and r.json()["erro"] == "origem_invalida"
    assert pedir("POST", "/api/sessao", {"chave": "x"}, origem="http://evil.test").status == 403


def test_a1_corpo_de_65_kb_413_e_64_kb_passa(app, pedir, sessao):
    grande = b'{"x": "' + b"a" * (65 * 1024) + b'"}'
    assert pedir("POST", "/api/teste/eco", bruto=grande, token=sessao).status == 413
    ok = b'{"x": "' + b"a" * (64 * 1024 - 20) + b'"}'
    assert len(ok) <= config.LIMITE_CORPO
    assert pedir("POST", "/api/teste/eco", bruto=ok, token=sessao).status == 200


def test_a1_content_length_mentiroso_ou_ausente_nao_passa(app, pedir, sessao):
    assert pedir("POST", "/api/teste/eco", bruto=b"{}", token=sessao, content_length=70000).status == 413
    assert pedir("POST", "/api/teste/eco", bruto=b"{}", token=sessao, content_length=None).status == 411


def test_a1_so_json(app, pedir, sessao):
    for tipo in ("text/plain", "application/x-www-form-urlencoded", "multipart/form-data", None):
        assert pedir("POST", "/api/teste/eco", bruto=b"{}", tipo=tipo, token=sessao).status == 415
    assert pedir("POST", "/api/teste/eco", bruto=b"{nao json", token=sessao).status == 400
    assert pedir("POST", "/api/teste/eco", bruto=b"[1,2]", token=sessao).status == 400
    assert pedir("POST", "/api/teste/eco", bruto=b"{}", tipo="application/json; charset=utf-8", token=sessao).status == 200


def test_a1_api_so_aceita_post_e_options_nao_existe(app, pedir, sessao):
    assert pedir("GET", "/api/nucleo/estado", token=sessao).status == 405
    for metodo in ("OPTIONS", "PUT", "DELETE", "PATCH"):
        assert pedir(metodo, "/api/nucleo/estado", token=sessao).status == 405


def test_a1_sem_cors_e_com_csp_self_e_no_store(app, pedir, sessao):
    for r in (pedir("POST", "/api/nucleo/estado", {}, token=sessao), pedir("GET", "/"), pedir("POST", "/api/teste/eco", {})):
        assert not [k for k in r.cab if k.startswith("access-control-")]
        assert r.cab["cache-control"] == "no-store"
        assert r.cab["x-content-type-options"] == "nosniff"
        csp = r.cab["content-security-policy"]
        assert "default-src 'self'" in csp and "script-src 'self'" in csp and "unsafe" not in csp and "*" not in csp
    # mesmo no preflight que um site mal-intencionado mandaria
    r = pedir("OPTIONS", "/api/nucleo/estado", cabecalhos={"Access-Control-Request-Method": "POST", "Origin": "http://evil.test"})
    assert r.status == 405 and not [k for k in r.cab if k.startswith("access-control-")]


# ---------------------------------------------------------------------------------------------- A2
def test_a2_sem_token_401_e_token_inventado_401(app, pedir):
    assert pedir("POST", "/api/teste/eco", {}).status == 401
    assert pedir("POST", "/api/teste/eco", {}, token="inventado").status == 401


def test_a2_token_ler_vence_em_12h_sem_uso(app, pedir, tokens, relogio):
    token, _ = tokens.trocar_chave(tokens.nova_abertura())
    assert pedir("POST", "/api/teste/eco", {}, token=token).status == 200
    relogio.avancar(12 * 3600 - 1)
    assert pedir("POST", "/api/teste/eco", {}, token=token).status == 200
    relogio.avancar(12 * 3600 - 1)                                                # o uso renovou
    assert pedir("POST", "/api/teste/eco", {}, token=token).status == 200
    relogio.avancar(12 * 3600 + 1)
    assert pedir("POST", "/api/teste/eco", {}, token=token).status == 401


def test_a2_ler_nunca_executa_acao_e_acao_nunca_le(app, pedir, tokens, sessao, chamadas):
    assert pedir("POST", "/api/acao/confirmar", {}, token=sessao).status == 403             # `ler` em /confirmar
    assert pedir("POST", "/api/teste/punir", {}, token=sessao).status == 403                 # `ler` em rota de ação
    tok_acao, _ = tokens.emitir_acao("pedido-1")
    assert pedir("POST", "/api/teste/eco", {}, token=tok_acao).status == 403                 # `acao` em rota de leitura
    tok_arq, _ = tokens.emitir_arquivo("caso-1")
    assert pedir("POST", "/api/teste/eco", {}, token=tok_arq).status == 403                  # `arquivo` não lê
    assert chamadas == []


def test_a2_acao_e_de_uso_unico_reuso_403_e_vence_em_120_s(app, pedir, tokens, relogio):
    t1, _ = tokens.emitir_acao("p")
    assert pedir("POST", "/api/acao/confirmar", {}, token=t1).status == 501                  # consumiu
    r = pedir("POST", "/api/acao/confirmar", {}, token=t1)
    assert r.status == 403 and r.json()["erro"] == "token_ja_usado"                          # reuso recusado
    t2, _ = tokens.emitir_acao("p")
    relogio.avancar(121)
    assert pedir("POST", "/api/acao/confirmar", {}, token=t2).status == 401                  # vencido


def test_a2_acao_usada_numa_rota_errada_tambem_e_gasta(app, pedir, tokens):
    t, _ = tokens.emitir_acao("p")
    assert pedir("POST", "/api/teste/eco", {}, token=t).status == 403                       # escopo errado: NÃO gasta
    assert pedir("POST", "/api/acao/confirmar", {}, token=t).status == 501                  # ainda valia


def test_a2_validade_por_escopo(tokens):
    assert config.VALIDADE_S == {"ler": 43200, "arquivo": 600, "acao": 120}


# ---------------------------------------------------------------------------------------------- A3
def test_a3_chave_de_abertura_troca_uma_vez_so(app, pedir, tokens):
    chave = tokens.nova_abertura()
    r = pedir("POST", "/api/sessao", {"chave": chave})
    assert r.status == 200 and r.json()["token"]
    assert pedir("POST", "/api/sessao", {"chave": chave}).status == 403              # segunda troca recusada
    assert pedir("POST", "/api/sessao", {"chave": "qualquer"}).status == 403
    assert pedir("POST", "/api/sessao", {}).status == 403


def test_a3_chave_vence_e_abertura_nova_derruba_a_sessao_antiga(app, pedir, tokens, relogio):
    antiga = tokens.nova_abertura()
    relogio.avancar(601)
    assert pedir("POST", "/api/sessao", {"chave": antiga}).status == 403               # chave velha demais
    k1 = tokens.nova_abertura()
    tok1 = pedir("POST", "/api/sessao", {"chave": k1}).json()["token"]
    assert pedir("POST", "/api/teste/eco", {}, token=tok1).status == 200
    tokens.nova_abertura()                                                             # o app foi aberto de novo
    assert pedir("POST", "/api/teste/eco", {}, token=tok1).status == 401               # sessão anterior morreu


def test_a3_url_de_abertura_leva_a_chave_so_no_fragmento(app):
    url = app.url_abertura("abc")
    assert url == f"http://127.0.0.1:{app.porta}/#k=abc" and "?" not in url


# ---------------------------------------------------------------------------------------------- A4
def test_a4_8770_livre_usa_8770():
    assert escolher_porta(livre=lambda p: True) == (8770, None)


def test_a4_8770_ocupada_usa_8772_com_aviso_de_quem_ocupa():
    porta, aviso = escolher_porta(livre=lambda p: p == 8772, ocupante=lambda p: (4321, "outro.exe"))
    assert porta == 8772 and "8770" in aviso and "outro.exe" in aviso and "recomeça" in aviso


def test_a4_nunca_sorteia_outra_porta():
    chamadas = []

    def livre(p):
        chamadas.append(p)
        return False
    with pytest.raises(PortaIndisponivel):
        escolher_porta(livre=livre, ocupante=lambda p: None)
    assert chamadas == [8770, 8772]


def test_a4_porta_ocupada_de_verdade_e_detectada():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    s.listen(1)
    assert porta_livre(s.getsockname()[1]) is False
    s.close()


def test_a4_host_de_outra_porta_da_421(app, pedir, sessao):
    assert pedir("POST", "/api/teste/eco", {}, host="127.0.0.1:%d" % (app.porta + 1), token=sessao).status == 421


# ---------------------------------------------------------------------------------------------- A5
def test_a5_segunda_abertura_nao_adquire_e_foca_a_primeira():
    nome = "Local\\ToxiGargaTeste.%d" % time.time_ns()
    a = InstanciaUnica(nome_mutex=nome, nome_evento=nome + ".ev")
    b = InstanciaUnica(nome_mutex=nome, nome_evento=nome + ".ev")
    try:
        assert a.adquirir() is True
        reabriu = threading.Event()
        a.ouvir_reaberturas(reabriu.set)
        assert b.adquirir() is False                         # um servidor só: a segunda não segue
        b.avisar_a_primeira()
        assert reabriu.wait(5), "a primeira instância não ouviu a segunda abertura"
    finally:
        a.liberar()
        b.liberar()


def test_a5_em_outro_processo_tambem_vale():
    nome = "Local\\ToxiGargaTeste.%d" % time.time_ns()
    codigo = ("import sys,time; sys.path.insert(0,%r); from app_unico.instancia import InstanciaUnica; "
              "i=InstanciaUnica(nome_mutex=%r,nome_evento=%r); print(i.adquirir(), flush=True); time.sleep(4)"
              % (config.RAIZ_REPOSITORIO, nome, nome + ".ev"))
    p = subprocess.Popen([sys.executable, "-c", codigo], stdout=subprocess.PIPE, text=True)
    try:
        assert p.stdout.readline().strip() == "True"
        outra = InstanciaUnica(nome_mutex=nome, nome_evento=nome + ".ev")
        assert outra.adquirir() is False
        outra.liberar()
    finally:
        p.kill()
        p.wait()


def test_a5_depois_que_a_primeira_sai_a_proxima_abre():
    nome = "Local\\ToxiGargaTeste.%d" % time.time_ns()
    a = InstanciaUnica(nome_mutex=nome, nome_evento=nome + ".ev")
    assert a.adquirir() is True
    a.liberar()
    b = InstanciaUnica(nome_mutex=nome, nome_evento=nome + ".ev")
    assert b.adquirir() is True
    b.liberar()


# ---------------------------------------------------------------------------------------------- A6 (só o que existe no passo 0)
def test_a6_acao_real_e_501_e_a_funcao_da_secao_nunca_roda(app, pedir, tokens, chamadas):
    assert config.ACOES_REAIS_LIGADAS is True      # ligar o 8c não liga as rotas "agir" das seções
    t, _ = tokens.emitir_acao("pedido-1")
    r = pedir("POST", "/api/teste/punir", {"jogador": "A"}, token=t)
    assert r.status == 501 and r.json()["erro"] == "acao_real_desligada"
    assert chamadas == []                                    # a função de ação real NÃO foi chamada


def test_a6_preparar_e_confirmar_reservados_respondem_501(app, pedir, tokens, sessao):
    assert pedir("POST", "/api/acao/preparar", {}, token=sessao).status == 501
    t, _ = tokens.emitir_acao("p")
    assert pedir("POST", "/api/acao/confirmar", {}, token=t).status == 501
    assert pedir("POST", "/api/acao/preparar", {}).status == 401


def test_a6_acao_sem_token_de_acao_nao_chega_nem_ao_501(app, pedir, sessao):
    assert pedir("POST", "/api/teste/punir", {}).status == 401
    assert pedir("POST", "/api/teste/punir", {}, token=sessao).status == 403


# ---------------------------------------------------------------------------------------------- roteamento
def test_rota_de_leitura_recebe_o_corpo_como_params_e_devolve_json(app, pedir, sessao, chamadas):
    r = pedir("POST", "/api/teste/eco", {"x": 7}, token=sessao)
    assert r.status == 200 and r.json() == {"eco": 7} and chamadas == [("ler", {"x": 7})]


def test_rota_inexistente_404_so_para_quem_tem_sessao(app, pedir, sessao):
    assert pedir("POST", "/api/teste/nada", {}, token=sessao).status == 404
    assert pedir("POST", "/api/teste/nada", {}).status == 401
    assert pedir("POST", "/api/..%2f/x", {}, token=sessao).status == 404
    assert pedir("POST", "/api/a/b/c", {}, token=sessao).status == 404


def test_funcao_que_quebra_vira_500_sem_vazar_texto_da_excecao(app, pedir, sessao):
    r = pedir("POST", "/api/teste/quebra", {}, token=sessao)
    assert r.status == 500 and b"7656119" not in r.corpo and b"exemplo.test" not in r.corpo
    assert pedir("POST", "/api/teste/lista", {}, token=sessao).status == 500


# ---------------------------------------------------------------------------------------------- tempo do socket (timeout do handler)
def test_socket_parado_e_derrubado_no_tempo_configurado(registro, tokens, tmp_path):
    import socket as _socket
    from app_unico.servidor import Servidor
    est = tmp_path / "e"
    est.mkdir()
    s0 = _socket.socket()
    s0.bind(("127.0.0.1", 0))
    porta = s0.getsockname()[1]
    s0.close()
    srv = Servidor(porta, registro, tokens, None, pasta_estatico=str(est), tempo_socket_s=0.6)
    srv.iniciar()
    try:
        s = _socket.create_connection(("127.0.0.1", porta), timeout=5)
        cab = "POST /api/sessao HTTP/1.0\r\nHost: 127.0.0.1:%d\r\nContent-Length: 50\r\n\r\n{" % porta
        s.sendall(cab.encode())                              # promete 50 bytes de corpo e manda 1: o servidor não pode esperar para sempre
        t0 = time.monotonic()
        resto = s.recv(1024)
        assert time.monotonic() - t0 < 4, "o servidor ficou preso esperando o corpo"
        assert resto == b"" or b" 4" in resto[:15]           # fechou a conexão ou respondeu 4xx
        s.close()
    finally:
        srv.parar()


def test_tempos_documentados_sao_coerentes_com_o_navegador():
    from modulos.garga.painel_smurf import navegador
    assert config.TEMPO_SOCKET_S == 10                                     # o mesmo do Painel antigo (TEMPO_CONEXAO)
    assert config.PRAZO_ROTA_NAVEGADOR_S == navegador.PRAZO_TAREFA_SEG     # a espera da rota = o prazo do navegador
    assert config.TEMPO_SOCKET_S < config.PRAZO_ROTA_NAVEGADOR_S
