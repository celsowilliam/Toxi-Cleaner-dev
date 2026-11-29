"""Reports > Semana (passo 6): só leitura. Só pastas FALSAS em pasta temporária; o código do Replay é o de verdade.

Cada risco da análise de impacto tem aqui um teste que falha sem a proteção correspondente."""
import ast
import hashlib
import json
import logging
import os
import re
import socket
import subprocess
import sys
import time

import pytest

from app_unico import contrato
from app_unico.contrato import ErroDeRota, Registro
from app_unico.secoes.reports_semana import adaptador, api
from app_unico.secoes.smurf_voz import adaptador as sv_adaptador

REPLAY = sv_adaptador.pasta_replay()
pytestmark = pytest.mark.skipif(not os.path.isfile(os.path.join(REPLAY, "report_dados.py")), reason="Replay GC não está ao lado do worktree")

CAB = "Semana;Nº planilha;IDGC;Nick;idPartida;Mapa;Data do report;Round;Motivo;ID do reporter;Nick do reporter;Nome no jogo;urlDemo"
STEAM_A, STEAM_B = "76561190000000001", "76561190000000002"
NICK = "Apelido Falso"
LINHAS = [
    f"Semana 98;2;333;Outro Falso;9000002;de_inferno;22/10/26 18:12;7;ANTIJOGO;222;Reporter Falso;-;indisponível",
    f"Semana 98;1;111;{NICK};9000001;de_mirage;22/10/26 18:12;4;TOXICIDADE;222;Reporter Falso;-;http://exemplo.test/x__1__28000000__a1.dem",
    f"Semana 98;1;111;{NICK};9000001;de_mirage;22/10/26 18:20;5;TOXICIDADE;555;Segundo Reporter;-;http://exemplo.test/x__1__28000000__a1.dem",
    f"Semana 98;1;111;{NICK};9000001;de_mirage;22/10/26 18:20;5;CHEAT;555;Segundo Reporter;-;indisponível",
    f"Semana 99;1;444;Mais Um;9000003;de_nuke;29/10/26 18:12;1;TOXICIDADE;222;Reporter Falso;-;indisponível",
]


def _grava(caminho, conteudo):
    os.makedirs(os.path.dirname(caminho), exist_ok=True)
    with open(caminho, "w", encoding="utf-8", newline="") as f:
        f.write(conteudo if isinstance(conteudo, str) else json.dumps(conteudo, ensure_ascii=False))


def _csv(linhas=LINHAS, cab=CAB):
    return "﻿" + "".join(l + "\r\n" for l in [cab, *linhas])


RESUMO = {
    "partida": "9000004", "limpo_em": "20/11/2026 10:00", "mapa": "de_mirage", "ordem": [STEAM_A, STEAM_B],
    "jogadores": {STEAM_A: {"nome": NICK, "gc": "111", "time": 2}, STEAM_B: {"nome": "B Falso", "gc": "333", "time": 3}},
    "falas": {STEAM_A: [{"ini": 1.0, "fim": 2.0, "texto": f"entra em 203.0.113.7:27015 {STEAM_B}"}]},
    "chat": [{"tick": 64, "sid": STEAM_B, "nome": "B Falso", "time": True, "texto": "oi"}],
    "mortes": [{"tick": 10, "a": 0, "v": 1, "arma": "ak47", "tk": True}, {"tick": 11, "a": 1, "v": 0, "arma": "awp"}],
    "saidas": [{"tick": 20, "sid": STEAM_B, "tipo": "saiu", "motivo": "caiu"}, {"tick": 30, "sid": STEAM_B, "tipo": "entrou"}],
    "reports": [{"por": "Reporter Falso", "gc_por": "222", "reportado": NICK, "gc": "111", "motivo": "TOXICIDADE", "round": "4", "data": "x"}],
    "log": [{"texto": "linha do admin 198.51.100.4"}], "conexoes": [{"sid": STEAM_A}],
}


