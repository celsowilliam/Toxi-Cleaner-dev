"""Partida apagada no Replay e retenção de 40 dias. Só dados FALSOS em pasta temporária; o relógio é injetado."""

import datetime
import hashlib
import json
import logging
import os
import re
import shutil
import sqlite3

import pytest

from app_unico.secoes.historico_replay import consulta
from app_unico.secoes.partida_dados import api, importador, leitura

HOJE = datetime.date(2026, 6, 30)
CAB = "Semana;Nº planilha;IDGC;Nick;idPartida;Mapa;Data do report;Round;Motivo;ID do reporter;Nick do reporter;Nome no jogo;urlDemo\n"
SEGREDO = "FRASE-SECRETA-DO-RASCUNHO"
HISTORICO = ("vereditos", "finais", "banidos", "reports", "quadro")


@pytest.fixture(autouse=True)
def rapido(monkeypatch):
    monkeypatch.setattr(importador, "QUIETO_S", 0.0)
    monkeypatch.setattr(importador, "PAUSA_S", 0.01)
    monkeypatch.setattr(importador, "PRAZO_S", 0.0)
    monkeypatch.setattr(importador, "hoje", lambda: HOJE)


def _grava(caminho, texto):
    os.makedirs(os.path.dirname(caminho), exist_ok=True)
    with open(caminho, "w", encoding="utf-8", newline="") as f:
        f.write(texto)


class Mundo:
    """Uma origem falsa do Replay e o banco do app. `partidas`: {id: idade em dias | None (sem data)}."""

    def __init__(self, tmp, partidas):
        self.origem = str(tmp / "origem" / "ReplayGC")
        self.dados = os.path.join(self.origem, "dados")
        self.banco = str(tmp / "destino" / "partida_dados.db")
        self.idades = dict(partidas)
        for ident in self.idades:
            self.pasta(ident)
        self.planilha()
        self.vereditos = {f"S1|111|{i}": {"decisao": "Nada", "texto": "t", "prova": "", "quando": "x"} for i in self.idades}
        self.json("vereditos_report.json", self.vereditos)
        self.json("rascunhos_report.json", {f"{i}|111": {"texto": f"{SEGREDO}-{i}", "nome": "JogadorFalso", "gc": "111"} for i in self.idades})
        self.json("finais_report.json", {"S1|111": {"decisao": "Nada", "partidas": list(self.idades)}})
        self.json("status_report.json", {"111": {"banido": False}})
        _grava(os.path.join(self.origem, "registro", "itens", "q.json"),
               json.dumps({"tipo": "partida", "id": next(iter(self.idades), "9000000"), "pessoa": "StaffFalso"}))

    def json(self, nome, obj):
        _grava(os.path.join(self.dados, nome), json.dumps(obj, ensure_ascii=False))

    def dir(self, ident):
        return os.path.join(self.dados, f"replay_{ident}")

    def pasta(self, ident, **info):
        _grava(os.path.join(self.dir(ident), "info.json"), json.dumps({"mapa": "de_mirage", "falas": 3, **info}))

    def data(self, idade):
        return "" if idade is None else (HOJE - datetime.timedelta(days=idade)).strftime("%d/%m/%y 20:00")

    def planilha(self):
        linhas = [f"S1;{n};111;JogadorFalso;{i};de_mirage;{self.data(d)};1;TOXICIDADE;222;ReporterFalso;-;indisponivel\n"
                  for n, (i, d) in enumerate(self.idades.items(), 1)]
        _grava(os.path.join(self.dados, "partidas_report_toxi.csv"), CAB + "".join(linhas))

    def apaga(self, *ids):
        for i in ids:
            shutil.rmtree(self.dir(i))

    def roda(self, dia=HOJE):
        return importador.importar(self.origem, self.banco, relogio=lambda: dia)

    def sql(self, texto, *args):
        con = sqlite3.connect(self.banco)
        try:
            return con.execute(texto, args).fetchall()
        finally:
            con.close()

    def no_app(self, tabela="partidas"):
        return {r[0] for r in self.sql(f"SELECT partida FROM {tabela}")}

    def na_tela(self):
        return {p["id"] for p in leitura.partidas(self.banco)}

    def historico(self):
        return {t: sorted(self.sql(f"SELECT * FROM {t}")) for t in HISTORICO}


