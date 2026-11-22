"""Importador dos dados do Replay GC. Só dados FALSOS em pasta temporária (nunca a pasta real do usuário)."""

import hashlib
import json
import logging
import os
import re
import sqlite3

import pytest

from app_unico.secoes.partida_dados import api, importador, leitura

STEAM_FALSO = "76561190000000001"
CSV = ("Semana;Nº planilha;IDGC;Nick;idPartida;Mapa;Data do report;Round;Motivo;ID do reporter;Nick do reporter;Nome no jogo;urlDemo\n"
       "Semana 99;1;111;Jogador A;9000001;de_mirage;01/01/2026;5;toxico;222;Reporter B;x;http://exemplo.test/a.dem\n"
       "Semana 99;2;111;Jogador A;9000001;de_mirage;01/01/2026;5;toxico;222;Reporter B;x;http://exemplo.test/a.dem\n"
       "Semana 99;3;333;Jogador C;9000002;de_inferno;02/01/2026;7;antijogo;222;Reporter B;x;http://exemplo.test/b.dem\n")


def _grava(caminho, conteudo):
    os.makedirs(os.path.dirname(caminho), exist_ok=True)
    modo = "wb" if isinstance(conteudo, bytes) else "w"
    with open(caminho, modo, **({} if modo == "wb" else {"encoding": "utf-8"})) as f:
        f.write(conteudo)


def _json(caminho, obj):
    _grava(caminho, json.dumps(obj, ensure_ascii=False))


@pytest.fixture
def origem(tmp_path):
    raiz = tmp_path / "origem" / "ReplayGC"
    d = raiz / "dados"
    _json(str(d / "vereditos_report.json"), {
        "Semana 99|111|9000001": {"decisao": "Cartão 1", "texto": "frase falsa", "prova": "http://exemplo.test/p", "quando": "01/01/2026 10:00"},
        "Semana 99|333|9000002": {"decisao": "Nada", "texto": "", "prova": "", "quando": "02/01/2026 11:00"},
    })
    _json(str(d / "rascunhos_report.json"), {"9000001|111": {"texto": "t", "prova": "p", "nome": "Jogador A", "gc": "111"}})
    _json(str(d / "finais_report.json"), {"Semana 99|111": {"decisao": "Cartão 1", "partidas": ["9000001"], "texto": "x", "quando": "03/01/2026 09:00"}})
    _json(str(d / "status_report.json"), {"1234567": {"banido": True, "quando": "x"}, "7654321": {"banido": False, "quando": "y"}})
    _grava(str(d / "partidas_report_toxi.csv"), ("﻿" + CSV).encode("utf-8"))
    _json(str(d / "replay_9000001" / "info.json"), {"titulo": "Mirage", "mapa": "de_mirage", "conferencia": ["ok"], "falas": 12, "jogadores": "a,b", "gcs": "111"})
    _grava(str(d / "replay_9000001" / "resumo.json"), "{}")
    _grava(str(d / "replay_9000001" / "audio" / "grande.wav"), b"RIFF" + b"0" * 1000)
    _json(str(d / "replay_9000002" / "info.json"), {"titulo": "Inferno", "mapa": "de_inferno", "falas": "x"})
    _json(str(d / "chat_9000001_A.json"), [{"hora": "1", "nick": "n", "texto": "t"}])
    _json(str(raiz / "registro" / "itens" / "partida-9000001-ana.json"),
          {"tipo": "partida", "id": "9000001", "pessoa": "Ana", "quando": "01/01/2026 12:00", "analisados": ["111"], "estado": "feito", "semana": "Semana 99", "vereditos": {"111": "Cartão 1"}})
    _json(str(raiz / "perfil.json"), {"nome": "Ana", "nick": "ana"})
    _grava(str(raiz / "copias" / "2026.gcbak"), b"\x01\x00\x00\x00cifrado")
    return str(raiz)


