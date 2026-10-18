import pytest

from toxigarga_core.cofre import CofreSegredos
from toxigarga_core.cofre import pareamento as p

URL = "https://x.supabase.co"
CHAVE = "anon-sintetica"
CODIGO = "tg_" + "ef" * 20


def cofre(tmp_path):
    return CofreSegredos(tmp_path / "s.dat", proteger=lambda b: b[::-1], desproteger=lambda b: b[::-1])


def test_string_ida_e_volta():
    s = p.montar_string(URL, CHAVE, CODIGO)
    assert s.startswith("TG1.") and CODIGO not in s
    assert p.ler_string(s) == (URL, CHAVE, CODIGO)


@pytest.mark.parametrize("texto", ["", "abc", "TG1.@@@", "TG1.e30", p.montar_string("http://x.com", "k", CODIGO),
                                   p.montar_string(URL, "k", "semprefixo")])
def test_string_invalida_nao_ecoa_conteudo(texto):
    with pytest.raises(p.ErroPareamento) as e:
        p.ler_string(texto)
    assert CODIGO not in str(e.value)


def test_parear_valida_antes_de_gravar(tmp_path):
    c = cofre(tmp_path)

    def recusa(*_):
        raise RuntimeError("acesso_negado")

    with pytest.raises(p.ErroPareamento) as e:
        p.parear(p.montar_string(URL, CHAVE, CODIGO), c, validar=recusa)
    assert CODIGO not in str(e.value) and c.listar() == [] and p.carregar(c) is None


def test_parear_grava_no_cofre_e_carregar_devolve_config(tmp_path):
    c = cofre(tmp_path)
    perfil = p.parear(p.montar_string(URL, CHAVE, CODIGO), c,
                      validar=lambda u, k, cod: {"nome": "Ana", "admin_id": "9", "papel": "admin"})
    assert perfil == {"nome": "Ana", "admin_id": "9", "papel": "admin"}
    cfg = p.carregar(c)
    assert cfg.url == URL and cfg.chave == CHAVE and cfg.codigo == CODIGO
    assert cfg.dispositivo and p.carregar(c).dispositivo == cfg.dispositivo  # estável
    assert CODIGO not in repr(cfg)
    assert p.perfil(c)["papel"] == "admin"


def test_desparear_remove_codigo_mas_mantem_dispositivo(tmp_path):
    c = cofre(tmp_path)
    p.parear(p.montar_string(URL, CHAVE, CODIGO), c, validar=lambda *_: {"nome": "A", "admin_id": "1", "papel": "membro"})
    disp = p.dispositivo_id(c)
    p.desparear(c)
    assert p.carregar(c) is None and p.dispositivo_id(c) == disp