@pytest.fixture
def mundo(tmp_path, monkeypatch):
    dados, demos, semanas = tmp_path / "dados", tmp_path / "Demos_GC", tmp_path / "semanas"
    monkeypatch.setenv("APP_UNICO_REPLAY_DADOS", str(dados))
    monkeypatch.setenv("APP_UNICO_REPLAY_DEMOS", str(demos))
    monkeypatch.setenv("APP_UNICO_REPLAY_SEMANAS", str(semanas))
    monkeypatch.setattr(adaptador, "PAUSA_S", 0.01)
    monkeypatch.setattr(adaptador, "QUIETO_S", 0.0)       # os testes do arquivo parado ligam de volta
    _grava(str(dados / "partidas_report_toxi.csv"), _csv())
    _grava(str(dados / "vereditos_report.json"), {"Semana 98|111|9000001": {
        "decisao": "Cartão 1", "texto": "xingou", "prova": "https://drive.exemplo.test/p javascript:alert(1)", "quando": "26/11/2026 14:00"}})
    _grava(str(dados / "rascunhos_report.json"), {"9000001|333": {"texto": "colega", "prova": "", "nome": "Outro Falso", "gc": "333"}})
    _grava(str(dados / "finais_report.json"), {"Semana 98|111": {"decisao": "Cartão 2", "partidas": ["9000001"], "texto": "t", "obs": "o", "quando": "q"}})
    _grava(str(dados / "status_report.json"), {"333": {"banido": True, "quando": "q"}})
    _grava(str(dados / "replay_9000001" / "data.js"), "window.DADOS = {};")
    _grava(str(dados / "replay_9000001" / "info.json"), {"mapa": "de_mirage", "conferencia": ["Mapa diferente."]})
    _grava(str(dados / "replay_9000004" / "resumo.json"), RESUMO)
    _grava(str(demos / "Replay" / "x__1__28000000__a1.dem"), "DEMO")
    _grava(str(semanas / "Semana_98.json"), {"gravada": True})
    _grava(str(semanas / "Semana_99.json"), {"jogadores": []})
    adaptador.reiniciar()
    yield __import__("types").SimpleNamespace(tmp=tmp_path, dados=dados, demos=demos, semanas=semanas,
                                              csv=str(dados / "partidas_report_toxi.csv"),
                                              vereditos=str(dados / "vereditos_report.json"))
    adaptador.reiniciar()


def _foto(raiz):
    f = {}
    for atual, pastas, nomes in os.walk(raiz):
        for p in pastas:
            f[os.path.relpath(os.path.join(atual, p), raiz) + os.sep] = None
        for n in nomes:
            c = os.path.join(atual, n)
            with open(c, "rb") as fh:
                f[os.path.relpath(c, raiz)] = (hashlib.sha256(fh.read()).hexdigest(), os.stat(c).st_mtime_ns)
    return f


def _todas():
    return [api.rota_semanas({}), api.rota_linhas({"semana": "Semana 98"}), api.rota_vereditos({"semana": "Semana 98"}),
            api.rota_resumo({"partida": "9000004"})]


def _erro(funcao, params):
    with pytest.raises(ErroDeRota) as e:
        funcao(params)
    return e.value.status, e.value.codigo


# ---------------------------------------------------------------- contrato: nada grava
def test_so_leitura_e_nenhuma_acao_registrada():
    assert set(api.ROTAS_LER) == {"semanas", "linhas", "vereditos", "resumo"}
    assert api.ROTAS_AGIR == {}
    reg = contrato.carregar_secoes()
    assert "reports_semana" not in reg.falhas
    assert {(r, e) for s, r, e in reg.listar() if s == "reports_semana"} == {(r, "ler") for r in api.ROTAS_LER}


@pytest.fixture
def registro():
    reg = Registro()
    reg.adicionar("reports_semana", ler=api.ROTAS_LER, agir=api.ROTAS_AGIR)
    return reg


def test_pelo_servidor_nao_existe_rota_de_escrita_e_a_leitura_pede_token(mundo, pedir, sessao):
    antes = _foto(mundo.tmp / "dados")
    for rota in ("extrair", "resto", "preparar", "gravar", "veredito", "final", "finalizar", "planilha"):
        assert pedir("POST", f"/api/reports_semana/{rota}", {"semana": "Semana 98"}, token=sessao).status == 404
    assert pedir("POST", "/api/reports_semana/semanas", {}).status in (401, 403)
    r = pedir("POST", "/api/reports_semana/semanas", {}, token=sessao)
    assert r.status == 200 and [s["nome"] for s in r.json()["semanas"]] == ["Semana 98", "Semana 99"]
    assert antes == _foto(mundo.tmp / "dados")