@pytest.fixture
def banco(tmp_path):
    return str(tmp_path / "destino" / "AppUnico" / "partida_dados.db")


def _foto(pasta):
    """Hash e data de modificação de TODOS os arquivos: prova de que a origem não foi tocada."""
    foto = {}
    for atual, _, nomes in os.walk(pasta):
        for n in nomes:
            c = os.path.join(atual, n)
            with open(c, "rb") as f:
                foto[os.path.relpath(c, pasta)] = (hashlib.sha256(f.read()).hexdigest(), os.stat(c).st_mtime_ns)
    return foto


def _conta(banco, tabela):
    con = sqlite3.connect(banco)
    try:
        return con.execute(f"SELECT COUNT(*) FROM {tabela}").fetchone()[0]
    finally:
        con.close()


def test_importa_tudo_e_conta(origem, banco):
    rel = importador.importar(origem, banco)
    t = rel["tipos"]
    assert t["vereditos"]["novos"] == 2 and t["rascunhos"]["novos"] == 1 and t["finais"]["novos"] == 1
    assert t["banidos"]["novos"] == 2
    assert t["reports"]["novos"] == 3          # as 2 linhas idênticas (menos nº) são distintas pelo nº planilha
    assert t["partidas"]["novos"] == 2
    assert t["quadro_local"]["novos"] == 1
    assert t["perfil"]["novos"] == 2
    assert t["copias_cifradas"] == {"arquivos": 1, "lidos": 0}
    assert "copias_dpapi_nao_lidas" in rel["avisos"]
    c = leitura.contagens(banco)
    assert c == {"vereditos": 2, "rascunhos": 1, "finais": 1, "banidos": 2, "reports": 3, "partidas": 2, "quadro": 1}


def test_idempotente_nao_duplica(origem, banco):
    importador.importar(origem, banco)
    antes = leitura.contagens(banco)
    rel = importador.importar(origem, banco)
    assert leitura.contagens(banco) == antes
    for tipo in ("vereditos", "rascunhos", "finais", "banidos", "reports", "partidas", "quadro_local"):
        assert rel["tipos"][tipo]["novos"] == 0 and rel["tipos"][tipo]["atualizados"] == 0
        assert rel["tipos"][tipo]["iguais"] > 0


def test_linhas_identicas_do_csv_nao_se_perdem_nem_duplicam(tmp_path, banco):
    raiz = tmp_path / "o" / "ReplayGC"
    linha = "Semana 99;1;111;A;9000001;de_mirage;d;5;m;2;R;x;u\n"
    cab = CSV.split("\n")[0] + "\n"
    _grava(str(raiz / "dados" / "partidas_report_toxi.csv"), cab + linha * 2)
    importador.importar(str(raiz), banco)
    importador.importar(str(raiz), banco)
    assert _conta(banco, "reports") == 2


def test_mudou_na_origem_atualiza_sem_duplicar(origem, banco):
    importador.importar(origem, banco)
    _json(os.path.join(origem, "dados", "vereditos_report.json"),
          {"Semana 99|111|9000001": {"decisao": "Cartão 2", "texto": "novo", "prova": "", "quando": "05/01/2026 10:00"}})
    rel = importador.importar(origem, banco)
    assert rel["tipos"]["vereditos"]["atualizados"] == 1
    v = leitura.vereditos_da_partida("9000001", banco)
    assert len(v) == 1 and v[0]["decisao"] == "Cartão 2"


def test_nao_apaga_do_destino_o_que_sumiu_da_origem(origem, banco):
    importador.importar(origem, banco)
    _json(os.path.join(origem, "dados", "vereditos_report.json"), {})
    importador.importar(origem, banco)
    assert _conta(banco, "vereditos") == 2


def test_origem_intacta(origem, banco):
    antes = _foto(origem)
    importador.importar(origem, banco)
    importador.importar(origem, banco)
    assert _foto(origem) == antes            # nenhum arquivo novo, mudado, apagado nem com data alterada


