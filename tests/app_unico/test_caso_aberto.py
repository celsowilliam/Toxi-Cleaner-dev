"""Seção Caso aberto (passo 8b): só leitura e simulação, com dados FALSOS. Nada toca a GC, o navegador, o registro de ações
nem o banco real. Cada proteção tem um teste que falharia sem ela (ver o relatório do passo 8b)."""
import json
import logging
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from app_unico.contrato import ErroDeRota, Registro
from app_unico.secoes.caso_aberto import api
from modulos.toxi import decisao
from modulos.toxi.bot import storage

RAIZ = Path(__file__).resolve().parents[2]
NUMERO = "9100001"                                  # número FALSO de report (7 dígitos, como os de teste do projeto)
NUMERO_2 = "9100002"
J_A = {"id": "9000001", "nick": "Jogador Falso Um"}
J_B = {"id": "9000002", "nick": "Jogador Falso Dois"}


@pytest.fixture(autouse=True)
def fontes_limpas(monkeypatch):
    monkeypatch.setattr(api, "_fontes", {"itens": None})


def _caso(numero=NUMERO, jogadores=(J_A, J_B), grupo="revisao"):
    registro = {"jogadores": [dict(j) for j in jogadores]} if jogadores is not None else None
    return {"id": numero, "grupo": grupo, "resultado": "Revisão manual", "data_report": "20/11/2026", "registro": registro}


def _com(*itens):
    api.definir_fontes(itens=lambda: list(itens))


def _id_do(numero=NUMERO):
    return api._caso_id(numero)


# ------------------------------------------------------------------ contrato e imports
def test_so_leitura_e_nenhuma_acao_real():
    reg = Registro()
    reg.adicionar("caso_aberto", ler=api.ROTAS_LER, agir=api.ROTAS_AGIR)
    assert api.ROTAS_AGIR == {}
    assert sorted(r for s, r, e in reg.listar() if e == "ler") == [
        "caso", "casos", "presenca", "presenca_sair", "simular"]
    assert all(e == "ler" for _s, _r, e in reg.listar())


def test_nao_importa_navegador_registro_perfil_nem_motor_de_punicao():
    """Teste de módulos carregados numa interpretação nova, com as rotas usadas. Pega também import INDIRETO."""
    codigo = (
        "import sys\n"
        "from app_unico.secoes.caso_aberto import api\n"
        "api.definir_fontes(itens=lambda: [])\n"
        "api.casos({})\n"
        "print('\\n'.join(sorted(sys.modules)))\n")
    saida = subprocess.run([sys.executable, "-c", codigo], cwd=str(RAIZ), capture_output=True, text=True, timeout=120)
    assert saida.returncode == 0, saida.stderr
    carregados = saida.stdout.split()
    proibidos = ("selenium", "webdriver", "webview", "flet", "toxigarga_core", "modulos.garga", "modulos.toxi.toxi_flet",
                 "modulos.toxi.analise_painel", "modulos.toxi.bot.actions", "modulos.toxi.bot.scraper", "modulos.toxi.bot.rp",
                 "app_unico.acoes_fluxo", "app_unico.perfil_lock", "app_unico.login", "app_unico.servidor")
    achados = [m for m in carregados if any(m == p or m.startswith(p + ".") for p in proibidos)]
    assert achados == []


def test_a_regra_da_analise_e_a_mesma_que_a_seção_usa():
    from modulos.toxi.analise_painel import ACOES, papel_no_devolver
    assert papel_no_devolver is decisao.papel_no_devolver
    assert ACOES is decisao.ACOES


# ------------------------------------------------------------------ lista de casos
def test_so_reports_em_revisao_viram_caso():
    _com(_caso(NUMERO), _caso(NUMERO_2, grupo="aprovados"))
    assert [c["numero"] for c in api.casos({})["casos"]] == [NUMERO]


def test_lista_so_leva_numero_id_opaco_letras_e_estado():
    _com(_caso())
    [c] = api.casos({})["casos"]
    assert set(c) == {"caso", "numero", "estado", "letras"}
    assert c == {"caso": _id_do(), "numero": NUMERO, "estado": "ok", "letras": ["A", "B"]}


def test_nick_e_id_de_jogador_nao_saem_em_lugar_nenhum():
    _com(_caso())
    texto = json.dumps([api.casos({}), api.caso({"caso": _id_do()})], ensure_ascii=False)
    for proibido in (J_A["nick"], J_B["nick"], J_A["id"], J_B["id"]):
        assert proibido not in texto