def test_codigo_nao_importa_quem_age_nem_escreve():
    pasta = os.path.dirname(api.__file__)
    for nome in ("api.py", "adaptador.py"):
        arvore = ast.parse(open(os.path.join(pasta, nome), encoding="utf-8").read())
        importados = {a.name.split(".")[0] for n in ast.walk(arvore) if isinstance(n, ast.Import) for a in n.names}
        importados |= {(n.module or "").split(".")[0] for n in ast.walk(arvore) if isinstance(n, ast.ImportFrom)}
        assert not importados & {"extrair_semana", "admin_gc", "limpeza", "replay_app", "drive_link", "registro", "subprocess",
                                 "socket", "urllib", "http", "websocket", "requests", "selenium", "playwright", "shutil", "sqlite3"}
        atributos = {n.attr for n in ast.walk(arvore) if isinstance(n, ast.Attribute)}
        assert not atributos & {"makedirs", "mkdir", "remove", "unlink", "rmtree", "rename", "write", "dump", "utime", "touch"}
        modos = [a.value for n in ast.walk(arvore) if isinstance(n, ast.Call) and getattr(n.func, "id", "") == "open"
                 for a in n.args[1:2] if isinstance(a, ast.Constant)]
        assert all(m == "rb" for m in modos)


# ---------------------------------------------------------------- risco 1: ler escreve nos dados
def test_ler_nao_cria_nem_muda_nada_em_nenhuma_pasta(mundo):
    antes = _foto(mundo.tmp)
    _todas()
    assert _foto(mundo.tmp) == antes


def test_sem_pasta_nenhuma_da_erro_e_nao_cria_pasta(mundo, tmp_path, monkeypatch):
    for var in ("APP_UNICO_REPLAY_DADOS", "APP_UNICO_REPLAY_DEMOS", "APP_UNICO_REPLAY_SEMANAS"):
        monkeypatch.setenv(var, str(tmp_path / "nao_existe" / var))
    antes = _foto(tmp_path)
    assert _erro(api.rota_semanas, {}) == (404, "sem_planilha")
    assert _erro(api.rota_linhas, {"semana": "Semana 98"}) == (404, "sem_planilha")
    assert _erro(api.rota_resumo, {"partida": "9000004"}) == (404, "sem_resumo")
    assert _foto(tmp_path) == antes


def test_as_funcoes_que_gravam_do_modulo_do_replay_recusam(mundo):
    m = adaptador.modulo()
    for nome in ("salvar_veredito", "salvar_rascunho", "salvar_final", "completar_link"):
        with pytest.raises(RuntimeError, match="somente_leitura"):
            getattr(m, nome)("a", "b", "c", "d", "e", "f")


# ---------------------------------------------------------------- risco 2: notas externas, rede e subprocess
def test_nao_le_notas_externas_nem_troca_o_popen_e_nao_usa_o_modulo_compartilhado(mundo):
    original = subprocess.Popen.__init__
    m = adaptador.modulo()
    assert m.COFRES == [] and m.decisoes("Semana 98", "111") == {}
    assert subprocess.Popen.__init__ is original and "_sem_janela" not in vars(subprocess.Popen)
    assert m.__name__ == adaptador.NOME_PRIVADO


def test_ler_nao_abre_conexao(mundo, monkeypatch):
    def proibido(*a, **k):
        raise AssertionError("rede")
    monkeypatch.setattr(socket.socket, "connect", proibido)
    monkeypatch.setattr(socket, "create_connection", proibido)
    _todas()


# ---------------------------------------------------------------- conteúdo (a regra é a do Replay)
def test_semanas(mundo):
    r = api.rota_semanas({})
    assert r["somente_leitura"] is True and r["notas_externas"] is False
    assert r["semanas"][0] == {"nome": "Semana 98", "situacao": "gravada", "jogadores": 2, "partidas": 2, "reports": 3,
                               "sem_veredito": 0, "ignorados": 1}
    assert r["semanas"][1]["situacao"] == "extraida" and r["semanas"][1]["sem_veredito"] == 1


