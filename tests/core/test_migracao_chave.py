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


def test_cifrar_arquivo_json_preserva_dados_e_faz_backup(tmp_path):
    c = Cofre(Fernet.generate_key())
    f = tmp_path / "h.json"
    f.write_text('{"nick": "é", "n": [1, 2]}', encoding="utf-8")
    assert m.arquivo_em_claro(f)
    assert m.cifrar_arquivo_json(f, c) is True
    assert not m.arquivo_em_claro(f) and b"nick" not in f.read_bytes()
    assert c.carregar_arquivo(f, aceitar_legado_claro=False) == {"nick": "é", "n": [1, 2]}
    assert (tmp_path / "h.json.claro.bak").exists()
    assert m.cifrar_arquivo_json(f, c) is False  # idempotente


def test_cifrar_arquivo_inexistente_ou_nao_json(tmp_path):
    c = Cofre(Fernet.generate_key())
    assert m.cifrar_arquivo_json(tmp_path / "nada.json", c) is False
    (tmp_path / "x.csv").write_text("a,b\n1,2\n")
    assert m.cifrar_arquivo_json(tmp_path / "x.csv", c) is False