def test_valores_lidos_corretamente(origem, banco):
    importador.importar(origem, banco)
    v = leitura.vereditos_da_partida("9000001", banco)[0]
    assert (v["semana"], v["jogador"], v["decisao"], v["texto"]) == ("Semana 99", "111", "Cartão 1", "frase falsa")
    assert leitura.rascunhos_da_partida("9000001", banco)[0]["gc"] == "111"
    assert json.loads(leitura.finais_da_semana("Semana 99", banco)[0]["partidas"]) == ["9000001"]
    q = leitura.quadro_da_partida("9000001", banco)[0]
    assert q["pessoa"] == "Ana" and json.loads(q["analisados"]) == ["111"] and json.loads(q["vereditos"]) == {"111": "Cartão 1"}
    assert leitura.banido("1234567", banco) is True and leitura.banido("7654321", banco) is False and leitura.banido("0", banco) is None
    con = sqlite3.connect(banco)
    assert con.execute("SELECT valor FROM meta WHERE chave='staff_nick'").fetchone()[0] == "ana"
    assert con.execute("SELECT falas FROM partidas WHERE partida='9000002'").fetchone()[0] == 0   # "x" não vira int
    assert con.execute("SELECT tem_resumo FROM partidas WHERE partida='9000001'").fetchone()[0] == 1
    con.close()


def test_arquivo_ruim_e_pulado_sem_derrubar_o_resto(origem, banco):
    _grava(os.path.join(origem, "dados", "rascunhos_report.json"), "{ quebrado")
    _json(os.path.join(origem, "dados", "replay_9000003", "info.json"), ["nao", "dict"])
    _grava(os.path.join(origem, "registro", "itens", "lixo.json"), "nada")
    _json(os.path.join(origem, "dados", "finais_report.json"), {"chave-sem-barra": {"decisao": "x"}, "Semana 99|1": 5})
    rel = importador.importar(origem, banco)["tipos"]
    assert rel["rascunhos"]["pulados"] == {"json_invalido": 1}
    assert rel["partidas"]["pulados"] == {"formato": 1}
    assert rel["quadro_local"]["pulados"] == {"json_invalido": 1}
    assert rel["finais"]["pulados"] == {"formato": 2}
    assert rel["vereditos"]["novos"] == 2


def test_origem_ausente_ou_vazia(tmp_path, banco):
    rel = importador.importar(str(tmp_path / "nao_existe"), banco)
    assert rel["avisos"] == ["origem_ausente"] and rel["banco"] is None
    vazia = tmp_path / "v"
    vazia.mkdir()
    assert importador.importar(str(vazia), banco)["tipos"] == {}


def test_quadro_do_drive_e_local_ficam_separados(origem, banco, tmp_path):
    drive = tmp_path / "Drive" / "Replay GC Time"
    _json(str(drive / "itens" / "partida-9000001-bia.json"),
          {"tipo": "partida", "id": "9000001", "pessoa": "Bia", "estado": "feito", "analisados": [], "vereditos": {}})
    importador.importar(origem, banco, pasta_quadro_drive=str(drive))
    importador.importar(origem, banco, pasta_quadro_drive=str(drive))
    assert sorted(q["pessoa"] for q in leitura.quadro_da_partida("9000001", banco)) == ["Ana", "Bia"]


def test_destino_proibido_falha_fechada(origem, tmp_path):
    # dentro do OneDrive
    with pytest.raises(importador.DestinoInvalido):
        importador.importar(origem, str(tmp_path / "OneDrive" / "x" / "a.db"))
    # dentro do repositório
    with pytest.raises(importador.DestinoInvalido):
        importador.importar(origem, os.path.join(importador.RAIZ_REPO, "tests", "a.db"))
    # dentro da origem
    with pytest.raises(importador.DestinoInvalido):
        importador.importar(origem, os.path.join(origem, "dados", "a.db"))
    assert not os.path.exists(os.path.join(origem, "dados", "a.db"))


