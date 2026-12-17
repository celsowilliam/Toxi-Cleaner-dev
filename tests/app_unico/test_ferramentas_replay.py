"""Ferramentas do Replay (passo 4): arquivos antigos, demos da semana e diagnóstico. Só pastas FALSAS em pasta temporária.

Usa os módulos de verdade do Replay GC (`limpeza`, `report_dados`, `diagnostico_partida`...) apontados para dados e demos falsos por
variável de ambiente, ANTES de qualquer rota. Nenhuma demo real, nenhum navegador, nenhuma ação na GC/EMAC."""
import hashlib
import http.server
import json
import os
import re
import socket
import subprocess
import sys
import threading
import time

import pytest

from app_unico import contrato
from app_unico.contrato import ErroDeRota, Registro
from app_unico.secoes.ferramentas_replay import adaptador, api
from app_unico.secoes.smurf_voz import adaptador as sv_adaptador
from app_unico.secoes.smurf_voz import api as sv_api

REPLAY = sv_adaptador.pasta_replay()
pytestmark = pytest.mark.skipif(not os.path.isfile(os.path.join(REPLAY, "limpeza.py")), reason="Replay GC não está ao lado do worktree")

CAB = "Semana;Nº planilha;IDGC;Nick;idPartida;Mapa;Data do report;Round;Motivo;ID do reporter;Nick do reporter;Nome no jogo;urlDemo"
STEAM_FALSO = "76561190000000001"
DIA = 86400


def _quando(dias):
    return time.strftime("%d/%m/%Y %H:%M", time.localtime(time.time() - dias * DIA))


def _grava(caminho, conteudo="x"):
    os.makedirs(os.path.dirname(caminho), exist_ok=True)
    modo = "wb" if isinstance(conteudo, bytes) else "w"
    with open(caminho, modo, **({} if modo == "wb" else {"encoding": "utf-8"})) as f:
        f.write(conteudo)


def _data_js(jogador_nick="Apelido Falso"):
    return "window.DADOS = " + json.dumps({"mapa": "de_mirage", "rounds": [{"r": 1}, {"r": 2}], "chat": [{"hora": "1", "nick": jogador_nick, "texto": "oi"}],
                                           "jogadores": {STEAM_FALSO: {"nome": jogador_nick, "gc": "111", "time": 2}},
                                           "falas": {STEAM_FALSO: [{"ini": 1.0, "fim": 3.0, "texto": "fala falsa"}]},
                                           "voz": {STEAM_FALSO: [[0, 5]]}}) + ";"


def _partida_completa(dados, ident, demo_nome=None, demos=None):
    pasta = os.path.join(dados, f"replay_{ident}")
    _grava(os.path.join(pasta, "data.js"), _data_js())
    for nome in ("index.html", "app.js", "versao.js", "mapa.png"):
        _grava(os.path.join(pasta, nome), "x" * 50)
    _grava(os.path.join(pasta, "audio", "a.wav"), b"RIFF" + b"0" * 2000)
    _grava(os.path.join(pasta, "cache", "voz.json"), "{}")
    _grava(os.path.join(pasta, "info.json"), json.dumps({"titulo": "t", "falas": 1, "jogadores": "x", "demo": demo_nome or ""}))
    _grava(os.path.join(pasta, "provas", "prova.txt"), "link da prova")
    if demo_nome:
        _grava(os.path.join(demos, "Replay", demo_nome), b"DEMO" * 500)


@pytest.fixture
def mundo(tmp_path, monkeypatch):
    dados, demos = str(tmp_path / "dados"), str(tmp_path / "Demos_GC")
    os.makedirs(dados)
    os.makedirs(demos)
    monkeypatch.setenv("APP_UNICO_REPLAY_DADOS", dados)
    monkeypatch.setenv("APP_UNICO_REPLAY_DEMOS", demos)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "Local"))
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        monkeypatch.setenv("APP_UNICO_REPLAY_PORTA", str(s.getsockname()[1]))      # ninguém escuta: Replay clássico "fechado"
    linhas = [
        f"Semana 98;1;111;Apelido Falso;9000001;de_mirage;d;4;TOXICIDADE;222;Reporter Falso;x;http://exemplo.test/a1.dem",
        f"Semana 98;2;333;Outro Falso;9000002;de_inferno;d;7;ANTIJOGO;222;Reporter Falso;x;http://exemplo.test/a2.dem",
        f"Semana 98;3;444;Mais Um;9000003;de_nuke;d;1;TOXICIDADE;222;Reporter Falso;x;http://exemplo.test/a3.dem",
        f"Semana 98;4;555;Quarto;9000004;de_nuke;d;1;TOXICIDADE;222;Reporter Falso;x;http://exemplo.test/a4.dem",
    ]
    _grava(os.path.join(dados, "partidas_report_toxi.csv"), "\ufeff" + CAB + "\n" + "\n".join(linhas) + "\n")
    _grava(os.path.join(dados, "vereditos_report.json"), json.dumps({
        "Semana 98|111|9000001": {"decisao": "Cartão 1", "texto": "t", "prova": "https://drive.exemplo.test/p", "quando": _quando(1)},
        "Semana 98|444|9000003": {"decisao": "Nada", "texto": "", "prova": "", "quando": _quando(1)},
        "Semana 98|555|9000004": {"decisao": "Nada", "texto": "", "prova": "", "quando": _quando(1)}}))
    _grava(os.path.join(dados, "rascunhos_report.json"), json.dumps({"9000002|333": {"texto": "r", "prova": "", "nome": "n", "gc": "333"}}))
    _grava(os.path.join(dados, "finais_report.json"), "{}")
    _partida_completa(dados, "9000001", "a1.dem", demos)                       # decidida, completa
    _partida_completa(dados, "9000002", "a2.dem", demos)                       # SEM veredito
    pasta3 = os.path.join(dados, "replay_9000003")                              # decidida mas SEM data.js e SEM resumo
    _grava(os.path.join(pasta3, "audio", "a.wav"), b"RIFF" + b"0" * 500)
    _grava(os.path.join(pasta3, "info.json"), json.dumps({"titulo": "t", "demo": "a3.dem"}))
    _grava(os.path.join(demos, "Replay", "a3.dem"), b"DEMO3" * 100)
    pasta4 = os.path.join(dados, "replay_9000004")                              # já limpa: só o resumo
    _grava(os.path.join(pasta4, "resumo.json"), "{}")
    _grava(os.path.join(pasta4, "info.json"), "{}")
    adaptador.definir_modulos(None)
    _purgar()
    yield types_ns(dados=dados, demos=demos, tmp=tmp_path)
    adaptador.definir_modulos(None)
    sv_adaptador.definir_replay(None)
    sv_adaptador.definir_ficha(None)
    _purgar()