def test_id_opaco_nao_revela_o_numero_do_report():
    assert NUMERO not in _id_do()
    assert re.fullmatch(r"c_[A-Za-z0-9_-]{16,64}", _id_do())
    assert _id_do() == _id_do()                             # o mesmo report, o mesmo id, nesta abertura
    assert _id_do(NUMERO) != _id_do(NUMERO_2)


def test_caso_sem_jogador_lido_ou_com_mais_de_seis_sai_nao_consegui_ler():
    seis_a_mais = [{"id": str(9000100 + i), "nick": f"Falso {i}"} for i in range(7)]
    _com(_caso(NUMERO, jogadores=None), _caso(NUMERO_2, jogadores=seis_a_mais))
    estados = {c["numero"]: (c["estado"], c["letras"]) for c in api.casos({})["casos"]}
    assert estados == {NUMERO: ("nao_consegui_ler", []), NUMERO_2: ("nao_consegui_ler", [])}


def test_seis_jogadores_viram_as_letras_a_f():
    seis = [{"id": str(9000100 + i), "nick": f"Falso {i}"} for i in range(6)]
    _com(_caso(jogadores=seis))
    assert api.casos({})["casos"][0]["letras"] == ["A", "B", "C", "D", "E", "F"]


def test_lista_recusa_campo_a_mais():
    _com(_caso())
    with pytest.raises(ErroDeRota) as e:
        api.casos({"numero": NUMERO})
    assert (e.value.status, e.value.codigo) == (400, "campos_invalidos")


# ------------------------------------------------------------------ detalhe
def test_detalhe_traz_opcoes_da_analise_mais_sem_decisao_e_aviso_do_staff():
    _com(_caso())
    r = api.caso({"caso": _id_do()})
    valores = [d["valor"] for d in r["decisoes"]]
    assert valores == ["nada", "alerta", "1", "2", "3", "4", "5", "ban", "sem_decisao"]
    assert r["quem_decide"] == "Quem decide é o staff."
    assert r["letras"] == ["A", "B"] and r["numero"] == NUMERO


def test_caso_inexistente_e_id_que_nao_e_opaco_sao_erro_previsto():
    _com(_caso())
    with pytest.raises(ErroDeRota) as e:
        api.caso({"caso": "c_" + "x" * 20 + "_nao_existe"})
    assert (e.value.status, e.value.codigo) == (404, "caso_nao_encontrado")
    with pytest.raises(ErroDeRota) as e:
        api.caso({"caso": NUMERO})                          # o número do report NÃO é aceito como id
    assert (e.value.status, e.value.codigo) == (400, "caso_invalido")


# ------------------------------------------------------------------ simulação
def _sim(**kw):
    corpo = {"caso": _id_do(), "decisao": "alerta", "letras": ["A"]}
    corpo.update(kw)
    return api.simular(corpo)


def test_simulacao_nunca_executa_e_avisa_o_8c():
    _com(_caso())
    r = _sim()
    assert r["executada"] is False
    assert "ANALISANDO REPORT ID" in r["aviso"] and "8c" in r["aviso"]
    assert r["quem_decide"] == "Quem decide é o staff."


@pytest.mark.parametrize("valor,recebe,papel,punir", [
    ("nada", True, "Reportado", "não pune"),
    ("alerta", False, "Punido", "aplicaria Alerta"),
    ("3", False, "Punido", "aplicaria C3"),
    ("ban", False, "Punido", "aplicaria Ban"),
    ("sem_decisao", False, "Sem decisão", "não aplica nada (ainda sem decisão)"),
])
def test_devolver_rp_segue_a_regra_da_analise(valor, recebe, papel, punir):
    _com(_caso())
    [linha] = _sim(decisao=valor)["itens"]
    assert linha["devolver_rp"] == papel and linha["recebe_devolucao"] is recebe
    assert linha["punir"] == punir and linha["letra"] == "A"


def test_sem_decisao_nao_tem_sugestao_de_devolucao():
    _com(_caso())
    linhas = _sim(decisao="sem_decisao", letras=["A", "B"])["itens"]
    assert all(l["recebe_devolucao"] is False and l["devolver_rp"] == "Sem decisão" for l in linhas)


def test_letras_saem_ordenadas_e_so_as_pedidas():
    _com(_caso())
    assert [l["letra"] for l in _sim(letras=["B", "A"])["itens"]] == ["A", "B"]


@pytest.mark.parametrize("corpo", [
    {"caso": "", "decisao": "alerta", "letras": ["A"]},                       # campos ok, caso vazio
    {"caso": None, "decisao": "alerta", "letras": ["A"]},
])
def test_caso_vazio_ou_nulo_e_erro(corpo):
    _com(_caso())
    with pytest.raises(ErroDeRota) as e:
        api.simular(corpo)
    assert e.value.status == 400