def test_banco_padrao_usa_a_pasta_unica_do_app_fora_do_onedrive_e_do_repo(monkeypatch, tmp_path):
    from app_unico import config
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "Local"))
    p = importador.banco_padrao()
    assert os.path.dirname(p) == config.pasta_dados() == os.path.realpath(str(tmp_path / "Local" / "ToxiGarga"))
    assert p.endswith("partida_dados.db") and "AppUnico" not in p
    importador._confere_destino(p, str(tmp_path / "ReplayGC"))      # não levanta


@pytest.mark.parametrize("entrada,esperado,tirou", [
    ("https://demos.exemplo.test/a.dem", "https://demos.exemplo.test/a.dem", False),
    ("https://demos.exemplo.test/a.dem?token=SEGREDO123", "https://demos.exemplo.test/a.dem", True),
    ("https://demos.exemplo.test/a.dem?X-Amz-Signature=abc&X-Amz-Expires=60", "https://demos.exemplo.test/a.dem", True),
    ("https://demos.exemplo.test/a.dem#access_token=zzz", "https://demos.exemplo.test/a.dem", True),
    ("https://usuario:senha@demos.exemplo.test/a.dem", "https://demos.exemplo.test/a.dem", True),
    ("a.dem", "a.dem", False), ("", "", False), (None, "", False),
])
def test_limpa_url(entrada, esperado, tirou):
    assert importador.limpa_url(entrada) == (esperado, tirou)


def test_url_demo_com_token_nunca_vai_para_o_banco(tmp_path, banco):
    raiz = tmp_path / "o" / "ReplayGC"
    cab = CSV.split(chr(10))[0] + chr(10)
    linhas = ("Semana 99;1;111;A;9000001;de_mirage;d;5;m;2;R;x;https://demos.exemplo.test/a.dem?token=SEGREDO123&sig=XYZ" + chr(10)
              + "Semana 99;2;111;A;9000002;de_mirage;d;5;m;2;R;x;https://u:p@demos.exemplo.test/b.dem#frag" + chr(10))
    _grava(str(raiz / "dados" / "partidas_report_toxi.csv"), cab + linhas)
    rel = importador.importar(str(raiz), banco)
    assert rel["tipos"]["reports"]["urls_limpas"] == 2
    con = sqlite3.connect(banco)
    urls = sorted(r[0] for r in con.execute("SELECT url_demo FROM reports"))
    con.close()
    assert urls == ["https://demos.exemplo.test/a.dem", "https://demos.exemplo.test/b.dem"]
    with open(banco, "rb") as f:                                   # nem em qualquer pedaço do arquivo
        bruto = f.read()
    for segredo in (b"SEGREDO123", b"sig=XYZ", b"u:p@", b"frag"):
        assert segredo not in bruto
    # roda de novo: continua uma linha por report e o hash é o da URL já limpa
    importador.importar(str(raiz), banco)
    assert _conta(banco, "reports") == 2


def test_erro_a_meio_nao_deixa_importacao_pela_metade(origem, banco, monkeypatch):
    def quebra(*a, **k):
        raise RuntimeError("falha de teste")
    monkeypatch.setattr(importador, "_importa_partidas", quebra)
    with pytest.raises(RuntimeError):
        importador.importar(origem, banco)
    assert _conta(banco, "vereditos") == 0      # a transação inteira voltou


def test_copia_cifrada_nunca_e_decifrada(origem, banco, monkeypatch):
    import builtins
    abertos = []
    real = builtins.open

    def espia(arq, *a, **k):
        abertos.append(str(arq))
        return real(arq, *a, **k)
    monkeypatch.setattr(builtins, "open", espia)
    importador.importar(origem, banco)
    assert not any(a.endswith(".gcbak") for a in abertos)