def types_ns(**k):
    import types
    return types.SimpleNamespace(**k)


def _purgar():
    raiz = os.path.normcase(REPLAY) + os.sep
    for nome, mod in list(sys.modules.items()):
        arq = getattr(mod, "__file__", None) or ""
        if arq and os.path.normcase(os.path.abspath(arq)).startswith(raiz):
            sys.modules.pop(nome, None)


def _foto(pasta, so=None):
    """{caminho relativo: (hash, mtime)} de todos os arquivos (ou só dos que casam com `so`)."""
    f = {}
    for atual, _, nomes in os.walk(pasta):
        for n in nomes:
            c = os.path.join(atual, n)
            rel = os.path.relpath(c, pasta)
            if so and not re.search(so, rel.replace("\\", "/")):
                continue
            with open(c, "rb") as fh:
                f[rel] = (hashlib.sha256(fh.read()).hexdigest(), os.stat(c).st_mtime_ns)
    return f


def _existe(mundo, *partes, demo=False):
    return os.path.exists(os.path.join(mundo.demos if demo else mundo.dados, *partes))


NAO_TOCAR = r"(^|/)(info\.json|provas/.*|vereditos_report\.json|rascunhos_report\.json|finais_report\.json|partidas_report_toxi\.csv)$"


def _limpar_semana(mundo, com_sem=False, com_soltas=False):
    previa = api.rota_semana_previa({"semana": "Semana 98", "com_sem_veredito": com_sem, "com_soltas": com_soltas})
    return api.rota_semana_limpar({"semana": "Semana 98", "com_sem_veredito": com_sem, "com_soltas": com_soltas, "previa_id": previa["previa_id"]})


# ---------------------------------------------------------------- contrato
def test_rotas_so_apagam_em_agir_e_a_secao_carrega():
    assert set(api.ROTAS_LER) == {"estado", "antigos_previa", "semana_previa", "diagnostico", "antigos_preparar"}
    assert set(api.ROTAS_AGIR) == {"antigos_apagar", "semana_limpar"}
    reg = contrato.carregar_secoes()
    assert "ferramentas_replay" not in reg.falhas
    assert {(r, e) for s, r, e in reg.listar() if s == "ferramentas_replay"} == \
        {("estado", "ler"), ("antigos_previa", "ler"), ("semana_previa", "ler"), ("diagnostico", "ler"), ("antigos_preparar", "ler"),
         ("antigos_apagar", "agir"), ("semana_limpar", "agir")}


@pytest.fixture
def registro():
    reg = Registro()
    reg.adicionar("ferramentas_replay", ler=api.ROTAS_LER, agir=api.ROTAS_AGIR)
    return reg


def test_pelo_servidor_apagar_exige_token_acao_e_responde_501_sem_apagar(mundo, pedir, sessao, tokens):
    antes = _foto(mundo.dados) | {"demos/" + k: v for k, v in _foto(mundo.demos).items()}
    for rota in ("semana_limpar",):                 # a limpeza da semana segue pelo Replay (ConfirmarAcao); o app só libera os antigos
        corpo = {"semana": "Semana 98", "previa_id": "x", "demos": ["9000001"]}
        assert pedir("POST", f"/api/ferramentas_replay/{rota}", corpo, token=sessao).status == 403
        assert pedir("POST", f"/api/ferramentas_replay/{rota}", corpo, token=tokens.emitir_acao("p")[0]).status == 501
    assert antes == _foto(mundo.dados) | {"demos/" + k: v for k, v in _foto(mundo.demos).items()}


