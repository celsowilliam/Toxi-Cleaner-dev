"""Histórico do Replay (só leitura) sobre o banco do importador. Só dados FALSOS em pasta temporária."""
import hashlib
import json
import os

import pytest

from app_unico import contrato
from app_unico.contrato import ErroDeRota, Registro
from app_unico.secoes.historico_replay import api, consulta
from app_unico.secoes.partida_dados import importador

CAB = "Semana;Nº planilha;IDGC;Nick;idPartida;Mapa;Data do report;Round;Motivo;ID do reporter;Nick do reporter;Nome no jogo;urlDemo"
LINHAS = [
    # semana 98: jogador 111 (duas partidas), jogador 333
    "Semana 98;1;111;Álvaro;9000001;de_mirage;d;4;TOXICIDADE;222;Rita;x;http://exemplo.test/a.dem",
    "Semana 98;2;111;Álvaro;9000001;de_mirage;d;4;toxico;223;Beto;x;http://exemplo.test/a.dem",
    "Semana 98;3;333;Carla;9000002;de_inferno;d;7;ANTIJOGO;222;Rita;x;http://exemplo.test/b.dem",
    # semana 99: jogador 111 de novo (com outro nick), jogador 444 sem veredito
    "Semana 99;1;111;alvaro_novo;9000003;de_nuke;d;0;TOXICIDADE;224;Duda;x;http://exemplo.test/c.dem",
    "Semana 99;2;444;Davi;9000004;de_mirage;d;11;ANTIJOGO;222;Rita;x;http://exemplo.test/d.dem",
]


def _json(caminho, obj):
    os.makedirs(os.path.dirname(caminho), exist_ok=True)
    with open(caminho, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False)


@pytest.fixture
def banco(tmp_path):
    raiz = tmp_path / "o" / "ReplayGC"
    d = str(raiz / "dados")
    os.makedirs(d)
    with open(os.path.join(d, "partidas_report_toxi.csv"), "w", encoding="utf-8-sig") as f:
        f.write(CAB + "\n" + "\n".join(LINHAS) + "\n")
    _json(os.path.join(d, "vereditos_report.json"), {
        "Semana 98|111|9000001": {"decisao": "Cartão 2", "texto": "frase falsa", "prova": "https://drive.exemplo.test/p1 javascript:alert(1) http://exemplo.test/p2", "quando": "01/01/2026 10:00"},
        "Semana 98|333|9000002": {"decisao": "Nada", "texto": "", "prova": "", "quando": "02/01/2026 10:00"},
        "Semana 99|111|9000003": {"decisao": "Ban", "texto": "pesado", "prova": "", "quando": "08/01/2026 10:00"}})
    _json(os.path.join(d, "finais_report.json"), {"Semana 98|111": {"decisao": "Cartão 2", "partidas": ["9000001"], "texto": "x", "quando": "q"}})
    _json(os.path.join(d, "replay_9000001", "info.json"), {"titulo": "t", "mapa": "de_mirage", "falas": 5})
    _json(os.path.join(d, "replay_9000002", "info.json"), {"titulo": "t", "mapa": "de_inferno", "falas": 0})
    _json(str(raiz / "registro" / "itens" / "partida-9000001-ana.json"),
          {"tipo": "partida", "id": "9000001", "pessoa": "Ana", "quando": "01/01/2026 12:00", "analisados": ["111"], "estado": "feito", "semana": "Semana 98",
           "vereditos": {"111": {"decisao": "Cartão 2", "texto": "frase falsa", "quando": "01/01/2026 10:00"}}})
    _json(str(raiz / "registro" / "itens" / "semana-semana-98-ana.json"), {"tipo": "semana", "id": "Semana 98", "pessoa": "Ana", "estado": "extraida", "analisados": [], "vereditos": {}})
    caminho = str(tmp_path / "destino" / "partida_dados.db")
    importador.importar(str(raiz), caminho)
    return caminho


@pytest.fixture(autouse=True)
def apontar(banco, monkeypatch):
    monkeypatch.setenv("APP_UNICO_PARTIDA_DADOS_DB", banco)


# ---------------------------------------------------------------- contrato
def test_so_leitura_e_sem_acoes():
    assert set(api.ROTAS_LER) == {"resumo", "semanas", "buscar", "jogador", "quadro"} and api.ROTAS_AGIR == {}
    reg = contrato.carregar_secoes()
    assert "historico_replay" not in reg.falhas
    assert {e for s, r, e in reg.listar() if s == "historico_replay"} == {"ler"}