def test_linhas(mundo):
    r = api.rota_linhas({"semana": "Semana 98"})
    um, dois = r["jogadores"]
    assert (um["id_gc"], um["num"], um["finalizado"], um["decisao_final"], um["toxi"], um["reporters"]) == ("111", "1", True, "Cartão 2", 2, 2)
    p = um["partidas"][0]
    assert p["replay_pronto"] and not p["limpa"] and p["sem_log"] and p["demo_no_pc"] and p["lobby"] == "28000000"
    assert p["conferencia"] == ["Mapa diferente."] and p["tem_veredito"] and p["decisao"] == "Cartão 1"
    assert p["reports"][0] == {"por": "Reporter Falso", "id_reporter": "222", "motivo": "TOXICIDADE", "round": "4", "hora": "22/10 15:12"}
    assert dois["banido"] is True and dois["sem_veredito"] == 0 and dois["partidas"][0]["tem_demo_link"] is False


def test_mesma_montagem_do_replay(mundo):
    meu = adaptador.dados_report()
    m = adaptador._carregar()                       # outra cópia, lendo os arquivos do jeito do Replay
    m.CSV_PATH, m.DEMOS_ROOT = mundo.csv, str(mundo.demos)
    m.ARQ_VEREDITOS, m.ARQ_RASCUNHOS = mundo.vereditos, str(mundo.dados / "rascunhos_report.json")
    m.ARQ_FINAIS = str(mundo.dados / "finais_report.json")
    m.banidos = __import__("types").SimpleNamespace(status=lambda: {"333": {"banido": True}})
    assert meu == m.dados_report()


def test_situacao_usa_o_mesmo_nome_de_arquivo_do_replay():
    with open(os.path.join(REPLAY, "extrair_semana.py"), encoding="utf-8") as f:
        fonte = f.read()
    assert 'os.path.join(PASTA, re.sub(r"\\W+", "_", semana) + ".json")' in fonte
    assert '"ReplayGC", "semanas")' in fonte


def test_vereditos(mundo):
    r = api.rota_vereditos({"semana": "Semana 98"})
    assert r["vereditos"] == [{"id_gc": "111", "partida": "9000001", "decisao": "Cartão 1", "texto": "xingou",
                               "provas": ["https://drive.exemplo.test/p"], "quando": "26/11/2026 14:00"}]      # sem javascript:
    assert r["rascunhos"] == [{"partida": "9000001", "id_gc": "333", "nome": "Outro Falso", "texto": "colega", "provas": []}]
    assert r["finais"][0]["partidas"] == ["9000001"]


def test_resumo_sem_steam_sem_ip_sem_log(mundo):
    r = api.rota_resumo({"partida": "9000004"})
    texto = json.dumps(r)
    assert not re.search(r"7656119\d{10}|203\.0\.113|198\.51\.100", texto) and "log" not in r and "conexoes" not in r
    assert r["falas"][0]["linhas"][0]["texto"] == "entra em <ip> <steam>"
    assert r["tks"] == [{"tick": 10, "autor": "J1", "vitima": "J2", "arma": "ak47"}]
    assert r["saidas"] == [{"tick": 20, "j": "J2", "motivo": "caiu"}] and r["chat"][0]["j"] == "J2"


@pytest.mark.parametrize("rota,params,esperado", [
    ("linhas", {"semana": "../x"}, (400, "semana_invalida")), ("linhas", {}, (400, "semana_invalida")),
    ("vereditos", {"semana": 98}, (400, "semana_invalida")), ("linhas", {"semana": "Semana 1"}, (404, "semana_nao_encontrada")),
    ("resumo", {"partida": "..\\9"}, (400, "partida_invalida")), ("resumo", {"partida": "9000009"}, (404, "sem_resumo"))])
def test_entradas_ruins(mundo, rota, params, esperado):
    assert _erro(api.ROTAS_LER[rota], params) == esperado


# ---------------------------------------------------------------- risco 3: erro de leitura virar semana vazia ou pela metade
@pytest.mark.parametrize("conteudo", [
    "", "﻿", _csv()[:-30], _csv().rstrip("\r\n"), _csv(cab="Semana;Nick"), _csv([*LINHAS, "Semana 98;3;555"]),
    _csv([*LINHAS, 'Semana 98;3;555;"aspas abertas']),
    _csv([], cab="Semana;Nick"),                                    # cabeçalho cortado e sem linhas: não é "nenhuma semana"
    _csv([*LINHAS, LINHAS[-1].replace("indisponível", '"aspas sem fim')])])