def ids(n, inicio=9000001):
    return [str(inicio + i) for i in range(n)]


@pytest.fixture
def mundo(tmp_path):
    def criar(partidas=None, n=30):
        return Mundo(tmp_path, partidas if partidas is not None else {i: 5 for i in ids(n)})
    return criar


# ---------------------------------------------------------------- apagada no Replay
def test_apagada_no_replay_some_do_app_e_o_historico_fica(mundo):
    m = mundo()
    m.roda()
    antes = m.historico()
    casos = [{k: v for k, v in c.items() if k != "pronta"} for c in consulta._casos(m.banco)]
    resumo, semanas, quadro = consulta.resumo(m.banco), consulta.semanas(m.banco), consulta.quadro("partida", banco=m.banco)
    m.apaga("9000001")
    r = m.roda()["retencao"]
    assert (r["apagadas"], r["expiradas"], r["cancelado"]) == (1, 0, [])
    assert "9000001" not in m.no_app() | m.no_app("rascunhos") | m.na_tela()
    assert len(m.no_app()) == 29 and len(m.na_tela()) == 29
    # o histórico fica intacto: tabelas iguais e as consultas do historico_replay também (só `pronta` da apagada muda)
    assert m.historico() == antes
    assert [{k: v for k, v in c.items() if k != "pronta"} for c in consulta._casos(m.banco)] == casos
    assert [c["partida"] for c in consulta._casos(m.banco) if not c["pronta"]] == ["9000001"]
    novo = consulta.resumo(m.banco)
    assert {k: v for k, v in novo.items() if k != "importado_em"} == {k: v for k, v in resumo.items() if k != "importado_em"}
    assert consulta.semanas(m.banco) == semanas and consulta.quadro("partida", banco=m.banco) == quadro


def test_apagada_nao_volta_pelos_vereditos_nem_pela_planilha_e_gerada_de_novo_volta(mundo, monkeypatch):
    m = mundo()
    m.roda()
    m.apaga("9000001")
    m.roda()
    for _ in range(2):                       # próximas aberturas: veredito, rascunho e linha continuam na origem
        r = m.roda()
        assert r["retencao"]["apagadas"] == 0 and r["tipos"]["rascunhos"]["fora_do_app"] == 1
        assert "9000001" not in m.na_tela() | m.no_app("rascunhos")
    monkeypatch.setenv("APP_UNICO_PARTIDA_DADOS_DB", m.banco)
    assert api.rota_partida({"partida": "9000001"}) == {"ok": True, "vereditos": [], "rascunhos": [], "quadro": [], "fora": "apagada"}
    assert "9000001" not in {p["id"] for p in api.rota_lista({})["partidas"]}
    m.pasta("9000099")                       # partida nova entra
    m.pasta("9000001")                       # e a apagada gerada de novo no Replay volta
    r = m.roda()["retencao"]
    assert r["voltaram"] == 1 and {"9000001", "9000099"} <= m.no_app() & m.na_tela()
    assert "9000001" in m.no_app("rascunhos") and "fora" not in api.rota_partida({"partida": "9000001"})


def test_limpa_e_linha_que_saiu_da_planilha_nao_sao_apagadas(mundo):
    m = mundo()
    m.roda()
    _grava(os.path.join(m.dir("9000001"), "resumo.json"), "{}")      # "Limpa": a pasta fica com info.json e resumo.json
    os.remove(os.path.join(m.dir("9000002"), "info.json"))           # pasta continua lá
    del m.idades["9000003"]                                          # semana re-extraída sem a linha
    m.planilha()
    m.json("vereditos_report.json", {})                              # veredito desfeito
    r = m.roda()["retencao"]
    assert r["apagadas"] == 0 and r["cancelado"] == [] and len(m.no_app()) == 30 and len(m.na_tela()) == 30


