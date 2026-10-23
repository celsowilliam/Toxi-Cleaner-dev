"""Testes do cofre de segredos. Valores sintéticos; nunca tocam o cofre real do usuário."""
import pytest

from toxigarga_core.cofre import CofreSegredos, ErroSegredos, dpapi

windows = pytest.mark.skipif(not dpapi.disponivel(), reason="DPAPI só no Windows")


def _falso(tmp_path):
    # proteção reversível só para testar a lógica fora do DPAPI real
    return CofreSegredos(tmp_path / "s.dat", proteger=lambda b: b[::-1], desproteger=lambda b: b[::-1])


def test_ida_e_volta_e_listar_so_nomes(tmp_path):
    c = _falso(tmp_path)
    c.guardar("GEMINI_API_KEY", "valor-sintetico-123")
    c.guardar("SUPABASE_URL", "https://exemplo")
    assert c.ler("GEMINI_API_KEY") == "valor-sintetico-123"
    assert c.listar() == ["GEMINI_API_KEY", "SUPABASE_URL"]
    assert "valor-sintetico" not in repr(c)


def test_inexistente_e_remover(tmp_path):
    c = _falso(tmp_path)
    assert c.ler("NADA") is None and c.ler("NADA", "x") == "x"
    c.guardar("A", "1")
    assert c.remover("A") and not c.remover("A") and c.listar() == []


def test_arquivo_nao_guarda_valor_em_claro(tmp_path):
    c = CofreSegredos(tmp_path / "s.dat", proteger=lambda b: bytes(x ^ 0x5A for x in b),
                      desproteger=lambda b: bytes(x ^ 0x5A for x in b))
    c.guardar("K", "segredo-visivel")
    assert b"segredo-visivel" not in (tmp_path / "s.dat").read_bytes()


def test_corrompido_nao_vaza_valor_na_mensagem(tmp_path):
    c = _falso(tmp_path)
    c.guardar("K", "segredo-visivel")
    (tmp_path / "s.dat").write_bytes(b"TGSEGR01lixo")
    with pytest.raises(ErroSegredos) as e:
        c.ler("K")
    assert "segredo-visivel" not in str(e.value)
    (tmp_path / "s.dat").write_bytes(b"outro formato")
    with pytest.raises(ErroSegredos):
        c.listar()


@pytest.mark.parametrize("nome", ["", "a b", "../x", "x" * 81, None])
def test_nome_invalido(tmp_path, nome):
    with pytest.raises(ErroSegredos):
        _falso(tmp_path).guardar(nome, "v")


def test_valor_nao_texto(tmp_path):
    with pytest.raises(ErroSegredos):
        _falso(tmp_path).guardar("K", 123)


@windows
def test_dpapi_real_roundtrip(tmp_path):
    c = CofreSegredos(tmp_path / "s.dat")
    c.guardar("K", "valor-sintetico")
    assert c.ler("K") == "valor-sintetico"
    assert b"valor-sintetico" not in (tmp_path / "s.dat").read_bytes()