def test_pelo_servidor_antigos_so_apaga_com_o_token_do_preparar_e_os_mesmos_ids(mundo, pedir, sessao, tokens):
    _antigos(mundo)
    rota = "/api/ferramentas_replay/antigos_apagar"
    corpo = {"demos": ["9000001"]}
    assert pedir("POST", rota, corpo, token=sessao).status == 403                                   # token de sessão não apaga
    assert pedir("POST", rota, corpo, token=tokens.emitir_acao("inventado")[0]).status == 401         # pedido que ninguém preparou
    assert _existe(mundo, "Replay", "a1.dem", demo=True)
    pre = pedir("POST", "/api/ferramentas_replay/antigos_preparar", corpo, token=sessao)
    assert pre.status == 200 and "pedido" not in pre.json() and pre.json()["demos"] == 1
    token = pre.json()["token"]
    assert pedir("POST", rota, {"demos": ["9000002"]}, token=token).status in (401, 403, 409)        # outros ids: recusa
    assert _existe(mundo, "Replay", "a1.dem", demo=True)
    pre = pedir("POST", "/api/ferramentas_replay/antigos_preparar", corpo, token=sessao)
    feito = pedir("POST", rota, corpo, token=pre.json()["token"])
    assert feito.status == 200 and feito.json()["demos"] == 1
    assert not _existe(mundo, "Replay", "a1.dem", demo=True) and _existe(mundo, "Replay", "a2.dem", demo=True)


def test_pelo_servidor_a_leitura_funciona(mundo, pedir, sessao):
    r = pedir("POST", "/api/ferramentas_replay/semana_previa", {"semana": "Semana 98"}, token=sessao)
    assert r.status == 200 and {i["id"] for i in r.json()["partidas"]} == {"9000001", "9000002"}


# ---------------------------------------------------------------- trava: nada de notas externas, Popen intacto
def test_o_adaptador_esvazia_a_lista_de_notas_externas_e_nao_troca_o_popen(mundo):
    original = subprocess.Popen.__init__
    m = adaptador.modulos()
    assert m.report_dados.COFRES == [] and m.report_dados.decisoes("Semana 98", "111") == {}
    assert subprocess.Popen.__init__ is original and "_sem_janela" not in vars(subprocess.Popen)
    assert m.report_dados.dados_report()["obsidian"] is False


def test_codigo_da_secao_nao_chama_o_apagar_do_replay_e_nao_remove_na_api():
    pasta = os.path.dirname(api.__file__)
    api_cod = open(os.path.join(pasta, "api.py"), encoding="utf-8").read()
    ada_cod = open(os.path.join(pasta, "adaptador.py"), encoding="utf-8").read()
    assert not re.search(r"os\.remove|rmtree|unlink|shutil", api_cod)              # quem apaga é o adaptador e o Replay, em um lugar só
    assert "limpeza.apagar(" not in ada_cod and ".apagar(" not in api_cod
    for cod in (api_cod, ada_cod):
        assert not re.search(r"^\s*(import|from)\s+(requests|selenium|playwright|websocket|subprocess)\b", cod, re.M)
        for proibido in ("senhas.md", "milkz-gc", "supabase"):
            assert proibido not in cod.lower()
    assert not re.search(r"^\s*(import|from)\s+(socket|urllib)", api_cod, re.M)             # rede só no adaptador, e só na própria máquina
    assert set(re.findall(r"https?://[^\s\"'{/:]+", ada_cod)) == {"http://127.0.0.1"}
    assert 'connect(("127.0.0.1"' in ada_cod


# ---------------------------------------------------------------- Replay clássico: estado
def _servidor_classico(corpo, status=200):
    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            dados = corpo.encode() if isinstance(corpo, str) else json.dumps(corpo).encode()
            self.send_response(status)
            self.send_header("Content-Length", str(len(dados)))
            self.end_headers()
            self.wfile.write(dados)

        def log_message(self, *a):
            pass
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def test_estado_fechado_aberto_e_ilegivel(mundo, monkeypatch):
    assert api.rota_estado({}) == {"ok": True, "replay_classico": "fechado", "ocupadas": []}
    srv = _servidor_classico({"atual": {"id": "9000002"}, "fila": [{"id": "9000001"}, {"id": 9000009}]})
    try:
        monkeypatch.setenv("APP_UNICO_REPLAY_PORTA", str(srv.server_address[1]))
        assert api.rota_estado({}) == {"ok": True, "replay_classico": "aberto", "ocupadas": ["9000001", "9000002", "9000009"]}
    finally:
        srv.shutdown()
    for corpo in ("isto não é json", [1, 2], {"fila": "ruim"}):
        srv = _servidor_classico(corpo)
        try:
            monkeypatch.setenv("APP_UNICO_REPLAY_PORTA", str(srv.server_address[1]))
            assert api.rota_estado({})["replay_classico"] == "ilegivel"
        finally:
            srv.shutdown()


# ---------------------------------------------------------------- demos da semana: prévia
def test_semana_previa_lista_o_que_sairia_e_bloqueia_a_partida_sem_resumo(mundo):
    r = api.rota_semana_previa({"semana": "Semana 98"})
    por_id = {i["id"]: i for i in r["partidas"]}
    assert set(por_id) == {"9000001", "9000002"}                                   # 9000003 (sem resumo) e 9000004 (já limpa) fora
    assert por_id["9000001"]["apagara"] is True and por_id["9000002"]["apagara"] is False and por_id["9000002"]["decidida"] is False
    assert r["bloqueadas_sem_resumo"] == ["9000003"] and r["sem_veredito"] == 1 and r["ocupadas"] == 0
    assert r["mb_total"] == por_id["9000001"]["demo_mb"] + por_id["9000001"]["replay_mb"]
    assert re.fullmatch(r"[0-9a-f]{16}", r["previa_id"]) and r["replay_classico"] == "fechado"