def test_partida_que_nunca_teve_pasta_no_app_nao_e_tida_como_apagada(mundo):
    m = mundo()
    m.apaga("9000001")                                               # já não existia na primeira importação
    r = m.roda()["retencao"]
    assert r["apagadas"] == 0 and "9000001" in m.na_tela()


# ---------------------------------------------------------------- na dúvida, não apaga
def _suja(m, caso, monkeypatch):
    if caso == "pasta_dados_ausente":
        shutil.rmtree(m.dados)
    elif caso == "planilha_ausente":
        os.remove(os.path.join(m.dados, "partidas_report_toxi.csv"))
    elif caso == "arquivo_sumiu":
        os.remove(os.path.join(m.dados, "vereditos_report.json"))
    elif caso == "json_ruim":
        _grava(os.path.join(m.dados, "finais_report.json"), "{ quebrado")
    elif caso == "planilha_cortada":
        _grava(os.path.join(m.dados, "partidas_report_toxi.csv"), CAB + "S1;1;11")
    elif caso == "tmp_recente":
        _grava(os.path.join(m.dados, "vereditos_report.json.tmp"), "{")
    elif caso == "info_ruim":
        _grava(os.path.join(m.dir("9000020"), "info.json"), "{")
    elif caso == "info_formato":
        _grava(os.path.join(m.dir("9000020"), "info.json"), "[]")
    elif caso == "info_em_uso":
        _grava(os.path.join(m.dir("9000020"), "info.json.tmp"), "{")
    elif caso == "info_nao_abre":
        real = importador._bytes

        def nega(c):
            if c.endswith("info.json") and "9000020" in c:
                raise PermissionError()
            return real(c)
        monkeypatch.setattr(importador, "_bytes", nega)
    elif caso == "quadro_ruim":
        _grava(os.path.join(m.origem, "registro", "itens", "q.json"), "{")


@pytest.mark.parametrize("caso,motivo", [
    ("pasta_dados_ausente", "pasta_dados_ausente"), ("planilha_ausente", "planilha_ausente"), ("arquivo_sumiu", "arquivo_sumiu"),
    ("json_ruim", "leitura_pulada"), ("planilha_cortada", "leitura_pulada"), ("tmp_recente", "leitura_pulada"),
    ("info_ruim", "leitura_pulada"), ("info_formato", "leitura_pulada"), ("info_em_uso", "leitura_pulada"),
    ("info_nao_abre", "leitura_pulada"), ("quadro_ruim", "leitura_pulada")])
def test_qualquer_problema_na_origem_cancela_todo_o_apagamento(mundo, monkeypatch, caso, motivo):
    m = mundo({**{i: 5 for i in ids(29)}, "9000030": 35})            # a 9000030 vence daqui a 6 dias
    m.roda()
    m.apaga("9000001")
    _suja(m, caso, monkeypatch)
    antes = (m.no_app(), m.no_app("rascunhos"))
    rel = m.roda(HOJE + datetime.timedelta(days=10))                 # há uma apagada E uma vencida: nenhuma sai
    r = rel["retencao"]
    assert motivo in r["cancelado"] and (r["apagadas"], r["expiradas"]) == (0, 0)
    assert antes[0] <= m.no_app() and antes[1] <= m.no_app("rascunhos")
    assert not m.sql("SELECT 1 FROM controle WHERE fora IS NOT NULL")
    assert "nada_apagado_" + motivo in rel["avisos"]


def test_origem_ausente_nao_toca_no_banco(mundo):
    m = mundo()
    m.roda()
    shutil.move(m.origem, m.origem + "_fora")
    with open(m.banco, "rb") as f:
        antes = f.read()
    r = m.roda(HOJE + datetime.timedelta(days=400))
    assert r["retencao"]["cancelado"] == ["origem_ausente"]
    with open(m.banco, "rb") as f:
        assert f.read() == antes


def test_erro_ao_listar_a_pasta_nao_vira_pasta_vazia(mundo, monkeypatch):
    m = mundo()
    m.roda()
    real = os.listdir

    def offline(caminho):
        if str(caminho) == m.dados:
            raise OSError("offline")
        return real(caminho)
    monkeypatch.setattr(importador.os, "listdir", offline)
    r = m.roda()["retencao"]
    assert r["cancelado"] == ["pasta_dados_ausente"] and len(m.no_app()) == 30