def test_planilha_vazia_cortada_ou_torta_e_erro(mundo, conteudo):
    _grava(mundo.csv, conteudo)
    for rota, params in (("semanas", {}), ("linhas", {"semana": "Semana 98"}), ("vereditos", {"semana": "Semana 98"})):
        assert _erro(api.ROTAS_LER[rota], params) == (503, "planilha_ilegivel")


def test_planilha_so_com_cabecalho_e_vazia_de_verdade(mundo):
    _grava(mundo.csv, _csv([]))
    assert api.rota_semanas({})["semanas"] == []


def test_gravacao_pela_metade_que_termina_em_fim_de_linha_nao_passa(mundo, monkeypatch):
    """O clássico reescreve a planilha por cima: a 1ª leitura vê só parte das linhas; só vale a leitura repetida igual."""
    inteiro = _csv().encode("utf-8")
    parcial = _csv(LINHAS[:1]).encode("utf-8")
    sequencia = [parcial]
    real = adaptador._bytes

    def lendo(caminho):
        if caminho == mundo.csv and sequencia:
            return sequencia.pop(0)
        return real(caminho)
    monkeypatch.setattr(adaptador, "_bytes", lendo)
    assert len(api.rota_semanas({})["semanas"]) == 2 and real(mundo.csv) == inteiro


@pytest.mark.parametrize("arquivo,codigo", [
    ("vereditos_report.json", "vereditos_ilegiveis"), ("rascunhos_report.json", "rascunhos_ilegiveis"),
    ("finais_report.json", "finais_ilegiveis"), ("status_report.json", "banidos_ilegivel")])
@pytest.mark.parametrize("conteudo", ['{"Semana 98|111|90', "[1]", '{"a": 1}', ""])
def test_json_corrompido_e_erro_e_nao_sem_veredito(mundo, arquivo, codigo, conteudo):
    _grava(str(mundo.dados / arquivo), conteudo)
    assert _erro(api.rota_linhas, {"semana": "Semana 98"}) == (503, codigo)


def test_json_que_ainda_nao_existe_e_vazio(mundo):
    for nome in ("vereditos_report.json", "rascunhos_report.json", "finais_report.json", "status_report.json"):
        os.remove(mundo.dados / nome)
    assert api.rota_vereditos({"semana": "Semana 98"}) == {"ok": True, "semana": "Semana 98", "vereditos": [], "rascunhos": [], "finais": []}


def test_arquivo_trancado_e_erro(mundo, monkeypatch):
    real = adaptador._bytes

    def trancado(caminho):
        if caminho == mundo.vereditos:
            raise PermissionError(13, "em uso")
        return real(caminho)
    monkeypatch.setattr(adaptador, "_bytes", trancado)
    assert _erro(api.rota_semanas, {}) == (503, "vereditos_ilegiveis")


@pytest.mark.parametrize("conteudo", ["{", "{}", '{"jogadores": []}', "[]", '{"jogadores": {}, "chat": [1]}'])
def test_resumo_corrompido_e_erro(mundo, conteudo):
    _grava(str(mundo.dados / "replay_9000004" / "resumo.json"), conteudo)
    assert _erro(api.rota_resumo, {"partida": "9000004"}) == (503, "resumo_ilegivel")


def test_situacao_e_info_corrompidas_aparecem_como_erro(mundo):
    _grava(str(mundo.semanas / "Semana_98.json"), "{")
    _grava(str(mundo.dados / "replay_9000001" / "info.json"), "{")
    r = api.rota_linhas({"semana": "Semana 98"})
    assert r["situacao"] == "ilegivel" and r["jogadores"][0]["partidas"][0]["info_ilegivel"] is True


def test_replay_ler_outro_arquivo_falha_fechado(mundo):
    adaptador.modulo().dados_report = lambda: adaptador.modulo().open("outro.json")
    assert _erro(api.rota_semanas, {}) == (503, "leitura_inesperada")


