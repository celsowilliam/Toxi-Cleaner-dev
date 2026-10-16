"""Testes do security.py. Usam sempre uma pasta temporária (a chave é criada ao lado dela),
nunca a pasta/chave real do Garga."""
import json
import os
import sys

import pytest
from cryptography.fernet import Fernet

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))  # raiz: pacote `src`
from src import security  # noqa: E402


@pytest.fixture
def pasta(tmp_path):
    p = tmp_path / "GargaIntelData"
    p.mkdir()
    return str(p)


def test_roundtrip_cifrado_mantem_formato_fernet(pasta):
    arq = os.path.join(pasta, "d.json")
    assert security.salvar_criptografado(arq, {"a": 1}, pasta)
    bruto = open(arq, "rb").read()
    assert bruto.startswith(b"gAAAA")  # token Fernet
    assert security.carregar_criptografado(arq, pasta, {}) == {"a": 1}
    chave = security.obter_chave(pasta)
    assert json.loads(Fernet(chave).decrypt(bruto)) == {"a": 1}


def test_legado_em_claro_e_aproveitado_e_cifrado_no_proximo_salvamento(pasta):
    arq = os.path.join(pasta, "d.json")
    with open(arq, "w", encoding="utf-8") as f:
        json.dump({"scores": {"2026-10-08": {"1": {"smurfs": 3, "principais": 1}}}}, f)
    dados = security.carregar_criptografado(arq, pasta, {"scores": {}})
    assert dados["scores"]["2026-10-08"]["1"]["smurfs"] == 3
    assert not os.path.exists(arq + ".corrompido.bak")
    assert open(arq, "rb").read().startswith(b"{")  # leitura não altera o arquivo
    security.salvar_criptografado(arq, dados, pasta)
    assert open(arq, "rb").read().startswith(b"gAAAA")
    assert security.carregar_criptografado(arq, pasta, {}) == dados


def test_legado_em_claro_lista(pasta):
    arq = os.path.join(pasta, "h.json")
    with open(arq, "w", encoding="utf-8") as f:
        json.dump([{"id": "1"}], f)
    assert security.carregar_criptografado(arq, pasta, []) == [{"id": "1"}]


def test_chave_diferente_continua_preservando_o_arquivo(pasta):
    arq = os.path.join(pasta, "d.json")
    original = Fernet(Fernet.generate_key()).encrypt(b'{"x": 1}')
    with open(arq, "wb") as f:
        f.write(original)
    assert security.carregar_criptografado(arq, pasta, {"vazio": True}) == {"vazio": True}
    assert open(arq + ".corrompido.bak", "rb").read() == original


def test_lixo_nao_json_continua_corrompido(pasta):
    arq = os.path.join(pasta, "d.json")
    with open(arq, "wb") as f:
        f.write(b"\xff\xfe nao e json nem token")
    assert security.carregar_criptografado(arq, pasta, {"p": 1}) == {"p": 1}
    assert os.path.exists(arq + ".corrompido.bak")


def test_json_escalar_nao_e_aceito_como_legado(pasta):
    arq = os.path.join(pasta, "d.json")
    with open(arq, "w") as f:
        f.write("123")
    assert security.carregar_criptografado(arq, pasta, {"p": 1}) == {"p": 1}


def test_arquivo_ausente_devolve_padrao(pasta):
    assert security.carregar_criptografado(os.path.join(pasta, "nada"), pasta, {"p": 2}) == {"p": 2}