def test_pasta_que_reaparece_na_segunda_listagem_nao_e_apagada(mundo, monkeypatch):
    m = mundo()
    m.roda()
    m.apaga("9000001")
    real = importador._importa_quadro

    def volta(*a, **k):
        m.pasta("9000001")
        return real(*a, **k)
    monkeypatch.setattr(importador, "_importa_quadro", volta)
    assert m.roda()["retencao"]["apagadas"] == 0 and "9000001" in m.no_app()


@pytest.mark.parametrize("total,somem,apaga", [(100, 5, True), (100, 6, False), (10, 2, True), (10, 3, False), (3, 1, False),
                                               (5, 1, True)])
def test_teto_por_rodada(mundo, total, somem, apaga):
    m = mundo(n=total)
    m.roda()
    m.apaga(*ids(somem))
    for _ in range(2):                                               # não escoa aos poucos
        rel = m.roda()
        if apaga:
            break
        assert rel["retencao"]["cancelado"] == ["teto"] and rel["retencao"]["a_apagar"] == somem
        assert "nada_apagado_teto" in rel["avisos"] and len(m.no_app()) == total and len(m.na_tela()) == total
    if apaga:
        assert rel["retencao"]["apagadas"] == somem and len(m.no_app()) == total - somem


def test_partida_nova_nao_dilui_o_teto(mundo):
    m = mundo(n=10)
    m.roda()
    m.apaga(*ids(4))                                                 # 40% do que o app tinha
    for i in ids(30, 9500001):
        m.pasta(i)
    r = m.roda()["retencao"]
    assert r["cancelado"] == ["teto"] and set(ids(10)) <= m.no_app() and set(ids(30, 9500001)) <= m.no_app()


@pytest.mark.parametrize("n", [3, 30])
def test_pasta_vazia_ou_trocada_nao_zera_o_banco(mundo, n):
    m = mundo(n=n)
    m.roda()
    m.apaga(*ids(n))
    r = m.roda()["retencao"]
    assert "pasta_vazia" in r["cancelado"] and len(m.no_app()) == n and len(m.no_app("rascunhos")) == n
    for i in ids(n, 9500001):                                        # outra pasta no lugar
        m.pasta(i)
    r = m.roda()["retencao"]
    assert r["cancelado"] == ["teto"] and set(ids(n)) <= m.no_app()


def test_limpeza_de_60_dias_do_replay_so_alcanca_o_que_ja_venceu_e_nao_conta_no_teto(mundo):
    m = mundo({**{i: 70 for i in ids(20)}, **{i: 5 for i in ids(10, 9100001)}})
    m.roda(HOJE - datetime.timedelta(days=60))                       # importadas quando ainda eram novas
    assert len(m.no_app()) == 30
    m.apaga(*ids(20))                                                # o Replay apaga 20 de uma vez
    r = m.roda()["retencao"]
    assert (r["cancelado"], r["apagadas"], r["expiradas"]) == ([], 0, 20)
    assert m.no_app() == set(ids(10, 9100001)) == m.na_tela()


# ---------------------------------------------------------------- 40 dias
def test_40_dias_pela_data_da_partida_e_sem_data_nunca_vence(mundo):
    m = mundo({"9000001": 40, "9000002": 41, "9000003": None, "9000004": 5, "9000005": 400})
    for i in m.idades:                                               # mtime velho não conta
        os.utime(os.path.join(m.dir(i), "info.json"), (1, 1))
        os.utime(m.dir(i), (1, 1))
    r = m.roda()["retencao"]
    assert r["expiradas"] == 2 and m.no_app() == m.na_tela() == m.no_app("rascunhos") == {"9000001", "9000003", "9000004"}
    r = m.roda(HOJE + datetime.timedelta(days=1))["retencao"]
    assert r["expiradas"] == 1 and "9000001" not in m.no_app()
    m.roda(HOJE + datetime.timedelta(days=4000))
    assert m.no_app() == {"9000003"}                                 # sem data: fica


