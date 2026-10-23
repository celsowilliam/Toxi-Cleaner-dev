import pytest

from toxigarga_core.cofre import CofreSegredos
from toxigarga_core.cofre import pareamento as p

URL = "https://x.supabase.co"
CHAVE = "anon-sintetica"
CODIGO = "tg_" + "ef" * 20
OK = lambda *_: {"versao": 1}  # noqa: E731


def cofre(tmp_path):
    return CofreSegredos(tmp_path / "s.dat", proteger=lambda b: b[::-1], desproteger=lambda b: b[::-1])


def test_codigo_legivel_da_ferramenta_tambem_vale():
    legivel = "K7QXM-4TZ9B-HN2WC-R8VDP"
    assert p.ler_string(p.montar_string(URL, CHAVE, legivel)) == (URL, CHAVE, legivel)


def test_string_ida_e_volta():
    s = p.montar_string(URL, CHAVE, CODIGO)
    assert s.startswith("TG1.") and CODIGO not in s
    assert p.ler_string(s) == (URL, CHAVE, CODIGO)


@pytest.mark.parametrize("texto", ["", "abc", "TG1.@@@", "TG1.e30", p.montar_string("http://x.com", "k", CODIGO),
                                   p.montar_string(URL, "k", "curto"), p.montar_string(URL, "k", "tem espaco no meio do codigo")])
def test_string_invalida_nao_ecoa_conteudo(texto):
    with pytest.raises(p.ErroPareamento) as e:
        p.ler_string(texto)
    assert CODIGO not in str(e.value)


@pytest.mark.parametrize("gcid,nome", [("abc", "Ana"), ("123", "Ana"), ("123456789", "Ana"), ("", "Ana"), ("12 34", "Ana"),
                                       ("1234", ""), ("1234", "   "), ("1234", "x" * 81), ("1234", "Ana\nBia")])
def test_identidade_invalida_nao_chega_ao_servidor_nem_ao_cofre(tmp_path, gcid, nome):
    c = cofre(tmp_path)
    chamou = []
    with pytest.raises(p.ErroPareamento):
        p.parear(p.montar_string(URL, CHAVE, CODIGO), gcid, nome, c, validar=lambda *a: chamou.append(a))
    assert chamou == [] and c.listar() == [] and p.carregar(c) is None


def test_parear_valida_antes_de_gravar_e_nao_vaza_o_codigo(tmp_path):
    c = cofre(tmp_path)

    def recusa(*_):
        from toxigarga_core.history import AcessoNegado
        raise AcessoNegado("acesso_negado")

    with pytest.raises(p.ErroPareamento) as e:
        p.parear(p.montar_string(URL, CHAVE, CODIGO), "1234567", "Ana", c, validar=recusa)
    assert CODIGO not in str(e.value) and "código da equipe" in str(e.value)
    assert c.listar() == [] and p.carregar(c) is None


def test_parear_grava_no_cofre_e_carregar_devolve_config_com_gcid_e_nome(tmp_path):
    c = cofre(tmp_path)
    recebido = []
    perfil = p.parear(p.montar_string(URL, CHAVE, CODIGO), " 1234567 ", " Ana Souza ", c,
                      validar=lambda *a: recebido.append(a) or {"versao": 1})
    assert perfil == {"gcid": "1234567", "nome": "Ana Souza"}
    assert recebido == [(URL, CHAVE, CODIGO, "1234567", "Ana Souza")]
    cfg = p.carregar(c)
    assert (cfg.url, cfg.chave, cfg.codigo, cfg.gcid, cfg.nome) == (URL, CHAVE, CODIGO, "1234567", "Ana Souza")
    assert CODIGO not in repr(cfg) and not hasattr(cfg, "dispositivo")
    assert p.perfil(c) == {"gcid": "1234567", "nome": "Ana Souza"}
    assert "DISPOSITIVO_ID" not in c.listar()


def test_codigo_novo_substitui_o_antigo_depois_da_rotacao(tmp_path):
    c = cofre(tmp_path)
    p.parear(p.montar_string(URL, CHAVE, CODIGO), "1234", "Ana", c, validar=OK)
    novo = "tg_" + "01" * 20
    p.parear(p.montar_string(URL, CHAVE, novo), "1234", "Ana", c, validar=OK)
    assert p.carregar(c).codigo == novo


def test_desparear_remove_codigo_e_identidade(tmp_path):
    c = cofre(tmp_path)
    p.parear(p.montar_string(URL, CHAVE, CODIGO), "1234", "Ana", c, validar=OK)
    p.desparear(c)
    assert p.carregar(c) is None and p.perfil(c) is None