def test_nao_escreve_no_banco_nem_o_modifica(banco):
    def impressao():
        with open(banco, "rb") as f:
            return hashlib.sha256(f.read()).hexdigest(), os.stat(banco).st_mtime_ns
    antes = impressao()
    for rota, p in ((api.rota_resumo, {}), (api.rota_semanas, {}), (api.rota_buscar, {"q": "alvaro"}), (api.rota_jogador, {"id_gc": "111"}),
                    (api.rota_quadro, {"tipo": "partida"})):
        rota(p)
    assert impressao() == antes


def test_codigo_nao_escreve_nem_usa_rede():
    import re
    pasta = os.path.dirname(api.__file__)
    for nome in os.listdir(pasta):
        if nome.endswith(".py"):
            codigo = open(os.path.join(pasta, nome), encoding="utf-8").read()
            assert not re.search(r"\b(INSERT|UPDATE|DELETE|DROP|CREATE)\s", codigo), nome
            assert not re.search(r"^\s*(import|from)\s+(requests|urllib|socket|http|selenium|playwright|websocket|subprocess)\b", codigo, re.M), nome
            assert not re.search(r"open\([^)]*['\"][wa]b?['\"]", codigo), nome
            for proibido in ("senhas.md", "milkz-gc", "kustomer", "supabase"):
                assert proibido not in codigo.lower(), (nome, proibido)


# ---------------------------------------------------------------- consultas
def test_resumo(banco):
    r = api.rota_resumo({})
    assert (r["jogadores"], r["partidas"], r["casos"], r["sem_veredito"]) == (3, 4, 4, 1) and r["importado_em"]


def test_semanas_da_mais_nova_para_a_mais_antiga():
    s = api.rota_semanas({})["semanas"]
    assert [x["semana"] for x in s] == ["Semana 99", "Semana 98"]
    assert s[0] == {"semana": "Semana 99", "casos": 2, "jogadores": 2, "com_veredito": 1}
    assert s[1] == {"semana": "Semana 98", "casos": 2, "jogadores": 2, "com_veredito": 2}


def test_buscar_por_nick_sem_acento_e_sem_caixa():
    r = api.rota_buscar({"q": "ALVARO"})
    assert [(p["id_gc"], p["n_casos"]) for p in r["pessoas"]] == [("111", 2)]
    assert r["pessoas"][0]["outros_nicks"] and r["partidas"] == []


def test_buscar_por_id_da_gc_e_por_partida():
    assert [p["id_gc"] for p in api.rota_buscar({"q": "333"})["pessoas"]] == ["333"]
    r = api.rota_buscar({"q": "9000001"})
    assert [c["partida"] for c in r["partidas"]] == ["9000001"] and r["pessoas"] == []
    c = r["partidas"][0]
    assert c["decisao"] == "Cartão 2" and c["decisao_final"] == "Cartão 2" and c["pronta"] is True and c["n_reports"] == 2
    assert c["reportado_por"] == ["Beto", "Rita"] and c["rounds"] == [5] and c["motivos"] == ["Toxicidade"]


def test_provas_so_http_e_https():
    c = api.rota_buscar({"q": "9000001"})["partidas"][0]
    assert c["provas"] == ["https://drive.exemplo.test/p1", "http://exemplo.test/p2"]            # sem javascript:


def test_caso_sem_veredito_e_partida_nao_pronta():
    c = api.rota_buscar({"q": "9000004"})["partidas"][0]
    assert c["decisao"] == "" and c["provas"] == [] and c["rounds"] == [12] and c["pronta"] is False
    assert api.rota_buscar({"q": "9000002"})["partidas"][0]["pronta"] is False                   # info.json com 0 falas


def test_jogador_com_numeros_e_casos_novos_primeiro():
    r = api.rota_jogador({"id_gc": "111"})
    assert r["nick"] == "alvaro_novo" and r["outros_nicks"] == ["Álvaro"]
    assert r["numeros"] == {"reports": 3, "pessoas_reportaram": 3, "partidas": 2, "semanas": 2, "cartoes": 1, "bans": 1, "sem_veredito": 0}
    assert [c["semana"] for c in r["casos"]] == ["Semana 99", "Semana 98"]
    assert all(not k.startswith("_") for c in r["casos"] for k in c)                             # nada interno vaza


def test_jogador_sem_casos_e_id_invalido():
    for ruim in ("999999", ):
        with pytest.raises(ErroDeRota) as e:
            api.rota_jogador({"id_gc": ruim})
        assert (e.value.status, e.value.codigo) == (404, "jogador_sem_casos")
    for ruim in ("", "12", "abc", "1; DROP", "../1", None, 111.5):
        with pytest.raises(ErroDeRota) as e:
            api.rota_jogador({"id_gc": ruim})
        assert e.value.status == 400