def test_vale_a_data_mais_nova_entre_demo_e_report(mundo):
    m = mundo({"9000001": 100, "9000002": 5, "9000003": None, "9000004": None})
    novo, velho = HOJE - datetime.timedelta(days=2), HOJE - datetime.timedelta(days=90)
    m.pasta("9000001", demo=f"{novo}__x.dem")
    m.pasta("9000002", demo=f"{velho}__x.dem")
    m.pasta("9000003", demo=f"{velho}__x.dem")
    m.pasta("9000004", demo="sem-data.dem")
    m.roda()
    assert m.no_app() == {"9000001", "9000002", "9000004"}
    for _ in range(2):                                               # a que só tinha data na demo não volta
        m.roda()
        assert "9000003" not in m.no_app() | m.no_app("rascunhos") | m.na_tela()


@pytest.mark.parametrize("texto,data", [("30/06/26 21:00", datetime.date(2026, 6, 30)), ("01/01/2026", datetime.date(2026, 1, 1)),
                                        ("31/02/26 10:00", None), ("indisponível", None), ("", None), (None, None),
                                        ("01/01/202", None)])
def test_data_do_report(texto, data):
    assert importador.data_do_report(texto) == data


def test_expirada_nao_volta_e_partida_nova_entra(mundo, monkeypatch):
    m = mundo({"9000001": 100, "9000002": 5})
    m.roda()
    for _ in range(3):
        r = m.roda()
        assert r["retencao"]["expiradas"] == 0 and r["tipos"]["partidas"]["fora_do_app"] == 1
        assert m.na_tela() == m.no_app() == m.no_app("rascunhos") == {"9000002"}
    m.apaga("9000001")                                               # sem pasta: sobram só CSV e vereditos
    m.roda()
    assert m.na_tela() == {"9000002"}
    monkeypatch.setenv("APP_UNICO_PARTIDA_DADOS_DB", m.banco)
    assert api.rota_partida({"partida": "9000001"})["fora"] == "expirada"
    assert len(consulta._casos(m.banco)) == 2                        # no histórico continua
    m.idades["9000003"] = 1
    m.pasta("9000003")
    m.planilha()
    m.roda()
    assert m.na_tela() == {"9000002", "9000003"}


def test_relogio_adiantado_e_desfeito_na_rodada_seguinte(mundo):
    m = mundo()
    m.roda()
    assert m.roda(HOJE + datetime.timedelta(days=999))["retencao"]["expiradas"] == 30 and not m.no_app()
    r = m.roda()["retencao"]
    assert r["voltaram"] == 30 and len(m.no_app()) == 30 and len(m.na_tela()) == 30


def test_banco_antigo_sem_controle_e_lido_e_migrado(mundo):
    m = mundo({"9000001": 100, "9000002": 5})
    m.roda(HOJE - datetime.timedelta(days=99))
    con = sqlite3.connect(m.banco)
    con.execute("DROP TABLE controle")
    con.commit()
    con.close()
    assert m.na_tela() == {"9000001", "9000002"} and leitura.fora_do_app(m.banco) == {}
    m.roda()
    assert m.na_tela() == {"9000002"}


# ---------------------------------------------------------------- banco: só a Partida, transação, resto no arquivo
def test_delete_so_nas_tabelas_da_partida_e_sempre_com_where(mundo, monkeypatch):
    comandos = []
    real = sqlite3.connect

    def espia(*a, **k):
        con = real(*a, **k)
        con.set_trace_callback(comandos.append)
        return con
    m = mundo({**{i: 5 for i in ids(20)}, "9000021": 100})
    m.roda()
    m.apaga("9000001")
    monkeypatch.setattr(importador.sqlite3, "connect", espia)
    m.roda(HOJE + datetime.timedelta(days=100))
    apagam = [c for c in comandos if re.match(r"\s*(DELETE|DROP|REPLACE|TRUNCATE)", c, re.I)]
    assert apagam and all(re.match(r"DELETE FROM (partidas|rascunhos) WHERE partida='\d+'$", c) for c in apagam)
    for pragma in ("PRAGMA busy_timeout=10000", "PRAGMA secure_delete=ON", "BEGIN IMMEDIATE", "PRAGMA wal_checkpoint(TRUNCATE)"):
        assert pragma in comandos