def test_previa_id_muda_com_as_opcoes_e_e_estavel_sem_mudanca(mundo):
    a = api.rota_semana_previa({"semana": "Semana 98"})["previa_id"]
    assert a == api.rota_semana_previa({"semana": "Semana 98"})["previa_id"]
    assert a != api.rota_semana_previa({"semana": "Semana 98", "com_sem_veredito": True})["previa_id"]
    assert a != api.rota_semana_previa({"semana": "Semana 98", "com_soltas": True})["previa_id"]


def test_resposta_sem_caminho_nick_nem_steam(mundo):
    textos = json.dumps([api.rota_semana_previa({"semana": "Semana 98"}), api.rota_antigos_previa({}), api.rota_estado({})], ensure_ascii=False)
    for proibido in (str(mundo.tmp), "Apelido Falso", "Reporter Falso", STEAM_FALSO, "exemplo.test", ".dem", "C:\\", "Users"):
        assert proibido not in textos, proibido


@pytest.mark.parametrize("p,codigo", [
    ({}, "semana_invalida"), ({"semana": None}, "semana_invalida"), ({"semana": "Semana 98; DROP"}, "semana_invalida"),
    ({"semana": "../Semana 98"}, "semana_invalida"), ({"semana": "Semana 98", "com_soltas": "sim"}, "campo_invalido"),
    ({"semana": "Semana 98", "com_sem_veredito": 1}, "campo_invalido"), ({"semana": "Semana 77"}, "semana_nao_encontrada"),
])
def test_semana_previa_entradas_ruins(mundo, p, codigo):
    with pytest.raises(ErroDeRota) as e:
        api.rota_semana_previa(p)
    assert e.value.codigo == codigo and e.value.status in (400, 404)


# ---------------------------------------------------------------- demos da semana: limpar
def test_limpar_semana_apaga_o_pesado_guarda_o_resumo_e_nao_toca_no_resto(mundo):
    protegidos = _foto(mundo.dados, NAO_TOCAR)
    outra = _foto(mundo.dados, r"replay_9000002|replay_9000003|replay_9000004") | {"d/" + k: v for k, v in _foto(mundo.demos).items() if "a1.dem" not in k}
    r = _limpar_semana(mundo)
    assert (r["partidas"], r["sem_resumo"], r["soltas"]) == (1, [], 0) and r["mb"] >= 0
    for nome in ("data.js", "index.html", "app.js", "versao.js", "mapa.png"):
        assert not _existe(mundo, "replay_9000001", nome)
    assert not _existe(mundo, "replay_9000001", "audio") and not _existe(mundo, "replay_9000001", "cache")
    assert not _existe(mundo, "Replay", "a1.dem", demo=True)                                   # a demo da partida decidida saiu
    resumo = json.load(open(os.path.join(mundo.dados, "replay_9000001", "resumo.json"), encoding="utf-8"))
    assert resumo["partida"] == "9000001" and resumo["chat"] and resumo["falas"][STEAM_FALSO][0]["texto"] == "fala falsa"
    assert {k: v for k, v in _foto(mundo.dados, NAO_TOCAR).items()} == protegidos            # provas, info.json, vereditos, rascunhos, planilha
    assert (_foto(mundo.dados, r"replay_9000002|replay_9000003|replay_9000004") | {"d/" + k: v for k, v in _foto(mundo.demos).items() if "a1.dem" not in k}) == outra


def test_partida_sem_veredito_so_sai_se_pedir_e_a_sem_resumo_nunca(mundo):
    _limpar_semana(mundo)
    assert _existe(mundo, "replay_9000002", "data.js") and _existe(mundo, "Replay", "a2.dem", demo=True)
    r = _limpar_semana(mundo, com_sem=True)
    assert r["partidas"] == 1 and not _existe(mundo, "replay_9000002", "data.js") and _existe(mundo, "replay_9000002", "resumo.json")
    # a 9000003 (decidida, sem data.js e sem resumo) nunca é tocada, nem com todas as opções
    assert _existe(mundo, "replay_9000003", "audio", "a.wav") and _existe(mundo, "Replay", "a3.dem", demo=True)
    assert not _existe(mundo, "replay_9000003", "resumo.json")


def test_acao_exige_a_previa_e_recusa_se_a_lista_mudou(mundo):
    base = {"semana": "Semana 98", "com_sem_veredito": False, "com_soltas": False}
    for ruim in (None, "", 5):
        with pytest.raises(ErroDeRota) as e:
            api.rota_semana_limpar({**base, "previa_id": ruim})
        assert (e.value.status, e.value.codigo) == (400, "previa_obrigatoria")
    with pytest.raises(ErroDeRota) as e:
        api.rota_semana_limpar({**base, "previa_id": "0000000000000000"})
    assert (e.value.status, e.value.codigo) == (409, "previa_mudou")
    previa = api.rota_semana_previa(base)["previa_id"]
    # entre a tela e o clique entra um veredito na 9000002: a lista da prévia deixa de valer
    cam = os.path.join(mundo.dados, "vereditos_report.json")
    v = json.load(open(cam, encoding="utf-8"))
    v["Semana 98|333|9000002"] = {"decisao": "Nada", "texto": "", "prova": "", "quando": _quando(1)}
    json.dump(v, open(cam, "w", encoding="utf-8"))
    with pytest.raises(ErroDeRota) as e:
        api.rota_semana_limpar({**base, "previa_id": previa})
    assert e.value.codigo == "previa_mudou"
    assert _existe(mundo, "replay_9000001", "data.js") and _existe(mundo, "Replay", "a1.dem", demo=True)      # nada foi apagado
    # com as opções trocadas, a prévia de antes também não vale
    with pytest.raises(ErroDeRota):
        api.rota_semana_limpar({**base, "com_sem_veredito": True, "previa_id": previa})


