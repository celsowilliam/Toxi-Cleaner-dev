"""O staff digita só o CÓDIGO (qualquer caixa, com/sem hífens/espaços); a string TG1. continua valendo como alternativa."""
import json

import pytest

from toxigarga_core.cofre import CofreSegredos
from toxigarga_core.cofre import pareamento as p
from toxigarga_core.cofre.servidor_equipe import servidor_equipe

CODIGO = "K7QXM-4TZ9B-HN2WC-R8VDP"
URL, CHAVE = "https://teste.supabase.co", "anon-sintetica"
SERVIDOR = lambda: (URL, CHAVE)  # noqa: E731


def cofre(tmp_path):
    return CofreSegredos(tmp_path / "s.dat", proteger=lambda b: b[::-1], desproteger=lambda b: b[::-1])


@pytest.mark.parametrize("digitado", [CODIGO, CODIGO.lower(), CODIGO.replace("-", ""), CODIGO.replace("-", " "),
                                      "  " + CODIGO.lower().replace("-", "") + "  ", "k7qxm 4tz9b-hn2wc r8vdp",
                                      "K7QXM–4TZ9B–HN2WC–R8VDP"])
def test_normaliza_para_o_formato_com_hifens(digitado):
    assert p.normalizar_codigo(digitado) == CODIGO


@pytest.mark.parametrize("digitado", ["", "abc", CODIGO[:-1], CODIGO + "A", "K7QXM-4TZ9B-HN2WC-R8VD0",   # 0 e O/1/I não existem
                                      "K7QXM-4TZ9B-HN2WC-R8VD!", "TG1x"])
def test_formato_invalido_levanta_erro_proprio_sem_eco(digitado):
    with pytest.raises(p.ErroFormatoCodigo) as e:
        p.normalizar_codigo(digitado)
    assert "formato do código inválido" in str(e.value) and digitado.strip() not in str(e.value) or not digitado.strip()


def test_so_o_codigo_usa_a_url_e_a_chave_da_configuracao():
    assert p.resolver_entrada(CODIGO.lower().replace("-", ""), servidor=SERVIDOR) == (URL, CHAVE, CODIGO)


def test_string_tg1_continua_valendo_inclusive_em_minusculas_no_prefixo():
    s = p.montar_string("https://outro.supabase.co", "k", CODIGO)
    assert p.resolver_entrada(s, servidor=lambda: None) == ("https://outro.supabase.co", "k", CODIGO)
    assert p.resolver_entrada("tg1." + s[4:], servidor=lambda: None)[2] == CODIGO


def test_string_tg1_corrompida_nao_cai_no_parse_de_codigo():
    with pytest.raises(p.ErroPareamento) as e:
        p.resolver_entrada("TG1.@@@", servidor=SERVIDOR)
    assert not isinstance(e.value, p.ErroFormatoCodigo) and "corrompida" in str(e.value)


def test_sem_servidor_configurado_mensagem_propria():
    with pytest.raises(p.ErroServidorNaoConfigurado):
        p.resolver_entrada(CODIGO, servidor=lambda: None)


def test_parear_so_com_codigo_valida_no_servidor_e_grava_codigo_normalizado(tmp_path, monkeypatch):
    monkeypatch.setattr(p, "servidor_equipe", SERVIDOR)
    c = cofre(tmp_path)
    visto = []
    p.parear(CODIGO.lower().replace("-", " "), "1234567", "Ana", c, validar=lambda *a: visto.append(a))
    assert visto == [(URL, CHAVE, CODIGO, "1234567", "Ana")]
    cfg = p.carregar(c)
    assert (cfg.url, cfg.chave, cfg.codigo, cfg.gcid) == (URL, CHAVE, CODIGO, "1234567")