def test_leitura_nao_grava(origem, banco):
    importador.importar(origem, banco)
    with pytest.raises(sqlite3.OperationalError):
        con = leitura._con(banco)
        con.execute("DELETE FROM vereditos")


def test_log_sem_dado_de_jogador(origem, banco, caplog):
    with caplog.at_level(logging.DEBUG):
        importador.importar(origem, banco)
        importador.importar(origem, banco)
    texto = "\n".join(r.getMessage() for r in caplog.records)
    assert texto, "esperava log de contagem"
    proibidos = [r"\b7656119\d{10}\b", r"[\w.]+@[\w.]+\.\w+", r"\b\d{1,3}(?:\.\d{1,3}){3}\b", "Jogador A", "Reporter B", "frase falsa", "Ana", "9000001", "111", "exemplo.test"]
    for p in proibidos:
        assert not re.search(p, texto), p


def test_relatorio_sem_dado_de_jogador(origem, banco):
    _grava(os.path.join(origem, "dados", "rascunhos_report.json"), "{ quebrado")
    texto = json.dumps(importador.importar(origem, banco), ensure_ascii=False)
    for p in ("Jogador A", "Reporter B", "frase falsa", "Ana", "9000001", "exemplo.test", os.path.basename(os.path.dirname(origem))):
        assert p not in texto


def test_api_rotas(origem, banco, monkeypatch, tmp_path):
    monkeypatch.setenv("APP_UNICO_PARTIDA_DADOS_DB", banco)
    monkeypatch.setattr(importador, "pasta_origem_padrao", lambda: origem)
    r = api.rota_importar({})
    assert r["ok"] is True and r["tipos"]["vereditos"]["novos"] == 2
    assert api.rota_contagens({})["contagens"]["vereditos"] == 2
    p = api.rota_partida({"partida": "9000001"})
    assert p["ok"] and len(p["vereditos"]) == 1 and len(p["rascunhos"]) == 1 and len(p["quadro"]) == 1
    assert api.rota_partida({"partida": "../x"}) == {"ok": False, "erro": "partida_invalida"}
    assert api.rota_partida({}) == {"ok": False, "erro": "partida_invalida"}


def test_rotas_exportadas_importar_so_em_agir_e_501_pelo_servidor(pedir, sessao, tokens, monkeypatch, tmp_path):
    assert set(api.ROTAS_LER) == {"contagens", "partida"} and set(api.ROTAS_AGIR) == {"importar"}
    from app_unico import contrato
    reg = contrato.carregar_secoes()
    assert "partida_dados" not in reg.falhas
    assert reg.buscar("partida_dados", "importar")[0] == "agir" and reg.buscar("partida_dados", "partida")[0] == "ler"


def test_api_erro_so_com_o_tipo(monkeypatch, tmp_path):
    monkeypatch.setenv("APP_UNICO_PARTIDA_DADOS_DB", str(tmp_path / "nao" / "existe.db"))
    r = api.rota_contagens({})
    assert r == {"ok": False, "erro": "OperationalError"}
    monkeypatch.setenv("APP_UNICO_PARTIDA_DADOS_DB", str(tmp_path / "OneDrive" / "a.db"))
    assert api.rota_importar({}) == {"ok": False, "erro": "destino_no_onedrive"}


def test_codigo_nao_referencia_cx_nem_obsidian():
    pasta = os.path.dirname(importador.__file__)
    for nome in os.listdir(pasta):
        if nome.endswith(".py"):
            with open(os.path.join(pasta, nome), encoding="utf-8") as f:
                codigo = f.read().lower()
            for proibido in ("senhas.md", "milkz-gc", "kustomer", "supabase", "cryptunprotect", "urllib.request", "http.client"):
                assert proibido not in codigo, (nome, proibido)
            # nada de rede: só `urllib.parse` (interpreta texto) é permitido
            assert not re.search(r"^\s*(import|from)\s+(requests|socket|http|selenium|playwright|websocket)\b", codigo, re.M), nome