def test_erro_no_meio_do_apagamento_volta_tudo(mundo):
    m = mundo()
    m.roda()
    con = sqlite3.connect(m.banco)
    con.execute("CREATE TRIGGER quebra BEFORE DELETE ON rascunhos WHEN old.partida='9000002' BEGIN SELECT RAISE(ABORT, 'x'); END")
    con.commit()
    con.close()
    m.apaga("9000001", "9000002")
    m.pasta("9000099")
    with pytest.raises(sqlite3.IntegrityError):
        m.roda()
    assert len(m.no_app()) == 30 and len(m.no_app("rascunhos")) == 30 and "9000099" not in m.no_app()
    assert not m.sql("SELECT 1 FROM controle WHERE fora IS NOT NULL")


def test_o_apagado_nao_fica_no_arquivo_nem_no_wal(mundo):
    m = mundo()
    m.roda()
    leitor = sqlite3.connect(m.banco)                                # conexão ociosa aberta: o -wal não some sozinho
    leitor.execute("SELECT 1 FROM meta").fetchall()
    try:
        m.apaga("9000001")
        assert "wal_nao_truncado" not in m.roda()["avisos"]
        for caminho in (m.banco, m.banco + "-wal"):
            if os.path.exists(caminho):
                with open(caminho, "rb") as f:
                    bruto = f.read()
                assert f"{SEGREDO}-9000001".encode() not in bruto
        assert os.path.getsize(m.banco + "-wal") == 0
        with open(m.banco, "rb") as f:
            assert f"{SEGREDO}-9000002".encode() in f.read()         # o teste enxerga o que não foi apagado
    finally:
        leitor.close()


# ---------------------------------------------------------------- origem, log e app
def _foto(pasta):
    foto = {}
    for atual, pastas, nomes in os.walk(pasta):
        for n in pastas:
            foto[os.path.relpath(os.path.join(atual, n), pasta)] = "dir"
        for n in nomes:
            c = os.path.join(atual, n)
            with open(c, "rb") as f:
                foto[os.path.relpath(c, pasta)] = (hashlib.sha256(f.read()).hexdigest(), os.stat(c).st_mtime_ns)
    return foto


def test_origem_so_lida_enquanto_o_app_apaga(mundo):
    m = mundo({**{i: 5 for i in ids(20)}, "9000021": 100})
    m.roda()
    m.apaga("9000001")
    antes = _foto(m.origem)
    r = m.roda()["retencao"]
    m.roda(HOJE + datetime.timedelta(days=100))
    assert r["apagadas"] == 1 and _foto(m.origem) == antes


def test_ao_abrir_apaga_em_segundo_plano_e_so_conta(mundo, monkeypatch, caplog):
    m = mundo({**{i: 5 for i in ids(20)}, "9000021": 100})
    m.roda(HOJE - datetime.timedelta(days=99))
    m.apaga("9000001")
    monkeypatch.setenv("APP_UNICO_PARTIDA_DADOS_DB", m.banco)
    monkeypatch.setattr(importador, "pasta_origem_padrao", lambda: m.origem)
    monkeypatch.setattr(api, "_thread", None)
    monkeypatch.setattr(api, "_estado", {"situacao": "nunca", "erro": None, "tipos": {}, "avisos": [], "retencao": {}})
    with caplog.at_level(logging.DEBUG):
        api.importar_ao_abrir().join(20)
    r = api.rota_importacao({})
    assert r["situacao"] == "concluida" and (r["retencao"]["apagadas"], r["retencao"]["expiradas"]) == (1, 1)
    texto = " ".join(x.getMessage() for x in caplog.records) + json.dumps(r, ensure_ascii=False)
    assert "retenção" in texto
    for proibido in ("JogadorFalso", "ReporterFalso", "StaffFalso", SEGREDO, "9000001", "9000021", m.origem):
        assert proibido not in texto