def test_tres_erros_separados(tmp_path, monkeypatch):
    from toxigarga_core.history import AcessoNegado
    from toxigarga_core.history.nuvem import ErroTemporario

    monkeypatch.setattr(p, "servidor_equipe", SERVIDOR)
    c = cofre(tmp_path)

    def levanta(exc):
        def f(*_):
            raise exc
        return f

    with pytest.raises(p.ErroFormatoCodigo):
        p.parear("curto", "1234567", "Ana", c, validar=lambda *a: None)
    with pytest.raises(p.ErroPareamento) as recusado:
        p.parear(CODIGO, "1234567", "Ana", c, validar=levanta(AcessoNegado("acesso_negado")))
    with pytest.raises(p.ErroSemInternet) as sem_net:
        p.parear(CODIGO, "1234567", "Ana", c, validar=levanta(ErroTemporario("rede indisponivel (URLError)")))
    assert "recusou" in str(recusado.value) and "internet" in str(sem_net.value)
    assert not isinstance(recusado.value, (p.ErroFormatoCodigo, p.ErroSemInternet))
    assert CODIGO not in str(recusado.value) + str(sem_net.value) and c.listar() == []


def test_servidor_equipe_ordem_env_arquivo_constantes(tmp_path, monkeypatch):
    assert servidor_equipe(str(tmp_path), ambiente={}) is None
    (tmp_path / "equipe_servidor.json").write_text(json.dumps({"url": "https://a.supabase.co/", "chave": "k1"}), encoding="utf-8")
    assert servidor_equipe(str(tmp_path), ambiente={}) == ("https://a.supabase.co", "k1")
    env = {"TOXI_EQUIPE_URL": "https://b.supabase.co", "TOXI_EQUIPE_CHAVE": "k2"}
    assert servidor_equipe(str(tmp_path), ambiente=env) == ("https://b.supabase.co", "k2")
    (tmp_path / "equipe_servidor.json").write_text(json.dumps({"url": "http://inseguro.com", "chave": "k"}), encoding="utf-8")
    assert servidor_equipe(str(tmp_path), ambiente={}) is None            # só https
    (tmp_path / "equipe_servidor.json").write_text("{quebrado", encoding="utf-8")
    assert servidor_equipe(str(tmp_path), ambiente={}) is None


def test_config_json_do_github_nao_define_o_servidor(tmp_path):
    (tmp_path / "config.json").write_text(json.dumps({"equipe_url": "https://x.supabase.co", "equipe_chave": "k"}), encoding="utf-8")
    assert servidor_equipe(str(tmp_path), ambiente={}) is None


def test_arquivo_local_esta_no_gitignore():
    from pathlib import Path
    assert "equipe_servidor.json" in (Path(__file__).resolve().parents[2] / ".gitignore").read_text(encoding="utf-8")


@pytest.mark.parametrize("erro,trecho", [("HTTP 404: serviço do histórico indisponível ou não configurado", "migration 0003"),
                                         ("HTTP 401: serviço do histórico indisponível ou não configurado", "anon key"),
                                         ("HTTP 403: x", "anon key"), ("HTTP 503", "indisponível agora"),
                                         ("HTTP 400: x", "HTTP 400"), ("resposta inválida do servidor", "confira a URL")])
def test_erro_http_vira_mensagem_util_sem_vazar_nada(tmp_path, monkeypatch, erro, trecho):
    from toxigarga_core.history.erros import ErroPermanente

    monkeypatch.setattr(p, "servidor_equipe", SERVIDOR)

    def falha(*_):
        raise ErroPermanente(erro)

    with pytest.raises(p.ErroPareamento) as e:
        p.parear(CODIGO, "1234567", "Ana", cofre(tmp_path), validar=falha)
    msg = str(e.value)
    assert trecho in msg and "ErroPermanente" not in msg and CODIGO not in msg and CHAVE not in msg


def test_string_colada_com_quebra_de_linha_e_url_com_barra_vale():
    s = p.montar_string(URL + "/", CHAVE, CODIGO)
    assert p.resolver_entrada("  " + s + chr(13) + chr(10), servidor=lambda: None)[2] == CODIGO


def test_servidor_do_build_de_producao_e_usado_por_ultimo(monkeypatch, tmp_path):
    from toxigarga_core.cofre import servidor_equipe as se
    monkeypatch.setattr(se, "_BUILD", ("https://prod.supabase.co/", "a.b.c"))
    assert se.servidor_equipe(pasta=str(tmp_path), ambiente={}) == ("https://prod.supabase.co", "a.b.c")
    # env e arquivo local vencem o build
    assert se.servidor_equipe(pasta=str(tmp_path), ambiente={"TOXI_EQUIPE_URL": "https://t.supabase.co", "TOXI_EQUIPE_CHAVE": "x.y.z"}) == ("https://t.supabase.co", "x.y.z")
