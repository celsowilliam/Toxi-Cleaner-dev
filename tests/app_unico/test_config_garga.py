"""F7/F8: Configurações do Garga (config_garga). Pasta temporária, cofre falso, sem rede e sem abrir pasta de verdade."""
import ast
import json
import os

import pytest

from app_unico.contrato import ErroDeRota, Registro
from app_unico.secoes.config_garga import api
from modulos.garga import core, security
from toxigarga_core.cofre import pareamento

CODIGO = "ABCDE-FGHJK-LMNPQ-RSTUV"


@pytest.fixture(autouse=True)
def mundo(monkeypatch, tmp_path):
    monkeypatch.setattr(core, "APP_DIR", str(tmp_path))
    monkeypatch.setattr(core, "LOCAL_PREFS_FILE", str(tmp_path / "prefs.json"))
    monkeypatch.setattr(core, "LOG_PATH", str(tmp_path / "logs" / "garga_system.log"))
    estado = {"cfg": None, "chamadas": [], "falha": None, "avisos": 0}

    def parear(texto, gcid, nome):
        estado["chamadas"].append((texto, gcid, nome))
        if estado["falha"]:
            raise estado["falha"]
        estado["cfg"] = pareamento.ConfigEquipe("https://x.exemplo.test", "k", CODIGO, gcid, nome)

    monkeypatch.setattr(pareamento, "carregar", lambda cofre=None: estado["cfg"])
    monkeypatch.setattr(pareamento, "parear", parear)
    monkeypatch.setattr(pareamento, "desparear", lambda cofre=None: estado.update(cfg=None))
    monkeypatch.setattr(api.conexao, "notificar_mudanca", lambda: estado.update(avisos=estado["avisos"] + 1))
    return estado


def erro(fn, params):
    with pytest.raises(ErroDeRota) as e:
        fn(params)
    return e.value.status, e.value.codigo


def prefs():
    return security.carregar_criptografado(core.LOCAL_PREFS_FILE, core.APP_DIR, None)


def test_as_rotas_que_escrevem_sao_locais_e_nenhuma_e_acao_real():
    reg = Registro()
    reg.adicionar("config_garga", ler=api.ROTAS_LER, agir=api.ROTAS_AGIR, locais=api.ROTAS_LOCAIS)
    assert sorted((e, r) for _s, r, e in reg.listar()) == [
        ("ler", "ler"), ("local", "abrir_logs"), ("local", "equipe_conectar"), ("local", "equipe_desconectar"),
        ("local", "salvar")]
    assert api.ROTAS_AGIR == {}


def test_sem_arquivo_o_modo_fantasma_vem_ligado():
    r = api.ler({})
    assert r["invisivel"] is True and r["planilha"] == r["planilhas"][0] and r["admin_id"] == ""
    assert r["equipe"] == {"conectada": False, "gcid": "", "nome": ""}


def test_salvar_fica_salvo_e_mantem_as_outras_chaves():
    core.save_local_prefs({"admin_id": "42", "planilha": "Celso", "outra": 1})
    assert api.salvar({"invisivel": False})["invisivel"] is False
    assert api.salvar({"planilha": "Gui"})["planilha"] == "Gui"
    assert prefs() == {"admin_id": "42", "planilha": "Gui", "outra": 1, "invisivel": False}
    assert api.ler({})["invisivel"] is False


@pytest.mark.parametrize("params,codigo", [
    ({}, "campos_invalidos"), ({"outra": 1}, "campos_invalidos"), ({"invisivel": "nao"}, "campo_invalido"),
    ({"admin_id": "0"}, "admin_invalido"), ({"admin_id": 42}, "admin_invalido"),
    ({"planilha": "Outro"}, "planilha_invalida"),
])
def test_salvar_recusa_valor_ruim_sem_gravar(params, codigo):
    assert erro(api.salvar, params) == (400, codigo)
    assert not os.path.exists(core.LOCAL_PREFS_FILE)


