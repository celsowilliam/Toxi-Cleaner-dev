"""Executável do app único: dados do Clássico, diagnóstico e o que o .spec leva."""
import os

import pytest

from app_unico import __main__ as app
from app_unico import config
from modulos.toxi import caminhos

RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


@pytest.fixture(autouse=True)
def _limpa():
    yield
    caminhos.definir_raiz_dados(None)


def _apontar(tmp_path, linha):
    (tmp_path / app.ARQUIVO_PASTA_CLASSICO).write_text(linha, encoding="utf-8")
    return app.apontar_dados_do_classico(str(tmp_path))


def test_arquivo_ao_lado_do_exe_aponta_os_dados_do_classico(tmp_path):
    classico = tmp_path / "Clássico"
    classico.mkdir()
    (classico / "config.json").write_text("{}", encoding="utf-8")
    assert _apontar(tmp_path, f'"{classico}"') == "ok"
    assert caminhos.raiz_dados() == str(classico)


@pytest.mark.parametrize("linha", ["", "relativa", os.sep * 2 + "servidor" + os.sep + "pasta", "Z:/nao/existe"])
def test_pasta_invalida_nao_muda_nada(tmp_path, linha):
    assert _apontar(tmp_path, linha) == "invalida"
    assert caminhos.raiz_dados() == caminhos.RAIZ_PROJETO


def test_pasta_de_rede_e_recusada_mesmo_existindo(tmp_path, monkeypatch):
    monkeypatch.setattr(os.path, "isfile", lambda p: True)
    monkeypatch.setattr(os.path, "isabs", lambda p: True)
    assert _apontar(tmp_path, os.sep * 2 + "servidor" + os.sep + "pasta") == "invalida"


def test_pasta_sem_config_e_invalida_e_sem_arquivo_e_avisado(tmp_path):
    assert app.apontar_dados_do_classico(str(tmp_path)) == "sem_arquivo"
    assert _apontar(tmp_path, str(tmp_path)) == "invalida"
    assert caminhos.raiz_dados() == caminhos.RAIZ_PROJETO


def test_diagnostico_nao_abre_porta_nem_janela_e_diz_o_estado(tmp_path, monkeypatch):
    monkeypatch.setattr(app, "Servidor", lambda *a, **k: pytest.fail("abriu servidor"))
    monkeypatch.setattr(app, "InstanciaUnica", lambda: pytest.fail("pegou o mutex"))
    monkeypatch.setattr(config, "pasta_dados", lambda: str(tmp_path))
    assert app.main(["--diagnostico"]) == 0
    texto = (tmp_path / "logs" / "diagnostico_unico.txt").read_text(encoding="utf-8")
    assert "acoes reais ligadas: True" in texto and "dono de toxi.punir neste PC: classico" in texto and "falhas: nenhuma" in texto and "RESULTADO: OK" in texto


def test_diagnostico_acusa_tela_ausente(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "PASTA_ESTATICO", str(tmp_path / "x"))
    assert app.diagnostico(str(tmp_path), "ok") == 1


def test_spec_leva_a_tela_e_o_replay_e_nao_leva_segredo():
    spec = open(os.path.join(RAIZ, "ToxiUnico.spec"), encoding="utf-8").read()
    assert "app_unico/estatico" in spec and "replay_exe.datas" in spec and '"credenciais"' in spec
    for proibido in ('".env', "toxi_historico", "equipe_servidor", "preferencias_user", "PerfilGarga"):
        assert proibido not in spec
