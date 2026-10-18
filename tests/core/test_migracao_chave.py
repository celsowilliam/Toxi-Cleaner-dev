import pytest
from cryptography.fernet import Fernet

from toxigarga_core.cofre import Cofre, dpapi
from toxigarga_core.cofre import migracao as m

pytestmark = pytest.mark.skipif(not dpapi.disponivel(), reason="DPAPI só no Windows")


def test_estados(tmp_path):
    k = tmp_path / "k"
    assert m.estado_chave(k) == m.AUSENTE
    k.write_bytes(b"lixo")
    assert m.estado_chave(k) == m.INVALIDA
    k.write_bytes(Fernet.generate_key())
    assert m.estado_chave(k) == m.EM_CLARO


def test_migracao_completa_mantem_dados_legiveis(tmp_path):
    k = tmp_path / "k"
    chave = Fernet.generate_key()
    k.write_bytes(chave)
    dados = tmp_path / "d.dat"
    assert Cofre(chave).salvar_arquivo(dados, {"a": 1})
    with pytest.raises(m.ErroMigracao):
        m.aplicar_protecao(k, confirmar=True)  # sem backup
    backup = m.preparar_protecao(k)
    assert backup.exists() and k.read_bytes().strip() == chave  # original intacto
    with pytest.raises(m.ErroMigracao):
        m.aplicar_protecao(k)  # sem confirmar
    assert m.aplicar_protecao(k, confirmar=True) == m.PROTEGIDA
    assert chave not in k.read_bytes()
    assert Cofre.abrir(k).carregar_arquivo(dados) == {"a": 1}
    assert Cofre.abrir(backup).carregar_arquivo(dados) == {"a": 1}


def test_ja_protegida_recusa(tmp_path):
    k = tmp_path / "k"
    Cofre.criar(k)
    with pytest.raises(m.ErroMigracao):
        m.preparar_protecao(k)