# ---------------------------------------------------------------- risco 4: a leitura quebrar o Replay clássico aberto
def _troca(caminho, conteudo):
    """O que o clássico faz para salvar um veredito: `.tmp` e `os.replace`. No Windows falha se alguém estiver com o arquivo aberto."""
    _grava(caminho + ".novo", conteudo)
    os.replace(caminho + ".novo", caminho)


def test_o_classico_consegue_salvar_enquanto_a_secao_monta_a_resposta(mundo, monkeypatch):
    feitas = []
    m = adaptador.modulo()
    original = m._hora_brt

    def no_meio(texto):                              # chamado pelo Replay a cada linha, dentro do laço da planilha
        if not feitas:
            for caminho in (mundo.csv, mundo.vereditos):
                with open(caminho, "rb") as f:
                    conteudo = f.read().decode("utf-8")
                _troca(caminho, conteudo)
                feitas.append(caminho)
        return original(texto)
    m._hora_brt = no_meio
    api.rota_linhas({"semana": "Semana 98"})
    assert len(feitas) == 2


def test_o_arquivo_ja_esta_fechado_na_hora_de_interpretar(mundo, monkeypatch):
    real = adaptador.json.loads
    trocas = []

    def interpretando(texto, *a, **k):
        if not trocas and "Cart" in texto:
            _troca(mundo.vereditos, texto)           # com o arquivo aberto daria "acesso negado"
            trocas.append(1)
        return real(texto, *a, **k)
    monkeypatch.setattr(adaptador, "json", __import__("types").SimpleNamespace(loads=interpretando))
    api.rota_semanas({})
    assert trocas == [1]


def test_arquivo_que_nao_mudou_nao_e_aberto_de_novo_e_o_que_mudou_e(mundo, monkeypatch):
    _todas()
    abertos = []
    real = adaptador._bytes
    monkeypatch.setattr(adaptador, "_bytes", lambda c: abertos.append(c) or real(c))
    _todas()
    assert abertos == []
    _troca(mundo.vereditos, "{}")
    assert api.rota_vereditos({"semana": "Semana 98"})["vereditos"] == []
    assert abertos == [mundo.vereditos]


def test_nao_abre_enquanto_o_classico_esta_gravando(mundo, monkeypatch):
    monkeypatch.setattr(adaptador, "PAUSA_S", 0.05)
    tmp = mundo.vereditos + ".tmp"
    _grava(tmp, "{")
    real, vistos = adaptador._bytes, []
    sono = time.sleep

    def dorme(s):
        sono(s)
        if os.path.exists(tmp):
            os.remove(tmp)                           # o clássico terminou

    def lendo(caminho):
        if caminho == mundo.vereditos:
            vistos.append(os.path.exists(tmp))
        return real(caminho)
    monkeypatch.setattr(adaptador.time, "sleep", dorme)
    monkeypatch.setattr(adaptador, "_bytes", lendo)
    assert adaptador.ler(mundo.vereditos, adaptador._dicionario, "x")
    assert vistos == [False]


def test_com_a_gravacao_que_nao_termina_nao_abre_e_da_erro(mundo, monkeypatch):
    _grava(mundo.vereditos + ".tmp", "{")
    real, abertos = adaptador._bytes, []
    monkeypatch.setattr(adaptador, "_bytes", lambda c: abertos.append(c) or real(c))
    assert _erro(api.rota_semanas, {}) == (503, "vereditos_ilegiveis")
    assert mundo.vereditos not in abertos


def test_tmp_velho_de_uma_queda_nao_trava_a_leitura(mundo, monkeypatch):
    dormidas = []
    monkeypatch.setattr(adaptador.time, "sleep", dormidas.append)
    assert api.rota_semanas({})["ok"]
    sem_tmp, tmp = len(dormidas), mundo.vereditos + ".tmp"
    _grava(tmp, "{")
    velho = time.time() - 3600
    os.utime(tmp, (velho, velho))
    adaptador.reiniciar()
    dormidas.clear()
    assert api.rota_semanas({})["ok"] and len(dormidas) == sem_tmp          # nenhuma espera a mais pelo `.tmp` velho