def test_pedido_da_tela_nao_escolhe_arquivo(mundo):
    previa = api.rota_semana_previa({"semana": "Semana 98"})["previa_id"]
    r = api.rota_semana_limpar({"semana": "Semana 98", "previa_id": previa, "caminho": "../x", "demos": ["../../x"], "arquivos": ["a.dem"]})
    assert r["partidas"] == 1 and _existe(mundo, "replay_9000002", "data.js")
    assert os.path.exists(mundo.dados) and os.path.exists(os.path.join(mundo.dados, "vereditos_report.json"))


def test_partida_na_fila_do_replay_classico_nao_e_limpa(mundo, monkeypatch):
    srv = _servidor_classico({"atual": {"id": "9000001"}, "fila": []})
    try:
        monkeypatch.setenv("APP_UNICO_REPLAY_PORTA", str(srv.server_address[1]))
        previa = api.rota_semana_previa({"semana": "Semana 98"})
        item = {i["id"]: i for i in previa["partidas"]}["9000001"]
        assert item["ocupada"] is True and item["apagara"] is False and previa["ocupadas"] == 1
        r = api.rota_semana_limpar({"semana": "Semana 98", "previa_id": previa["previa_id"]})
        assert r["partidas"] == 0 and _existe(mundo, "replay_9000001", "data.js") and _existe(mundo, "Replay", "a1.dem", demo=True)
    finally:
        srv.shutdown()


def test_replay_classico_ilegivel_recusa_apagar_mas_a_previa_funciona(mundo, monkeypatch):
    srv = _servidor_classico("lixo")
    try:
        monkeypatch.setenv("APP_UNICO_REPLAY_PORTA", str(srv.server_address[1]))
        assert api.rota_semana_previa({"semana": "Semana 98"})["replay_classico"] == "ilegivel"
        for rota, p in ((api.rota_semana_limpar, {"semana": "Semana 98", "previa_id": "x"}),
                        (_apagar, {"demos": ["9000001"]})):
            with pytest.raises(ErroDeRota) as e:
                rota(p)
            assert (e.value.status, e.value.codigo) == (503, "replay_classico_ilegivel")
        assert _existe(mundo, "replay_9000001", "data.js")
    finally:
        srv.shutdown()


def test_se_o_resumo_nao_puder_ser_gravado_a_partida_fica_como_esta(mundo):
    _grava(os.path.join(mundo.dados, "replay_9000001", "data.js"), "window.DADOS = {quebrado")
    r = _limpar_semana(mundo)
    assert r["partidas"] == 0 and r["sem_resumo"] == ["9000001"]
    assert _existe(mundo, "replay_9000001", "audio", "a.wav") and _existe(mundo, "Replay", "a1.dem", demo=True)
    assert not _existe(mundo, "replay_9000001", "resumo.json")


def test_trava_vale_tambem_na_limpeza_por_jogador(mundo):
    """O Replay passa `jogador` como 3º argumento da prévia: o wrapper do adaptador tem de repassar."""
    m = adaptador.modulos()
    previa = m.limpeza.previa_semana("Semana 98", (), "444")                        # só a 9000003: sem resumo
    assert previa["partidas"] == [] and previa["bloqueadas_sem_resumo"] == ["9000003"]
    r = m.limpeza.limpar_semana("Semana 98", True, (), True, "111")                 # só a 9000001
    assert r["partidas"] == 1 and r["soltas"] == 0
    assert not _existe(mundo, "replay_9000001", "data.js") and _existe(mundo, "replay_9000002", "data.js")
    assert m.limpeza.limpar_semana("Semana 98", True, (), False, "444")["partidas"] == 0
    assert _existe(mundo, "replay_9000003", "audio", "a.wav") and _existe(mundo, "Replay", "a3.dem", demo=True)


# ---------------------------------------------------------------- demos soltas
def _demo_solta(mundo, nome, idade_h):
    caminho = os.path.join(mundo.demos, "Replay", nome)
    _grava(caminho, b"SOLTA" * 100)
    t = time.time() - idade_h * 3600
    os.utime(caminho, (t, t))
    return caminho


def test_soltas_so_com_a_opcao_e_nunca_a_de_comparacao_do_smurf_nem_a_recente(mundo):
    velha = _demo_solta(mundo, "velha.dem", 10)
    recente = _demo_solta(mundo, "recente.dem", 1)
    da_comparacao = _demo_solta(mundo, "smurf_aberto.dem", 10)
    sv_adaptador.definir_ficha(lambda: {"steams": [STEAM_FALSO, "76561190000000002"], "contas": {
        "A": {"emac": {"gc_id": "100001"}}, "B": {"emac": {"gc_id": "100002"}}}})
    cmp = sv_api.rota_preparar({"letras": ["A", "B"]})["comparacao"]["id"]
    backend = sv_adaptador.replay()
    backend.fila.clear()
    estado = backend._arq(cmp)
    d = json.load(open(estado, encoding="utf-8"))
    d["demos"] = [da_comparacao]
    json.dump(d, open(estado, "w", encoding="utf-8"))
    assert api.rota_semana_previa({"semana": "Semana 98"})["soltas"] == 1                       # só a velha
    _limpar_semana(mundo)                                                                        # sem a opção: nenhuma solta sai
    assert all(os.path.exists(c) for c in (velha, recente, da_comparacao))
    r = _limpar_semana(mundo, com_soltas=True)
    assert r["soltas"] == 1 and not os.path.exists(velha) and os.path.exists(recente) and os.path.exists(da_comparacao)