def test_quadro_do_time():
    q = api.rota_quadro({"tipo": "partida", "id": "9000001"})["quadro"]
    assert len(q) == 1 and q[0]["pessoa"] == "Ana" and q[0]["estado"] == "feito" and q[0]["n_analisados"] == 1
    assert q[0]["decisoes"] == {"111": {"decisao": "Cartão 2", "quando": "01/01/2026 10:00"}}
    assert "texto" not in json.dumps(q) and "frase falsa" not in json.dumps(q)                   # o texto do veredito não vai no quadro
    assert len(api.rota_quadro({"tipo": "semana"})["quadro"]) == 1
    assert len(api.rota_quadro({})["quadro"]) == 1 and api.rota_quadro({"tipo": "partida", "id": "1"})["quadro"] == []


# ---------------------------------------------------------------- entradas ruins e banco ausente
@pytest.mark.parametrize("q", [None, "", " a ", "x" * 61, 123, ["a"], {"a": 1}])
def test_busca_invalida(q):
    with pytest.raises(ErroDeRota) as e:
        api.rota_buscar({"q": q})
    assert (e.value.status, e.value.codigo) == (400, "busca_invalida")


@pytest.mark.parametrize("p", [{"tipo": "outro"}, {"tipo": "partida", "id": "../x"}, {"tipo": "partida", "id": "a" * 41}, {"tipo": "partida", "id": "1; DROP"}])
def test_quadro_invalido(p):
    with pytest.raises(ErroDeRota) as e:
        api.rota_quadro(p)
    assert e.value.status == 400


def test_pedido_que_nao_e_objeto():
    for rota in api.ROTAS_LER.values():
        with pytest.raises(ErroDeRota) as e:
            rota([1])
        assert e.value.codigo == "pedido_invalido"


def test_sql_na_busca_e_so_texto(banco):
    r = api.rota_buscar({"q": "'; DROP TABLE reports; --"})
    assert r["pessoas"] == [] and r["partidas"] == []
    assert api.rota_resumo({})["casos"] == 4                                                     # nada foi apagado


def test_sem_banco_importado_responde_404(monkeypatch, tmp_path):
    monkeypatch.setenv("APP_UNICO_PARTIDA_DADOS_DB", str(tmp_path / "nao_existe.db"))
    for rota, p in ((api.rota_resumo, {}), (api.rota_semanas, {}), (api.rota_buscar, {"q": "ab"}), (api.rota_quadro, {})):
        with pytest.raises(ErroDeRota) as e:
            rota(p)
        assert (e.value.status, e.value.codigo) == (404, "banco_nao_importado")


def test_banco_corrompido_ou_sem_tabelas_responde_503_sem_texto(monkeypatch, tmp_path):
    ruim = tmp_path / "ruim.db"
    ruim.write_bytes(b"isto nao e um sqlite" * 50)
    monkeypatch.setenv("APP_UNICO_PARTIDA_DADOS_DB", str(ruim))
    with pytest.raises(ErroDeRota) as e:
        api.rota_resumo({})
    assert (e.value.status, e.value.codigo) == (503, "banco_indisponivel")
    import sqlite3
    vazio = tmp_path / "vazio.db"
    sqlite3.connect(vazio).close()
    monkeypatch.setenv("APP_UNICO_PARTIDA_DADOS_DB", str(vazio))
    with pytest.raises(ErroDeRota) as e:
        api.rota_semanas({})
    assert e.value.codigo == "banco_indisponivel"


def test_busca_nao_vai_para_o_log(caplog):
    import logging
    with caplog.at_level(logging.DEBUG):
        api.rota_buscar({"q": "alvaro"})
        api.rota_jogador({"id_gc": "111"})
    assert "alvaro" not in caplog.text.lower() and "111" not in caplog.text


# ---------------------------------------------------------------- pelo servidor
@pytest.fixture
def registro():
    reg = Registro()
    reg.adicionar("historico_replay", ler=api.ROTAS_LER)
    return reg


def test_pelo_servidor_leitura_200_e_sem_token_401(pedir, sessao):
    r = pedir("POST", "/api/historico_replay/buscar", {"q": "alvaro"}, token=sessao)
    assert r.status == 200 and r.json()["pessoas"][0]["id_gc"] == "111"
    assert pedir("POST", "/api/historico_replay/buscar", {"q": "alvaro"}).status == 401
    assert pedir("POST", "/api/historico_replay/buscar", {"q": "a"}, token=sessao).status == 400
