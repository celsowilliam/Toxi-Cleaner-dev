"""F2: limite de pontos por jogador (config_toxi). Pasta temporária, sem rede, sem GC."""
import json

import pytest

from app_unico.contrato import ErroDeRota, Registro
from app_unico.secoes.config_toxi import api


@pytest.fixture(autouse=True)
def _pasta(tmp_path, monkeypatch):
    monkeypatch.setattr(api, "raiz_dados", lambda: str(tmp_path))
    return tmp_path


def _arquivo(tmp_path):
    return tmp_path / api.ARQUIVO


def _erro(fn, *args):
    with pytest.raises(ErroDeRota) as e:
        fn(*args)
    return e.value.status, e.value.codigo


def test_registra_ler_como_leitura_e_salvar_como_escrita_local_so_nesta_secao():
    reg = Registro()
    reg.adicionar("config_toxi", ler=api.ROTAS_LER, agir=api.ROTAS_AGIR, locais=api.ROTAS_LOCAIS)
    assert sorted((e, r) for _s, r, e in reg.listar()) == [("ler", "ler"), ("local", "salvar")]
    assert api.ROTAS_AGIR == {}


def test_sem_arquivo_ler_devolve_o_padrao_100_e_o_teto():
    assert api.ler({}) == {"rp_limite": 100, "padrao": 100, "teto": 10000}


def test_salvar_grava_so_o_limite_e_mantem_as_outras_chaves(_pasta):
    arq = _arquivo(_pasta)
    arq.write_text(json.dumps({"navegador": "edge", "modo_fantasma": True, "rp_limite": 100}), encoding="utf-8")
    assert api.salvar({"rp_limite": 2500}) == {"rp_limite": 2500}
    assert json.loads(arq.read_text(encoding="utf-8")) == {"navegador": "edge", "modo_fantasma": True, "rp_limite": 2500}
    assert api.ler({})["rp_limite"] == 2500


def test_salvar_cria_o_arquivo_quando_nao_existe(_pasta):
    api.salvar({"rp_limite": 1})
    assert json.loads(_arquivo(_pasta).read_text(encoding="utf-8")) == {"rp_limite": 1}


@pytest.mark.parametrize("valor", [0, -5, 10001, True, False, "100", 2.5, None, []])
def test_valor_fora_de_1_a_10000_ou_de_outro_tipo_e_400_e_nao_muda_o_arquivo(_pasta, valor):
    arq = _arquivo(_pasta)
    arq.write_text(json.dumps({"navegador": "edge"}), encoding="utf-8")
    antes = arq.read_text(encoding="utf-8")
    assert _erro(api.salvar, {"rp_limite": valor}) == (400, "limite_invalido")
    assert arq.read_text(encoding="utf-8") == antes


def test_limites_1_e_10000_sao_aceitos(_pasta):
    api.salvar({"rp_limite": 10000})
    assert api.ler({})["rp_limite"] == 10000
    api.salvar({"rp_limite": 1})
    assert api.ler({})["rp_limite"] == 1


@pytest.mark.parametrize("params", [{}, {"rp_limite": 100, "navegador": "x"}, {"outro": 1}])
def test_campos_a_mais_ou_a_menos_sao_400(params):
    assert _erro(api.salvar, params) == (400, "campos_invalidos")


def test_arquivo_ilegivel_ler_e_503_e_salvar_nao_sobrescreve(_pasta):
    arq = _arquivo(_pasta)
    arq.write_text("{isto não é json", encoding="utf-8")
    antes = arq.read_text(encoding="utf-8")
    assert _erro(api.ler, {}) == (503, "nao_consegui_ler")
    assert _erro(api.salvar, {"rp_limite": 50}) == (503, "nao_consegui_ler")
    assert arq.read_text(encoding="utf-8") == antes


def test_arquivo_com_lixo_na_chave_ler_e_503_e_nao_mostra_o_padrao(_pasta):
    _arquivo(_pasta).write_text(json.dumps({"rp_limite": "muito"}), encoding="utf-8")
    assert _erro(api.ler, {}) == (503, "nao_consegui_ler")


def test_falha_ao_gravar_responde_503_e_o_arquivo_antigo_continua(_pasta, monkeypatch):
    arq = _arquivo(_pasta)
    arq.write_text(json.dumps({"rp_limite": 100}), encoding="utf-8")

    def falha(*a, **k):
        raise OSError("disco cheio")
    monkeypatch.setattr(api.os, "replace", falha)
    assert _erro(api.salvar, {"rp_limite": 300}) == (503, "nao_consegui_gravar")
    assert json.loads(arq.read_text(encoding="utf-8")) == {"rp_limite": 100}


@pytest.mark.parametrize("bruto, esperado", [("100", 100), ("1", 1), ("10000", 10000), (250, 250)])
def test_le_o_que_o_classico_grava_como_texto_e_como_numero(_pasta, bruto, esperado):
    _arquivo(_pasta).write_text(json.dumps({"rp_limite": bruto}), encoding="utf-8")
    assert api.ler({})["rp_limite"] == esperado


@pytest.mark.parametrize("bruto", ["abc", "0", "10001", "100.0", " 100", "-5", "", True, 100.5, None])
def test_valor_do_arquivo_que_nao_e_limite_valido_e_503_nunca_o_padrao(_pasta, bruto):
    _arquivo(_pasta).write_text(json.dumps({"rp_limite": bruto}), encoding="utf-8")
    assert _erro(api.ler, {}) == (503, "nao_consegui_ler")