@pytest.mark.parametrize("extra", [{"numero": NUMERO}, {"steam": "76561198000000001"}, {"alvo": "x"}, {"report": NUMERO},
                                   {"confirmacao": "sim"}])
def test_alvo_nunca_vem_da_tela_campo_a_mais_e_400(extra):
    _com(_caso())
    with pytest.raises(ErroDeRota) as e:
        _sim(**extra)
    assert (e.value.status, e.value.codigo) == (400, "campos_invalidos")


def test_campo_faltando_tambem_e_400():
    _com(_caso())
    with pytest.raises(ErroDeRota) as e:
        api.simular({"caso": _id_do(), "decisao": "alerta"})
    assert (e.value.status, e.value.codigo) == (400, "campos_invalidos")


@pytest.mark.parametrize("kw,codigo", [
    ({"decisao": "punir_tudo"}, "decisao_invalida"),
    ({"decisao": None}, "decisao_invalida"),
    ({"letras": []}, "letras_invalidas"),
    ({"letras": "A"}, "letras_invalidas"),
    ({"letras": ["A", "A"]}, "letras_invalidas"),
    ({"letras": [1]}, "letras_invalidas"),
    ({"letras": ["C"]}, "letra_invalida"),                          # o caso só tem A e B
    ({"letras": ["Z"]}, "letra_invalida"),
])
def test_entrada_fora_do_contrato_e_erro_previsto(kw, codigo):
    _com(_caso())
    with pytest.raises(ErroDeRota) as e:
        _sim(**kw)
    assert e.value.status == 400 and e.value.codigo == codigo


def test_caso_que_nao_consegue_ler_nao_simula():
    _com(_caso(jogadores=None))
    with pytest.raises(ErroDeRota) as e:
        _sim()
    assert (e.value.status, e.value.codigo) == (409, "caso_nao_consegui_ler")


def test_simular_nao_chama_o_registro_de_acoes_nem_o_fluxo(monkeypatch):
    """Se alguém ligar a ação aqui, este teste pega: a simulação não passa por nada disso."""
    import app_unico.acoes_fluxo as fluxo
    monkeypatch.setattr(fluxo.Fluxo, "preparar", lambda *a, **k: pytest.fail("preparar chamado"))
    monkeypatch.setattr(fluxo.Fluxo, "confirmar", lambda *a, **k: pytest.fail("confirmar chamado"))
    _com(_caso())
    _sim()
    api.casos({})
    api.caso({"caso": _id_do()})


def test_log_da_simulacao_so_leva_caso_opaco_e_letras(caplog):
    _com(_caso())
    caplog.set_level(logging.INFO, logger="app_unico.caso_aberto")
    _sim(letras=["A", "B"])
    texto = " ".join(r.getMessage() for r in caplog.records if r.name == "app_unico.caso_aberto")
    assert texto
    assert J_A["nick"] not in texto and J_A["id"] not in texto and NUMERO not in texto


# ------------------------------------------------------------------ leitura real: não cria, não muda nada
def _ambiente(tmp_path, monkeypatch, com_csv=True, com_arquivo=True):
    cfg_dir = tmp_path / "cfg"
    cfg_dir.mkdir()
    (cfg_dir / "config.json").write_text(json.dumps({"arquivo_log_csv": "logs/processed_reports.csv"}), encoding="utf-8")
    raiz = tmp_path / "raiz"
    raiz.mkdir()
    if com_csv:
        (raiz / "logs").mkdir()
        (raiz / "logs" / "processed_reports.csv").write_text(
            "timestamp,report_numero,data_report,staff,resultado,motivo,links_encontrados\n"
            f"2026-11-20 10:00:00,{NUMERO},20/11/2026,Teste,Revisão Manual ⚠️,,\n", encoding="utf-8-sig")
    if com_arquivo:
        registro = {"id": NUMERO, "salvo_em": "2026-11-20T10:00:00", "data_report": "20/11/2026", "staff": "Teste",
                    "resultado": "Revisão Manual ⚠️", "grupo": "revisao", "categoria": "", "motivo": "", "links": [],
                    "jogadores": [J_A, J_B]}
        (raiz / "logs").mkdir(exist_ok=True)
        (raiz / "logs" / "reports_arquivo.jsonl").write_text(json.dumps(registro, ensure_ascii=False) + "\n", encoding="utf-8")
    monkeypatch.setattr(api, "recurso", lambda nome: str(cfg_dir / nome))
    monkeypatch.setattr(api, "raiz_dados", lambda: str(raiz))
    monkeypatch.setattr(storage, "raiz_dados", lambda: str(raiz))
    return raiz