def test_sem_saber_as_demos_do_smurf_do_app_nenhuma_solta_e_apagada(mundo, monkeypatch):
    velha = _demo_solta(mundo, "velha.dem", 10)
    adaptador.modulos()
    monkeypatch.setattr(adaptador, "_protegidas", lambda: (_ for _ in ()).throw(RuntimeError("não deu")))
    previa = api.rota_semana_previa({"semana": "Semana 98", "com_soltas": True})
    assert previa["soltas"] == 0
    api.rota_semana_limpar({"semana": "Semana 98", "com_soltas": True, "previa_id": previa["previa_id"]})
    assert os.path.exists(velha)


# ---------------------------------------------------------------- arquivos antigos
def _envelhecer(mundo, ident, dias):
    for nome in ("data.js",):
        t = time.time() - dias * DIA
        os.utime(os.path.join(mundo.dados, f"replay_{ident}", nome), (t, t))


def _antigos(mundo):
    """9000001 e 9000003: veredito há 1 dia (nada vence). Vamos envelhecer os vereditos e o data.js."""
    cam = os.path.join(mundo.dados, "vereditos_report.json")
    v = json.load(open(cam, encoding="utf-8"))
    for k in v:
        v[k]["quando"] = _quando(70)
    json.dump(v, open(cam, "w", encoding="utf-8"))
    _envelhecer(mundo, "9000001", 90)
    _envelhecer(mundo, "9000002", 90)


def test_antigos_previa_lista_demo_e_replay_vencidos_e_bloqueia_a_sem_resumo(mundo):
    assert api.rota_antigos_previa({})["demos"] == [] and api.rota_antigos_previa({})["partidas"] == []      # nada venceu ainda
    _antigos(mundo)
    r = api.rota_antigos_previa({})
    assert {d["id"] for d in r["demos"]} == {"9000001", "9000003"} - {"9000003"}               # 9000003 vence, mas não tem resumo
    assert r["bloqueadas_sem_resumo"] == ["9000003"]
    assert {p["id"] for p in r["partidas"]} == {"9000001", "9000002"}                          # replays com mais de 60 dias
    assert all("caminho" not in d and "_caminho" not in d for d in r["demos"])
    assert r["total_mb"] >= 0 and re.fullmatch(r"[0-9a-f]{16}", r["previa_id"])


def test_antigos_apagar_tira_o_pesado_e_guarda_pasta_provas_info_e_resumo(mundo):
    _antigos(mundo)
    protegidos = _foto(mundo.dados, NAO_TOCAR)
    previa = api.rota_antigos_previa({})
    r = _apagar({"demos": ["9000001"], "partidas": ["9000001", "9000002"]})
    assert (r["demos"], r["partidas"], r["sem_resumo"]) == (1, 2, [])
    assert not _existe(mundo, "Replay", "a1.dem", demo=True) and _existe(mundo, "Replay", "a2.dem", demo=True)      # só a escolhida
    for ident in ("9000001", "9000002"):
        assert os.path.isdir(os.path.join(mundo.dados, f"replay_{ident}"))                      # a pasta NÃO é apagada (o `apagar` do Replay apagaria)
        assert _existe(mundo, f"replay_{ident}", "resumo.json") and not _existe(mundo, f"replay_{ident}", "data.js")
        assert not _existe(mundo, f"replay_{ident}", "audio") and not _existe(mundo, f"replay_{ident}", "cache")
    assert _foto(mundo.dados, NAO_TOCAR) == protegidos
    assert _existe(mundo, "replay_9000003", "audio", "a.wav") and _existe(mundo, "Replay", "a3.dem", demo=True)     # sem resumo: intocada


def _apagar(params):
    """Os dois passos do app: preparar (que daria o token) e apagar com o pedido dele."""
    return api.rota_antigos_apagar(params, api.rota_antigos_preparar(params)["pedido"])


def test_antigos_apagar_valida_o_pedido_e_os_itens(mundo):
    _antigos(mundo)
    casos = [({"demos": [], "partidas": []}, 400, "nada_selecionado"),
             ({"demos": ["../x"]}, 400, "ids_invalidos"),
             ({"demos": "9000001"}, 400, "ids_invalidos"),
             ({"demos": ["9000001"], "caminho": "../x"}, 400, "campo_invalido"),
             ({"todos": True, "demos": ["9000001"]}, 400, "campo_invalido"),
             ({"demos": ["9000003"]}, 409, "item_fora_da_previa"),                    # a sem resumo nem entra na lista
             ({"partidas": ["9999999"]}, 409, "item_fora_da_previa")]
    for p, status, codigo in casos:
        with pytest.raises(ErroDeRota) as e:
            api.rota_antigos_preparar(p)
        assert (e.value.status, e.value.codigo) == (status, codigo), p
    assert _existe(mundo, "Replay", "a1.dem", demo=True) and _existe(mundo, "replay_9000001", "data.js")


