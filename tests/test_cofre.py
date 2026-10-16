"""Testes SEMPRE com chave temporaria; nunca tocam a chave real do Garga."""
import json

import pytest
from cryptography.fernet import Fernet

from toxigarga_core.secrets import CABECALHO_DPAPI, Cofre, ErroDecifrar, caminho_chave_garga, dpapi

windows = pytest.mark.skipif(not dpapi.disponivel(), reason="DPAPI so no Windows")


def test_cifrar_decifrar_roundtrip():
    c = Cofre(Fernet.generate_key())
    assert c.decifrar(c.cifrar("olá")) == "olá".encode()
    assert c.decifrar_json(c.cifrar_json({"a": [1, "é"]})) == {"a": [1, "é"]}


def test_chave_errada_levanta_erro_proprio():
    token = Cofre(Fernet.generate_key()).cifrar("x")
    with pytest.raises(ErroDecifrar):
        Cofre(Fernet.generate_key()).decifrar(token)


def test_chave_invalida_recusada():
    with pytest.raises(ValueError):
        Cofre(b"nao-e-chave")


def test_abrir_chave_existente_formato_do_garga(tmp_path):
    chave = Fernet.generate_key()
    arq = tmp_path / ".garga_master.key"
    arq.write_bytes(chave)
    token = Fernet(chave).encrypt(b"dado do garga")
    assert Cofre.abrir(arq).decifrar(token) == b"dado do garga"
    assert arq.read_bytes() == chave  # nao altera a chave existente


def test_criar_nao_sobrescreve_chave_existente(tmp_path):
    arq = tmp_path / "k.key"
    arq.write_bytes(Fernet.generate_key())
    antes = arq.read_bytes()
    with pytest.raises(FileExistsError):
        Cofre.criar(arq)
    assert arq.read_bytes() == antes


def test_criar_sem_protecao_grava_chave_em_texto(tmp_path):
    arq = tmp_path / "k.key"
    c = Cofre.criar(arq, proteger=False)
    assert Cofre.abrir(arq).decifrar(c.cifrar("z")) == b"z"


@windows
def test_criar_com_dpapi_e_reabrir(tmp_path):
    arq = tmp_path / "k.key"
    c = Cofre.criar(arq, proteger=True)
    assert arq.read_bytes().startswith(CABECALHO_DPAPI)
    assert Cofre.abrir(arq).decifrar(c.cifrar("seg")) == b"seg"
    assert Cofre.abrir_ou_criar(arq).decifrar(c.cifrar("seg")) == b"seg"


@windows
def test_dpapi_roundtrip_e_entropia():
    blob = dpapi.proteger(b"abc", b"e1")
    assert blob != b"abc" and dpapi.desproteger(blob, b"e1") == b"abc"
    with pytest.raises(dpapi.ErroDPAPI):
        dpapi.desproteger(blob, b"outra")


def test_arquivo_compativel_com_formato_do_security_py(tmp_path):
    """security.py grava Fernet(json); o Cofre le isso e vice-versa."""
    chave = Fernet.generate_key()
    f = tmp_path / "d.json"
    f.write_bytes(Fernet(chave).encrypt(json.dumps({"x": 1}).encode()))
    c = Cofre(chave)
    assert c.carregar_arquivo(f) == {"x": 1}
    assert c.salvar_arquivo(f, {"y": 2}) is True
    assert json.loads(Fernet(chave).decrypt(f.read_bytes())) == {"y": 2}


def test_arquivo_ausente_devolve_copia_do_padrao(tmp_path):
    padrao = {"a": []}
    r = Cofre(Fernet.generate_key()).carregar_arquivo(tmp_path / "nada", padrao)
    assert r == padrao and r is not padrao


def test_legado_em_claro_e_aceito_sem_alterar(tmp_path):
    f = tmp_path / "d.json"
    f.write_text(json.dumps({"scores": {}}), encoding="utf-8")
    c = Cofre(Fernet.generate_key())
    assert c.carregar_arquivo(f) == {"scores": {}}
    assert json.loads(f.read_text(encoding="utf-8")) == {"scores": {}}
    assert not (tmp_path / "d.json.corrompido.bak").exists()


def test_chave_errada_preserva_arquivo_e_devolve_padrao(tmp_path):
    f = tmp_path / "d.json"
    f.write_bytes(Cofre(Fernet.generate_key()).cifrar_json({"x": 1}))
    original = f.read_bytes()
    r = Cofre(Fernet.generate_key()).carregar_arquivo(f, {"vazio": True})
    assert r == {"vazio": True}
    assert (tmp_path / "d.json.corrompido.bak").read_bytes() == original
    assert f.read_bytes() == original


def test_sem_legado_claro_trata_como_corrompido(tmp_path):
    f = tmp_path / "d.json"
    f.write_text("{}", encoding="utf-8")
    r = Cofre(Fernet.generate_key()).carregar_arquivo(f, {"p": 1}, aceitar_legado_claro=False)
    assert r == {"p": 1}


def test_caminho_chave_garga_segue_a_regra_atual(tmp_path):
    assert caminho_chave_garga(tmp_path / "GargaIntelData") == tmp_path / "GargaIntelKeys" / ".garga_master.key"