# ---------------------------------------------------------------- risco 4: só abre arquivo parado
def test_arquivo_recem_mudado_so_e_aberto_depois_de_parar(mundo, monkeypatch):
    monkeypatch.setattr(adaptador, "QUIETO_S", 0.4)
    real, idades = adaptador._bytes, []

    def lendo(caminho):
        idades.append(time.time() - os.stat(caminho).st_mtime)
        return real(caminho)
    monkeypatch.setattr(adaptador, "_bytes", lendo)
    _troca(mundo.vereditos, '{"a": {}}')
    assert adaptador.ler(mundo.vereditos, adaptador._dicionario, "x") == {"a": {}}
    assert idades and min(idades) >= 0.4


def test_arquivo_que_nao_para_de_mudar_vira_erro_sem_ser_aberto(mundo, monkeypatch):
    monkeypatch.setattr(adaptador, "QUIETO_S", 60)
    monkeypatch.setattr(adaptador, "PRAZO_S", 0.1)
    abertos = []
    monkeypatch.setattr(adaptador, "_bytes", abertos.append)
    _grava(mundo.vereditos, "{}")
    with pytest.raises(adaptador.Ilegivel):
        adaptador.ler(mundo.vereditos, adaptador._dicionario, "x")
    assert abertos == []


ESCRITOR = """import os, sys, time
alvo = sys.argv[1]
falhas, n, fim = 0, 0, time.time() + 1.5
while time.time() < fim:
    n += 1
    with open(alvo + ".tmp", "wb") as f:
        f.write(('{"n%d": {}}' % n).encode())
    for tentativa in range(3):                   # insiste só por instantes: o `os.stat` da seção também nega a troca (µs)
        try:
            os.replace(alvo + ".tmp", alvo)
            break
        except OSError:
            time.sleep(0.002)
    else:
        falhas += 1                              # preso por vários ms seguidos: alguém abriu o arquivo
    if n == 1:
        print("pronto", flush=True)          # só depois da 1ª troca: o arquivo já está recém-mudado quando a seção olha
    time.sleep(0.005)
print(n, falhas)
"""


@pytest.mark.skipif(os.name != "nt", reason="comportamento do Windows")
def test_dois_processos_o_classico_grava_em_rajada_e_nenhuma_troca_falha(mundo, monkeypatch):
    """Outro processo troca o arquivo sem parar enquanto a seção tenta ler. A leitura é alongada (100 ms) para a colisão ser
    certa se a seção abrir no meio da rajada: sem a regra do arquivo parado, o `os.replace` do outro processo falha."""
    monkeypatch.setattr(adaptador, "QUIETO_S", 1.0)    # o valor real: PC carregado pausa o escritor por mais de meio segundo

    def lenta(caminho):
        with open(caminho, "rb") as f:
            time.sleep(0.1)
            return f.read()
    monkeypatch.setattr(adaptador, "_bytes", lenta)
    p = subprocess.Popen([sys.executable, "-c", ESCRITOR, mundo.vereditos], stdout=subprocess.PIPE, text=True)
    assert p.stdout.readline().strip() == "pronto"
    while p.poll() is None:
        try:
            adaptador.ler(mundo.vereditos, adaptador._dicionario, "x")
        except adaptador.Ilegivel:
            pass
    trocas, falhas = map(int, p.communicate(timeout=30)[0].split())
    assert trocas > 50 and falhas == 0
    assert adaptador.ler(mundo.vereditos, adaptador._dicionario, "x") == {f"n{trocas}": {}}       # parou: lê a última versão


# ---------------------------------------------------------------- risco 5: dado de jogador no log ou no erro
def test_log_e_erro_sem_dado_de_jogador(mundo, caplog):
    caplog.set_level(logging.DEBUG, logger="app_unico")
    _todas()
    m = adaptador.modulo()
    original = m.dados_report

    def quebra():
        raise KeyError(f"{NICK} {STEAM_A} {mundo.csv}")
    m.dados_report = quebra
    assert _erro(api.rota_semanas, {}) == (503, "dados_ilegiveis")
    m.dados_report = original
    _grava(mundo.vereditos, NICK)
    _erro(api.rota_semanas, {})
    assert "dados do Replay não montaram (KeyError)" in caplog.text and "vereditos_ilegiveis" in caplog.text
    for proibido in (NICK, STEAM_A, "111", str(mundo.tmp), "Reporter"):
        assert proibido not in caplog.text