def test_antigos_pedido_e_de_uso_unico_e_preso_aos_mesmos_ids(mundo):
    _antigos(mundo)
    pedido = api.rota_antigos_preparar({"demos": ["9000001"]})["pedido"]
    for p, ident, status, codigo in (({"demos": ["9000001"]}, "outro", 401, "pedido_vencido"), ({"demos": ["9000001"]}, None, 401, "pedido_vencido"),
                                     ({"partidas": ["9000001"]}, pedido, 403, "pedido_diferente"),
                                     ({"demos": ["9000001"], "partidas": ["9000002"]}, pedido, 403, "pedido_diferente")):
        with pytest.raises(ErroDeRota) as e:
            api.rota_antigos_apagar(p, ident)
        assert (e.value.status, e.value.codigo) == (status, codigo)
    assert _existe(mundo, "Replay", "a1.dem", demo=True)
    api.rota_antigos_apagar({"demos": ["9000001"]}, pedido)
    assert not _existe(mundo, "Replay", "a1.dem", demo=True)
    with pytest.raises(ErroDeRota) as e:                                              # o mesmo pedido não vale duas vezes
        api.rota_antigos_apagar({"demos": ["9000001"]}, pedido)
    assert e.value.codigo == "pedido_vencido"


def test_antigos_todos_apaga_tudo_o_que_a_previa_lista_e_nada_alem(mundo):
    _antigos(mundo)
    protegidos = _foto(mundo.dados, NAO_TOCAR)
    r = _apagar({"todos": True})
    assert (r["demos"], r["partidas"], r["sem_resumo"]) == (1, 2, [])
    assert not _existe(mundo, "Replay", "a1.dem", demo=True) and _existe(mundo, "Replay", "a2.dem", demo=True)      # a2 não estava na lista de demos
    assert _foto(mundo.dados, NAO_TOCAR) == protegidos
    assert _existe(mundo, "replay_9000003", "audio", "a.wav") and _existe(mundo, "Replay", "a3.dem", demo=True)     # sem resumo: intocada


def test_antigos_demo_de_partida_com_data_js_ganha_resumo_antes_de_sair(mundo):
    _antigos(mundo)
    assert not _existe(mundo, "replay_9000001", "resumo.json")
    previa = api.rota_antigos_previa({})["previa_id"]
    _apagar({"demos": ["9000001"]})
    assert _existe(mundo, "replay_9000001", "resumo.json") and not _existe(mundo, "Replay", "a1.dem", demo=True)
    assert _existe(mundo, "replay_9000001", "data.js")                                           # o replay em si não foi pedido


def test_antigos_resumo_impossivel_deixa_a_partida_como_esta(mundo):
    _antigos(mundo)
    _grava(os.path.join(mundo.dados, "replay_9000001", "data.js"), "window.DADOS = {ruim")
    _envelhecer(mundo, "9000001", 90)
    previa = api.rota_antigos_previa({})["previa_id"]
    r = _apagar({"demos": ["9000001"], "partidas": ["9000001"]})
    assert (r["demos"], r["partidas"], r["sem_resumo"]) == (0, 0, ["9000001", "9000001"])
    assert _existe(mundo, "Replay", "a1.dem", demo=True) and _existe(mundo, "replay_9000001", "audio", "a.wav")


# ---------------------------------------------------------------- diagnóstico de voz
def test_diagnostico_mostra_J1_sem_nick_steam_nem_caminho(mundo):
    r = api.rota_diagnostico({"partida": "9000001"})
    assert r["partida"] == "9000001" and r["linhas"] == r["texto"].splitlines()
    assert "Partida 9000001" in r["texto"] and "J1 " in r["texto"] and "fila não consultada" in r["texto"]
    for proibido in ("Apelido Falso", STEAM_FALSO, str(mundo.tmp), "fala falsa", "Reporter Falso"):
        assert proibido not in r["texto"]
    assert "Reports na planilha: 1" in r["texto"]


def test_diagnostico_nao_altera_nada_nem_chama_a_rede(mundo, monkeypatch):
    import urllib.request
    monkeypatch.setattr(urllib.request, "urlopen", lambda *a, **k: (_ for _ in ()).throw(AssertionError("rede!")))
    antes = _foto(mundo.dados)
    api.rota_diagnostico({"partida": "9000001"})
    assert _foto(mundo.dados) == antes


def test_diagnostico_partida_inexistente_ou_ilegivel_e_entrada_ruim(mundo):
    r = api.rota_diagnostico({"partida": "123456"})
    assert "Pasta existe: False" in r["texto"] and "Sem data.js" in r["texto"]
    _grava(os.path.join(mundo.dados, "replay_9000001", "data.js"), "window.DADOS = {quebrado")
    with pytest.raises(ErroDeRota) as e:
        api.rota_diagnostico({"partida": "9000001"})
    assert (e.value.status, e.value.codigo) == (422, "partida_ilegivel")
    for ruim in ("", "abc", "../9000001", "1; DROP", None, 12.5, "1" * 13):
        with pytest.raises(ErroDeRota) as e:
            api.rota_diagnostico({"partida": ruim})
        assert (e.value.status, e.value.codigo) == (400, "partida_invalida"), ruim


def test_diagnostico_mascara_steam_que_sobrar(mundo, monkeypatch):
    m = adaptador.modulos()
    monkeypatch.setattr(m.diagnostico_partida, "main", lambda ident: print(f"vazou {STEAM_FALSO} e 76561190000000099"))
    assert "7656119" not in adaptador.diagnostico("1") and "<steam>" in adaptador.diagnostico("1")
    assert m.diagnostico_partida._fila.__name__ != "<lambda>"                                       # a troca da fila é desfeita


