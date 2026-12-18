"""Escrita só neste PC (ROTAS_LOCAIS) e a seção `replay`. O motor é um servidor de mentira: nada vai ao Replay, à GC ou à rede."""
import json
import os
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace

import pytest

from app_unico.contrato import ErroDeRota, Registro, carregar_secoes
from app_unico.secoes.replay import api, motor


def porta_livre_qualquer():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


ESTADO = {"versao": "abc", "pausada": False, "limpas": ["9000009"], "disco": {"replays": 1.0, "demos": 2.0},
          "biblioteca": [{"id": "9000001", "falas": 3, "jogadores": "NickFalso"}],
          "atual": {"id": "9000002", "etapa": "Baixando", "pct": 10, "erro": None, "aviso": r"C:\Users\fulano\x.dem",
                    "log": ["NickFalso entrou"]},
          "fila": [{"id": "9000003", "alvo": "111"}], "feitas": [], "time": {"nome": "Fulano"}}


# ---------------------------------------------------------------- motor de mentira
@pytest.fixture
def replay(monkeypatch):
    m = SimpleNamespace(pedidos=[], estado=dict(ESTADO), status=200, resposta="ok", leituras={}, mp3={})

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _responde(self, status, corpo):
            dados = json.dumps(corpo).encode()
            self.send_response(status)
            self.send_header("Content-Length", str(len(dados)))
            self.end_headers()
            self.wfile.write(dados)

        def do_GET(self):
            if self.path == "/api/estado":
                return self._responde(200, m.estado)
            if self.path in m.mp3:
                self.send_response(200)
                self.send_header("Content-Type", "audio/mpeg")
                self.send_header("Content-Length", str(len(m.mp3[self.path])))
                self.end_headers()
                return self.wfile.write(m.mp3[self.path])
            self._responde(200 if self.path in m.leituras else 404, m.leituras.get(self.path, "não existe"))

        def do_POST(self):
            dados = self.rfile.read(int(self.headers["Content-Length"]))
            if self.path == "/api/voz/enviar":
                corpo = {"dados": dados, **{k: self.headers[k] for k in ("X-Nome", "X-Arquivo", "X-Partida")}}
            else:
                corpo = json.loads(dados)
            m.pedidos.append((self.path, corpo, self.headers.get("Origin")))
            self._responde(m.status, m.resposta)

    porta = porta_livre_qualquer()
    srv = ThreadingHTTPServer(("127.0.0.1", porta), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    monkeypatch.setenv("APP_UNICO_REPLAY_PORTA", str(porta))
    m.porta = porta
    yield m
    srv.shutdown()
    srv.server_close()


def _erro(funcao, params):
    with pytest.raises(ErroDeRota) as e:
        funcao(params)
    return e.value.status, e.value.codigo


# ---------------------------------------------------------------- contrato e servidor
def test_escrita_local_so_na_secao_da_lista_e_sem_deixar_rota_pela_metade():
    reg = Registro()
    with pytest.raises(ValueError):
        reg.adicionar("punir", ler={"a": lambda p: {}}, locais={"punir": lambda p: {}})
    assert reg.listar() == []


def test_as_secoes_de_verdade_registram_so_o_replay_como_local():
    reg = carregar_secoes()
    locais = {(s, r) for s, r, e in reg.listar() if e == "local"}
    assert locais and {s for s, _ in locais} == {"replay", "config_toxi", "config_garga", "conta", "atualizacao"} and "replay" not in reg.falhas
    assert {r for s, r in locais if s == "replay"} == set(api.ROTAS_LOCAIS)
    assert {r for s, r in locais if s == "config_toxi"} == {"salvar"}
    assert {r for s, r in locais if s == "config_garga"} == {"salvar", "abrir_logs", "equipe_conectar",
                                                             "equipe_desconectar"}


def test_rota_local_pede_token_ler_e_origin_e_o_agir_continua_501(app, pedir, sessao, tokens, registro, chamadas):
    registro.adicionar("replay", locais={"x": lambda p: chamadas.append(("local", p)) or {"ok": True}})
    assert pedir("POST", "/api/replay/x", {}).status == 401
    assert pedir("POST", "/api/replay/x", {}, token=sessao, origem="http://127.0.0.1:9").status == 403
    assert pedir("POST", "/api/replay/x", {}, token=sessao, host="exemplo.test").status == 421
    assert chamadas == []
    assert pedir("POST", "/api/replay/x", {"a": 1}, token=sessao).status == 200 and chamadas == [("local", {"a": 1})]
    acao, _ = tokens.emitir_acao("pedido")
    assert pedir("POST", "/api/teste/punir", {}, token=acao).status == 501 and [c for c in chamadas if c[0] == "agir"] == []


# ---------------------------------------------------------------- motor: lista fechada
def test_a_lista_do_motor_nao_alcanca_planilha_drive_apagar_nem_sair():
    caminhos = {c for c, _ in motor.ROTAS.values()}
    for proibido in ("gravar", "link_prova", "drive", "limpeza", "apagar", "chave", "sair", "enviar", "nome"):
        assert not any(proibido in c for c in caminhos), proibido


def test_nenhum_pedido_leva_o_campo_drive_nem_caminho_livre(replay):
    for rota, params in (("gerar", {"partidas": ["9000001"]}), ("preparar", {"semana": "Semana 98"}),
                         ("parar", {"alcance": "atual"})):
        api.ROTAS_LOCAIS[rota](params)
    assert [c for c, _, _ in replay.pedidos] == ["/api/gerar", "/api/preparar", "/api/parar"]
    assert all("drive" not in corpo and origem == f"http://127.0.0.1:{replay.porta}" for _, corpo, origem in replay.pedidos)
    assert replay.pedidos[0][1] == {"ids": "9000001", "alvo": "", "modelo": "large-v3-turbo", "abrir": False}


@pytest.mark.parametrize("rota, params", [
    ("gerar", {"partidas": ["9000001"], "drive": "G:\\Meu Drive"}), ("gerar", {"partidas": ["../x"]}),
    ("gerar", {"partidas": "9000001"}), ("gerar", {"partidas": []}), ("preparar", {"semana": "Semana 98; x"}),
    ("preparar", {"semana": "Semana 98", "modo": "tudo"}), ("extrair", {"semana": "Semana 98", "dias": "15"}),
    ("extrair", {"semana": "Semana 98", "limite": 5000}), ("parar", {"alcance": "tudo"}), ("pausa", {"pausar": "sim"}),
    ("veredito", {"semana": "Semana 98", "jogador": "1|2", "partida": "9000001", "decisao": "Nada"}),
    ("veredito", {"semana": "Semana 98", "jogador": "1", "partida": "9000001", "decisao": "Nada", "prova": "file:///c:/x"}),
    ("veredito", {"semana": "Semana 98", "jogador": "1", "partida": "9000001"}),
    ("final", {"semana": "Semana 98", "jogador": "1", "decisao": "x" * 121}),
    ("smurf_nova", {"perfis": [{"perfil": "111"}]}), ("smurf_nova", {"perfis": [{"perfil": "111"}] * 5}),
    ("smurf_nova", {"perfis": [{"perfil": "111"}, {"perfil": "111"}]}),
    ("smurf_nova", {"perfis": [{"perfil": "111"}, {"perfil": "https://mal.test/player/222"}]}),
    ("smurf_nova", {"perfis": [{"perfil": "111"}, {"perfil": "222", "gc": "333"}]}),
])
def test_valor_fora_da_regra_nao_chega_ao_motor(replay, rota, params):
    assert _erro(api.ROTAS_LOCAIS[rota], params)[0] == 400
    assert replay.pedidos == []


def test_replay_fechado_e_aviso_claro(monkeypatch):
    monkeypatch.setenv("APP_UNICO_REPLAY_PORTA", str(porta_livre_qualquer()))
    assert _erro(api.rota_estado, {}) == (503, "replay_fechado")
    assert _erro(api.rota_gerar, {"partidas": ["9000001"]}) == (503, "replay_fechado")


def test_quem_nao_e_o_replay_nao_recebe_escrita(replay):
    replay.estado = {"outro": "programa"}
    assert _erro(api.rota_gerar, {"partidas": ["9000001"]}) == (502, "nao_e_o_replay")
    assert replay.pedidos == []


@pytest.mark.parametrize("status, esperado", [(400, (409, "replay_recusou")), (500, (502, "replay_falhou"))])
def test_erro_do_replay_vira_codigo_sem_o_texto(replay, status, esperado):
    replay.status, replay.resposta = status, "NickFalso em C:\\Users\\fulano"
    assert _erro(api.rota_gerar, {"partidas": ["9000001"]}) == esperado


def test_estado_sai_sem_nick_log_caminho_ou_time(replay):
    r = api.rota_estado({})
    texto = json.dumps(r, ensure_ascii=False)
    for proibido in ("NickFalso", "fulano", "Fulano", "111", ".dem", "\"log\"", "\"time\""):
        assert proibido not in texto, proibido
    assert r["prontas"] == {"9000001": {"com_falas": True, "sem_log": False}} and r["fila"] == [{"id": "9000003", "tipo": "partida"}]
    assert r["atual"]["aviso"] == "Veja o registro no Replay GC."


# ---------------------------------------------------------------- smurf: a tela manda letra, nunca o ID
STEAM = "76561198000000001"
SMURF = {"comparacoes": [{"id": "smurf_0123abcd", "quando": "q", "perfis": [
    {"gc": "111", "nick": "Um", "audio": "perfil", "partidas": [{"lobby": "9000001", "estado": "pronta", "sid": STEAM,
                                                               "jogo": {"kills": 3, "segredo": STEAM}}]},
    {"gc": "222", "nick": "Dois", "partidas": []}]}]}


def test_smurf_estado_sai_com_letras_e_sem_id_nem_steam(replay):
    replay.leituras["/api/smurf"] = SMURF
    r = api.ROTAS_LER["smurf_estado"]({})
    texto = json.dumps(r)
    assert STEAM not in texto and '"111"' not in texto and "gc" not in texto
    assert [p["letra"] for p in r["comparacoes"][0]["perfis"]] == ["A", "B"]
    assert r["comparacoes"][0]["perfis"][0]["partidas"][0]["jogo"] == {"kills": 3}


def test_a_letra_vira_o_id_no_python(replay):
    replay.leituras["/api/smurf"] = SMURF
    api.ROTAS_LOCAIS["smurf_refazer"]({"comparacao": "smurf_0123abcd", "letra": "B", "partida": "9000001"})
    api.ROTAS_LOCAIS["smurf_mais"]({"comparacao": "smurf_0123abcd"})
    assert replay.pedidos[0][1] == {"id": "smurf_0123abcd", "gc": "222", "lobby": "9000001"}
    assert replay.pedidos[1][1] == {"id": "smurf_0123abcd"}


@pytest.mark.parametrize("params", [{"comparacao": "smurf_0123abcd", "letra": "C"}, {"comparacao": "smurf_ffffffff", "letra": "A"},
                                    {"comparacao": "smurf_0123abcd", "letra": "A", "gc": "999"},
                                    {"comparacao": "../x", "letra": "A"}, {"comparacao": "smurf_0123abcd"}])
def test_smurf_recusa_id_solto_letra_ou_comparacao_errada(replay, params):
    replay.leituras["/api/smurf"] = SMURF
    assert _erro(api.ROTAS_LOCAIS["smurf_reler"], params)[0] in (400, 404)
    assert replay.pedidos == []


def test_smurf_nova_manda_so_o_formulario_conferido(replay):
    replay.resposta = {"id": "smurf_0123abcd", "perfis": [{"gc": "111", "nick": "NickFalso"}]}
    r = api.ROTAS_LOCAIS["smurf_nova"]({"perfis": [{"perfil": "111"},
                                                   {"perfil": "https://gamersclub.com.br/player/222", "partidas": " 9000001 "}]})
    assert r == {"ok": True, "comparacao": "smurf_0123abcd"}
    assert replay.pedidos[0][1] == {"perfis": [{"gc": "111", "partidas": ""},
                                               {"gc": "https://gamersclub.com.br/player/222", "partidas": "9000001"}]}


# ---------------------------------------------------------------- Voz e Chat
VOZ = {"jogadores": [{"sid": STEAM, "nome": "Um", "gc": "111", "audio": True,
                      "falas": [{"ini": 1.5, "fim": 2.0, "texto": "primeira 10.0.0.1"}, {"ini": 3.0, "fim": 4.0, "texto": "segunda."}]}]}
CHAT = {"mensagens": [{"hora": "20:00", "nome": "Um &amp;amp; So", "texto": "oi"}, {"hora": "20:01", "nome": "Dois", "texto": ".kick"},
                      {"hora": "20:02", "nome": "Um &amp;amp; So", "texto": "tchau"}],
        "times": [{"nome": "T1", "jogadores": [{"nome": "Um & So", "gc": "111"}]}], "reportados": ["111"],
        "log": [{"hora": "20:00", "texto": f"entrou 10.0.0.1:27005 {STEAM}"}]}


@pytest.fixture
def voz(replay):
    replay.leituras["/api/voz/partida/9000001"] = VOZ
    replay.leituras["/api/chat/partida/9000001"] = CHAT
    r = api.ROTAS_LER["voz_partida"]({"partida": "9000001"})
    return SimpleNamespace(ref=r["jogadores"][0]["ref"], tela=r)


def test_voz_e_chat_saem_sem_steam_e_sem_ip(replay, voz):
    chat = api.ROTAS_LER["chat_partida"]({"partida": "9000001"})
    for texto in (json.dumps(voz.tela), json.dumps(chat)):
        assert STEAM not in texto and "10.0.0.1" not in texto
    assert chat["mensagens"][0]["nome"] == "Um & So" and chat["mensagens"][0]["reportado"] is True
    assert chat["mensagens"][1]["comando"] is True and chat["mensagens"][1]["reportado"] is False


def test_prova_de_voz_usa_o_texto_do_replay_e_nao_vai_ao_drive(replay, voz):
    replay.resposta = {"jogadores": []}
    replay.resposta = {"titulo": "Um - 9000001", "drive": None, "erro": "", "texto": "Voice: segunda"}
    r = api.ROTAS_LOCAIS["voz_prova"]({"partida": "9000001", "ref": voz.ref, "frases": [{"i": 1, "ini": 3.0}]})
    corpo = replay.pedidos[0][1]
    assert corpo["voz"] == ["segunda."] and corpo["sid"] == STEAM and "drive" not in corpo and "chat" not in corpo
    assert r["texto"] == "Voice: segunda" and "drive" not in r


@pytest.mark.parametrize("frases, esperado", [([{"i": 1, "ini": 1.5}], 409), ([{"i": 9, "ini": 1.5}], 409), ([], 400),
                                              ([{"i": -1, "ini": 1.5}], 400), ([{"i": 0, "ini": 1.5, "texto": "forjado"}], 400)])
def test_frase_que_mudou_ou_forjada_nao_gera_prova(replay, voz, frases, esperado):
    assert _erro(api.ROTAS_LOCAIS["voz_prova"], {"partida": "9000001", "ref": voz.ref, "frases": frases})[0] == esperado
    assert replay.pedidos == []


def test_prova_do_chat_agrupa_por_autor_com_o_texto_do_replay(replay, voz):
    replay.resposta = {"jogadores": [{"nome": "Um & So", "titulo": "t", "link": "", "erro": ""}]}
    api.ROTAS_LOCAIS["chat_prova"]({"partida": "9000001", "mensagens": [{"i": 2, "hora": "20:02"}, {"i": 0, "hora": "20:00"}]})
    corpo = replay.pedidos[0][1]
    assert "drive" not in corpo and len(corpo["jogadores"]) == 1
    j = corpo["jogadores"][0]
    assert j["gc"] == "111" and j["bruto"] == "Um &amp;amp; So" and [m["texto"] for m in j["mensagens"]] == ["oi", "tchau"]
    assert _erro(api.ROTAS_LOCAIS["chat_prova"], {"partida": "9000001", "mensagens": [{"i": 0, "hora": "99:99"}]})[0] == 409


@pytest.mark.parametrize("params", [{"tipo": "partida", "ref": "9000001", "titulo": ".."},
                                    {"tipo": "partida", "ref": "9000001", "titulo": "a\\b"},
                                    {"tipo": "avulsa", "ref": "9000001", "titulo": "x"},
                                    {"tipo": "outro", "ref": "9000001", "titulo": "x"}])
def test_abrir_prova_nao_sai_da_pasta_de_provas(replay, params):
    assert _erro(api.ROTAS_LOCAIS["voz_abrir_prova"], params)[0] == 400
    assert replay.pedidos == []


def test_extrair_voz_aceita_um_dos_dois_jeitos(replay, voz):
    api.ROTAS_LOCAIS["voz_extrair"]({"partida": "9000001", "jogador": "222"})
    api.ROTAS_LOCAIS["voz_extrair"]({"partida": "9000001", "ref": voz.ref})
    assert [p[1] for p in replay.pedidos] == [{"id": "9000001", "gc": "222", "sid": ""},
                                              {"id": "9000001", "gc": "111", "sid": STEAM}]
    for ruim in ({"partida": "9000001"}, {"partida": "9000001", "jogador": "1", "ref": voz.ref}):
        assert _erro(api.ROTAS_LOCAIS["voz_extrair"], ruim)[0] == 400


# ---------------------------------------------------------------- áudio
@pytest.fixture
def arquivos(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    from app_unico import config
    from app_unico.arquivos import IndiceArquivos
    from app_unico.secoes.replay import audios
    raiz = os.path.join(config.pasta_dados(), "arquivos")
    os.makedirs(raiz)
    indice = IndiceArquivos(raiz)
    monkeypatch.setattr(audios, "_indice", indice)
    return SimpleNamespace(indice=indice, audios=audios)


def test_audio_e_copiado_para_a_pasta_do_app_e_registrado(replay, voz, arquivos):
    replay.leituras["/api/smurf"] = SMURF
    replay.mp3[f"/smurf/audio/smurf_0123abcd/222/perfil.mp3"] = b"som-do-smurf"
    replay.mp3[f"/voz/audio/9000001/{STEAM}.mp3"] = b"som-da-voz"
    for r, esperado in ((api.ROTAS_LER["smurf_audio"]({"comparacao": "smurf_0123abcd", "letra": "B", "nome": "perfil"}), b"som-do-smurf"),
                        (api.ROTAS_LER["voz_audio"]({"partida": "9000001", "ref": voz.ref}), b"som-da-voz")):
        caminho, caso, mime = arquivos.indice.abrir(r["arquivo"])
        assert caso == r["caso"] and mime == "audio/mpeg" and open(caminho, "rb").read() == esperado
        assert STEAM not in os.path.basename(caminho)
    assert _erro(api.ROTAS_LER["voz_audio"], {"item": "voz_0123abcd"}) == (404, "audio_nao_pronto")
    arquivos.audios.limpar(agora=time.time() + 3 * 3600)
    assert os.listdir(arquivos.audios.pasta()) == []


def test_audio_so_de_caminho_da_lista(replay, arquivos):
    for pedacos in (("../x",), ("voz_0123abcd/../..",)):
        with pytest.raises(ErroDeRota):
            motor.baixar_audio("voz_avulsa", pedacos, os.path.join(arquivos.audios.pasta(), "x.mp3"))


# ---------------------------------------------------------------- partida pela demo (E2)
@pytest.fixture
def baixados(tmp_path, monkeypatch):
    downloads, demos = tmp_path / "Downloads", tmp_path / "Demos_GC"
    (downloads / "sub").mkdir(parents=True)
    (demos / "Replay").mkdir(parents=True)
    (downloads / "partida ç.dem").write_bytes(b"D" * (3 * (1 << 20) + 7))
    (downloads / "voz.mp3").write_bytes(b"som")
    (downloads / "senhas.txt").write_text("x")
    (downloads / "vazio.dem").write_bytes(b"")
    (downloads / "sub" / "fundo.dem").write_bytes(b"x")
    (demos / "Replay" / "gc.dem").write_bytes(b"gc")
    (demos / "Replay" / "gravacao.mp3").write_bytes(b"x")
    monkeypatch.setenv("APP_UNICO_DOWNLOADS", str(downloads))
    monkeypatch.setenv("APP_UNICO_REPLAY_DEMOS", str(demos))
    return {a["nome"]: a for a in api.ROTAS_LER["arquivos"]({})["arquivos"]}


def test_lista_so_demo_e_audio_das_duas_pastas_sem_caminho(baixados, tmp_path):
    assert set(baixados) == {"partida ç.dem", "voz.mp3", "gc.dem"}
    assert str(tmp_path) not in json.dumps(list(baixados.values()))


def test_a_demo_escolhida_chega_inteira_ao_replay_e_o_original_fica(replay, baixados, tmp_path):
    replay.resposta = {"id": "voz_0123abcd"}
    r = api.ROTAS_LOCAIS["arquivo_enviar"]({"ref": baixados["partida ç.dem"]["ref"], "partida": "9000001"})
    caminho, corpo, origem = replay.pedidos[0]
    original = (tmp_path / "Downloads" / "partida ç.dem").read_bytes()
    assert r == {"ok": True, "item": "voz_0123abcd"} and caminho == "/api/voz/enviar" and corpo["dados"] == original
    assert corpo["X-Nome"] == "partida%20%C3%A7" and corpo["X-Partida"] == "9000001" and origem.endswith(str(replay.porta))


@pytest.mark.parametrize("params", [{"ref": "0" * 16}, {"ref": "../../x"}, {"caminho": "C:/x.dem"},
                                    {"ref": "0" * 16, "caminho": "C:/x.dem"}])
def test_so_vai_arquivo_da_lista(replay, baixados, params):
    assert _erro(api.ROTAS_LOCAIS["arquivo_enviar"], params)[0] in (400, 404)
    assert replay.pedidos == []


def test_envio_nao_vai_para_quem_nao_e_o_replay(replay, baixados):
    replay.estado = {"outro": 1}
    assert _erro(api.ROTAS_LOCAIS["arquivo_enviar"], {"ref": baixados["voz.mp3"]["ref"]}) == (502, "nao_e_o_replay")
    assert replay.pedidos == []


@pytest.mark.skipif(os.name != "nt", reason="junção é do Windows")
def test_juncao_dentro_de_demos_nao_entra_e_o_nome_sai_sem_steam(tmp_path, baixados):
    import _winapi
    fora = tmp_path / "fora"
    fora.mkdir()
    (fora / "alheia.dem").write_bytes(b"x")
    _winapi.CreateJunction(str(fora), str(tmp_path / "Demos_GC" / "atalho"))
    (tmp_path / "Downloads" / f"{STEAM}.dem").write_bytes(b"x")
    nomes = [a["nome"] for a in api.ROTAS_LER["arquivos"]({})["arquivos"]]
    assert "alheia.dem" not in nomes and "[steam].dem" in nomes and STEAM not in json.dumps(nomes)


# ---------------------------------------------------------------- links
@pytest.fixture
def navegador(monkeypatch):
    from app_unico.secoes.replay import links
    abertos = []
    monkeypatch.setattr(links.webbrowser, "open", lambda u: abertos.append(u) or True)
    return abertos


def test_perfil_e_planilha_so_nos_destinos_fixos(replay, navegador):
    planilha = "https://docs.google.com/spreadsheets/d/abcdefghij_-123/edit"
    replay.leituras["/api/report"] = {"planilha": planilha, "semanas": []}
    api.ROTAS_LOCAIS["abrir_perfil"]({"jogador": "111"})
    api.ROTAS_LOCAIS["abrir_planilha"]({})
    assert navegador == ["https://gamersclub.com.br/player/111", planilha]


@pytest.mark.parametrize("url", ["", "https://mal.test/x", "file:///C:/x", "https://docs.google.com.mal.test/spreadsheets/d/abcdefghij",
                                 "https://docs.google.com/spreadsheets/d/abcdefghij/edit\nhttps://mal.test"])
def test_planilha_estranha_nao_abre(replay, navegador, url):
    replay.leituras["/api/report"] = {"planilha": url}
    assert _erro(api.ROTAS_LOCAIS["abrir_planilha"], {}) == (502, "planilha_desconhecida") and navegador == []


@pytest.mark.parametrize("params", [{"jogador": "1/../x"}, {"jogador": "https://mal.test"}, {"url": "https://mal.test"}, {}])
def test_perfil_nao_aceita_endereco(navegador, params):
    assert _erro(api.ROTAS_LOCAIS["abrir_perfil"], params)[0] == 400 and navegador == []


def test_erro_do_replay_chega_inteiro_e_com_o_registro():
    from app_unico import falhas_fundo
    from app_unico.secoes.replay import api as replay_api
    erro = ("A janela do Chrome foi fechada (ou travou) enquanto o programa lia o site em C:\\Users\\x\\perfil e https://site.exemplo/a "
            "com 10.0.0.1 e 76561198000000001. Extraia de novo.")
    bruto = {"id": "Semana 7", "tipo": "extrair", "etapa": "Redash", "pct": 39, "erro": erro,
             "log": ["10:00:01  Abrindo o Metabase", "10:03:00  Redash: 6 de 20 jogadores"]}
    item = replay_api._andamento(bruto)
    assert "Chrome foi fechada" in item["erro"] and "C:\\Users" not in item["erro"] and "https://" not in item["erro"]
    assert "10.0.0.1" not in item["erro"] and "76561198000000001" not in item["erro"]
    assert item["registro"][-1].endswith("6 de 20 jogadores")
    falha = falhas_fundo.anexar("replay", "estado", {"atual": None, "feitas": [item]})["falha"]
    assert falha["o_que"].startswith("Extração Semana 7:") and "Chrome foi fechada" in falha["o_que"]
    assert falha["registro"] == item["registro"] and "navegador do Replay" in falha["por_que"]