def _fotografia(pasta):
    saida = {}
    for dirpath, dirnames, filenames in os.walk(pasta):
        for nome in dirnames + filenames:
            caminho = os.path.join(dirpath, nome)
            st = os.stat(caminho)
            conteudo = Path(caminho).read_bytes() if os.path.isfile(caminho) else None
            saida[os.path.relpath(caminho, pasta)] = (conteudo, st.st_mtime_ns, st.st_size)
    return saida


def test_sem_csv_nao_cria_pasta_nem_arquivo(tmp_path, monkeypatch):
    raiz = _ambiente(tmp_path, monkeypatch, com_csv=False, com_arquivo=False)
    antes = _fotografia(raiz)
    assert api.casos({}) == {"casos": []}
    assert _fotografia(raiz) == antes                 # storage.garantir_arquivo criaria o CSV: isto barra
    assert not (raiz / "logs").exists()


def test_leitura_real_e_so_leitura_registro_e_banco_iguais_antes_e_depois(tmp_path, monkeypatch):
    raiz = _ambiente(tmp_path, monkeypatch)
    antes = _fotografia(raiz)
    lista = api.casos({})
    detalhe = api.caso({"caso": lista["casos"][0]["caso"]})
    simulado = api.simular({"caso": lista["casos"][0]["caso"], "decisao": "ban", "letras": ["A"]})
    depois = _fotografia(raiz)
    assert depois == antes
    assert [c["letras"] for c in lista["casos"]] == [["A", "B"]]
    assert detalhe["numero"] == NUMERO and simulado["executada"] is False


def test_leitura_real_sem_config_e_503_sem_vazar_caminho(tmp_path, monkeypatch):
    monkeypatch.setattr(api, "recurso", lambda nome: str(tmp_path / "nao_existe" / nome))
    with pytest.raises(ErroDeRota) as e:
        api.casos({})
    assert (e.value.status, e.value.codigo) == (503, "config_indisponivel")


def test_falha_na_leitura_vira_503_sem_mensagem_da_excecao(caplog):
    def quebra():
        raise RuntimeError(f"caminho C:\\dados\\{J_A['nick']}")
    api.definir_fontes(itens=quebra)
    caplog.set_level(logging.WARNING, logger="app_unico.caso_aberto")
    with pytest.raises(ErroDeRota) as e:
        api.casos({})
    assert (e.value.status, e.value.codigo) == (503, "dados_ilegiveis")
    assert J_A["nick"] not in " ".join(r.getMessage() for r in caplog.records)


def test_fonte_desconhecida_e_recusada():
    with pytest.raises(ValueError):
        api.definir_fontes(acao=lambda: None)


# ------------------------------------------------------------------ presença (só aviso), com nuvem FALSA
NOME_OUTRO = "Admin Falso Outro"


class _Nuvem:
    def __init__(self, linhas=(), erro=None, durante=None):
        self.linhas, self.erro, self.durante, self.pedidos = list(linhas), erro, durante, []

    def presenca_bater(self, report):
        self.pedidos.append(("bater", report))
        if self.durante:
            self.durante()
        if self.erro:
            raise self.erro
        return self.linhas

    def presenca_sair(self, report):
        self.pedidos.append(("sair", report))


@pytest.fixture
def nuvem(monkeypatch):
    from toxigarga_core.history import presenca as nucleo
    monkeypatch.setattr(api, "_presentes", {})

    def ligar(**kw):
        falsa = _Nuvem(**kw)
        monkeypatch.setattr(nucleo, "_cliente_padrao", lambda: falsa)
        return falsa
    return ligar


def test_conftest_impede_a_nuvem_real(monkeypatch):
    from toxigarga_core.history import conexao, presenca as nucleo
    chamou = []
    monkeypatch.setattr(conexao, "cliente_equipe", lambda *a, **k: chamou.append(1))
    monkeypatch.setattr(api, "_presentes", {})
    _com(_caso())
    assert api.presenca({"caso": _id_do()})["aviso"] == nucleo.INDISPONIVEL
    api.presenca_sair({"caso": _id_do()})
    assert chamou == []