def test_pedido_que_nao_e_objeto():
    for rota in list(api.ROTAS_LER.values()) + list(api.ROTAS_AGIR.values()):
        with pytest.raises(ErroDeRota) as e:
            rota([1])
        assert e.value.codigo == "pedido_invalido"


# ---------------------------------------------------------------- alguém escuta, mas o pedido de estado falha: NUNCA "fechado"
def _escutando(monkeypatch):
    """Faz a sondagem achar alguém na porta (sem servidor de verdade), para provar o que acontece quando o pedido falha."""
    monkeypatch.setattr(adaptador, "_alguem_escuta", lambda porta: True)


@pytest.mark.parametrize("erro", [TimeoutError("estourou"), ConnectionResetError("caiu"), OSError("falhou"),
                                  __import__("urllib.error").error.URLError("sem resposta"), ValueError("lixo"),
                                  __import__("http.client").client.IncompleteRead(b"{"),
                                  __import__("http.client").client.BadStatusLine("lixo")])
def test_escutando_mas_pedido_falha_nao_e_fechado(mundo, monkeypatch, erro):
    _escutando(monkeypatch)
    monkeypatch.setattr(adaptador.urllib.request, "urlopen", lambda *a, **k: (_ for _ in ()).throw(erro))
    with pytest.raises(adaptador.ClassicoIlegivel):
        adaptador.ocupadas_do_classico()
    assert api.rota_estado({})["replay_classico"] == "ilegivel"                       # a leitura avisa, não diz "fechado"
    previa = api.rota_semana_previa({"semana": "Semana 98"})
    assert previa["replay_classico"] == "ilegivel"
    for rota, p in ((api.rota_semana_limpar, {"semana": "Semana 98", "previa_id": previa["previa_id"]}),
                    (_apagar, {"demos": ["9000001"]})):
        with pytest.raises(ErroDeRota) as e:
            rota(p)
        assert (e.value.status, e.value.codigo) == (503, "replay_classico_ilegivel")
    assert _existe(mundo, "replay_9000001", "data.js") and _existe(mundo, "Replay", "a1.dem", demo=True)      # nada foi apagado


def test_servidor_que_aceita_e_fecha_sem_responder_e_http_500_tambem_sao_ilegiveis(mundo, monkeypatch):
    for tipo in ("fecha", "500"):
        if tipo == "fecha":
            srv = socket.socket()
            srv.bind(("127.0.0.1", 0))
            srv.listen(5)
            porta = srv.getsockname()[1]
            threading.Thread(target=lambda: [srv.accept()[0].close() for _ in range(3)], daemon=True).start()
            fechar = srv.close
        else:
            http_srv = _servidor_classico({"erro": "x"}, status=500)
            porta, fechar = http_srv.server_address[1], http_srv.shutdown
        try:
            monkeypatch.setenv("APP_UNICO_REPLAY_PORTA", str(porta))
            with pytest.raises(adaptador.ClassicoIlegivel):
                adaptador.ocupadas_do_classico()
            with pytest.raises(ErroDeRota) as e:
                api.rota_semana_limpar({"semana": "Semana 98", "previa_id": "x"})
            assert e.value.codigo == "replay_classico_ilegivel"
        finally:
            fechar()
    assert _existe(mundo, "replay_9000001", "data.js")


def test_porta_sem_ninguem_continua_fechada(mundo):
    assert adaptador.ocupadas_do_classico() == ("fechado", set())


# ---------------------------------------------------------------- partidas sem demo (Limpar Toxi, 15/12)
def test_partidas_sem_demo_so_marca_quem_nao_tem_demo_nem_replay(mundo):
    _grava(os.path.join(mundo.demos, "Replay", "Demo 2026-11-17_2030_1_9000077_de_dust2__team-a_vs_team-b.dem"), b"D" * 100)
    # 9000001 tem replay pronto (data.js), 9000077 tem a demo no PC, 9000088 e 9000099 não têm nada
    sem = adaptador.partidas_sem_demo(["9000001", "9000077", "9000088", "9000099", "abc", "9000088"])
    assert sem == {"9000088", "9000099"}
    assert adaptador.partidas_sem_demo([]) == set()


def test_cards_da_analise_ganham_partida_e_sem_demo_sem_quebrar_os_outros(mundo, monkeypatch):
    from app_unico.secoes.limpar_toxi import api as lt
    _grava(os.path.join(mundo.demos, "Replay", "Demo 2026-11-17_2030_1_9000077_de_dust2__a_vs_b.dem"), b"D" * 100)

    class Motor:
        fichas = {"1": {"id_partida": "https://gamersclub.com.br/lobby/partida/9000077"}, "2": {"id_partida": "9000088"}, "3": {}}
    monkeypatch.setitem(lt._estado, "job", types_ns(_motor=Motor()))
    cards = [{"numero": n, "grupo": "valido", "motivo": ""} for n in ("1", "2", "3")]
    r = {c["numero"]: c for c in lt._com_demo(cards)}
    assert (r["1"]["partida"], r["1"]["sem_demo"]) == ("9000077", False)
    assert (r["2"]["partida"], r["2"]["sem_demo"]) == ("9000088", True)
    assert "partida" not in r["3"] and "sem_demo" not in r["3"]