def test_preferencias_ilegiveis_nao_sao_sobrescritas():
    open(core.LOCAL_PREFS_FILE, "wb").write(b"lixo")
    assert erro(api.salvar, {"invisivel": False}) == (503, "nao_consegui_ler")
    assert erro(api.ler, {}) == (503, "nao_consegui_ler")
    assert open(core.LOCAL_PREFS_FILE, "rb").read() == b"lixo"


def test_gravacao_que_falha_calada_vira_erro(monkeypatch):
    monkeypatch.setattr(core, "save_local_prefs", lambda dados: None)
    assert erro(api.salvar, {"invisivel": False}) == (503, "nao_consegui_gravar")


def test_abrir_logs_abre_so_a_pasta_fixa(monkeypatch):
    abertas = []
    monkeypatch.setattr(api, "_abrir", abertas.append)
    assert api.abrir_logs({}) == {"aberta": True} and abertas == [os.path.dirname(core.LOG_PATH)]
    assert erro(api.abrir_logs, {"pasta": "C:/"}) == (400, "campos_invalidos") and len(abertas) == 1


def test_conectar_a_equipe_nao_devolve_o_codigo(mundo, caplog):
    r = api.equipe_conectar({"codigo": CODIGO, "gcid": "12345", "nome": "Staff"})
    assert r == {"equipe": {"conectada": True, "gcid": "12345", "nome": "Staff"}} and mundo["avisos"] == 1
    assert CODIGO not in json.dumps([r, api.ler({})]) and CODIGO not in caplog.text


def test_codigo_vazio_reaproveita_o_guardado(mundo):
    assert erro(api.equipe_conectar, {"codigo": "", "gcid": "12345", "nome": "S"}) == (400, "codigo_vazio")
    api.equipe_conectar({"codigo": CODIGO, "gcid": "12345", "nome": "S"})
    api.equipe_conectar({"codigo": "", "gcid": "12345", "nome": "Outro"})
    assert pareamento.ler_string(mundo["chamadas"][-1][0])[2] == CODIGO


@pytest.mark.parametrize("falha,esperado", [
    (pareamento.ErroFormatoCodigo("x"), (400, "codigo_invalido")),
    (pareamento.ErroSemInternet("x"), (503, "sem_internet")),
    (pareamento.ErroServidorNaoConfigurado("x"), (409, "servidor_nao_configurado")),
    (pareamento.ErroPareamento("x"), (409, "codigo_recusado")),
    (RuntimeError(CODIGO), (503, "nao_consegui_conectar")),
])
def test_conectar_que_falha_nao_avisa_ninguem(mundo, caplog, falha, esperado):
    mundo["falha"] = falha
    assert erro(api.equipe_conectar, {"codigo": CODIGO, "gcid": "12345", "nome": "S"}) == esperado
    assert mundo["avisos"] == 0 and mundo["cfg"] is None and CODIGO not in caplog.text


def test_identidade_ruim_nem_chama_o_servidor(mundo):
    assert erro(api.equipe_conectar, {"codigo": CODIGO, "gcid": "12", "nome": "S"}) == (400, "identidade_invalida")
    assert mundo["chamadas"] == []


def test_desconectar_pede_confirmacao(mundo):
    api.equipe_conectar({"codigo": CODIGO, "gcid": "12345", "nome": "S"})
    assert erro(api.equipe_desconectar, {"confirmar": False}) == (400, "confirmacao_ausente") and mundo["cfg"]
    assert api.equipe_desconectar({"confirmar": True})["equipe"]["conectada"] is False


def test_cofre_ilegivel_nao_vira_desconectado(monkeypatch):
    def falha(cofre=None):
        raise OSError("x")

    monkeypatch.setattr(pareamento, "carregar", falha)
    assert erro(api.ler, {}) == (503, "nao_consegui_ler")


def test_a_secao_so_toca_preferencias_e_o_caminho_do_log():
    arvore = ast.parse(open(api.__file__, encoding="utf-8").read())
    do_core = {n.attr for n in ast.walk(arvore)
               if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id == "core"}
    assert do_core <= {"load_local_prefs", "save_local_prefs", "LOCAL_PREFS_FILE", "LOG_PATH"}