def test_presenca_resolve_o_numero_no_servidor_e_devolve_so_o_aviso(nuvem):
    falsa = nuvem(linhas=[{"nome": NOME_OUTRO}])
    _com(_caso())
    r = api.presenca({"caso": _id_do()})
    assert r == {"caso": _id_do(), "aviso": f"Outro admin está neste report agora: {NOME_OUTRO}."}
    assert api.presenca_sair({"caso": _id_do()}) == {"caso": _id_do()}
    assert falsa.pedidos == [("bater", NUMERO), ("sair", NUMERO)]


def test_ninguem_so_quando_a_nuvem_responde_e_falha_nao_e_ninguem(nuvem):
    _com(_caso())
    nuvem(linhas=[])
    assert api.presenca({"caso": _id_do()})["aviso"] == ""
    nuvem(erro=RuntimeError("rede"))
    assert "não deu para saber" in api.presenca({"caso": _id_do()})["aviso"]


@pytest.mark.parametrize("corpo", [{"caso": NUMERO}, {"numero": NUMERO}, {"caso": None}, {}])
@pytest.mark.parametrize("rota", ["presenca", "presenca_sair"])
def test_presenca_nao_aceita_numero_da_tela(nuvem, rota, corpo):
    falsa = nuvem()
    _com(_caso())
    with pytest.raises(ErroDeRota) as e:
        getattr(api, rota)(corpo)
    assert e.value.status == 400 and falsa.pedidos == []
    with pytest.raises(ErroDeRota):
        getattr(api, rota)({"caso": _id_do(), "numero": NUMERO})
    assert falsa.pedidos == []


def test_caso_sem_numero_de_report_nao_chama_a_nuvem(nuvem):
    falsa = nuvem()
    _com(_caso(numero="sem numero"))
    assert "não deu para saber" in api.presenca({"caso": _id_do("sem numero")})["aviso"]
    api.presenca_sair({"caso": _id_do("sem numero")})
    assert falsa.pedidos == []


def test_sair_vale_mesmo_com_o_caso_ja_fora_da_revisao(nuvem):
    falsa = nuvem()
    _com(_caso())
    api.presenca({"caso": _id_do()})
    _com()
    api.presenca_sair({"caso": _id_do()})
    assert falsa.pedidos[-1] == ("sair", NUMERO)


def test_fechou_durante_a_batida_a_presenca_nao_fica(nuvem):
    falsa = nuvem(linhas=[{"nome": NOME_OUTRO}], durante=lambda: api.presenca_sair({"caso": _id_do()}))
    _com(_caso())
    r = api.presenca({"caso": _id_do()})
    assert falsa.pedidos == [("bater", NUMERO), ("sair", NUMERO), ("sair", NUMERO)]
    assert NOME_OUTRO not in r["aviso"]


def test_parar_o_servidor_tira_as_presencas_que_sobraram(nuvem, tmp_path):
    from app_unico.servidor import Servidor
    from app_unico.tokens import Tokens
    from tests.app_unico.test_caminho_novo import porta_livre_qualquer   # "conftest" muda conforme a suíte
    falsa = nuvem()
    _com(_caso(), _caso(NUMERO_2))
    api.presenca({"caso": _id_do()})
    api.presenca({"caso": _id_do(NUMERO_2)})
    reg = Registro()
    reg.adicionar("caso_aberto", ler=api.ROTAS_LER)
    reg.modulos["caso_aberto"] = api
    srv = Servidor(porta_livre_qualquer(), reg, Tokens(), None, pasta_estatico=str(tmp_path))
    srv.iniciar()
    srv.parar()
    assert sorted(p for p in falsa.pedidos if p[0] == "sair") == [("sair", NUMERO), ("sair", NUMERO_2)]


def test_fechar_o_app_nao_fica_preso_numa_nuvem_parada(nuvem, monkeypatch):
    import threading
    import time
    falsa = nuvem()
    _com(_caso())
    api.presenca({"caso": _id_do()})
    solta = threading.Event()
    monkeypatch.setattr(falsa, "presenca_sair", lambda report: solta.wait(10))
    inicio = time.monotonic()
    api.encerrar(esperar=0.2)
    solta.set()
    assert time.monotonic() - inicio < 5


def test_nome_do_outro_admin_e_numero_nunca_vao_para_o_log(nuvem, caplog):
    caplog.set_level(logging.DEBUG)
    _com(_caso())
    nuvem(linhas=[{"nome": NOME_OUTRO}])
    api.presenca({"caso": _id_do()})
    nuvem(erro=RuntimeError(f"{NOME_OUTRO} {NUMERO}"))
    api.presenca({"caso": _id_do()})
    api.presenca_sair({"caso": _id_do()})
    texto = " ".join(r.getMessage() for r in caplog.records)
    assert NOME_OUTRO not in texto and NUMERO not in texto
