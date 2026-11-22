"""Regra B (rota de arquivos): B1 sem caminho na URL, B2 tipos permitidos, B3 Range e token preso ao caso."""
import os
import subprocess

import pytest

from app_unico.arquivos import ArquivoRecusado, intervalo


@pytest.fixture
def audio(pasta_arquivos):
    p = pasta_arquivos / "trecho.mp3"
    p.write_bytes(bytes(range(256)) * 40)            # 10240 bytes
    return p


def _pegar(pedir, id_, token, **kw):
    return pedir("GET", f"/arquivo/{id_}?t={token}", **kw)


# ---------------------------------------------------------------------------------------------- B1
def test_b1_serve_pelo_id_opaco(indice, audio, tokens, pedir):
    id_ = indice.registrar(str(audio), "caso-1", "audio/mpeg")
    assert "trecho" not in id_ and "/" not in id_
    tok, _ = tokens.emitir_arquivo("caso-1")
    r = _pegar(pedir, id_, tok)
    assert r.status == 200 and len(r.corpo) == 10240 and r.cab["content-type"] == "audio/mpeg"


def test_b1_caminho_na_url_nunca_funciona(indice, audio, tokens, pedir, pasta_arquivos):
    indice.registrar(str(audio), "caso-1", "audio/mpeg")
    tok, _ = tokens.emitir_arquivo("caso-1")
    for ruim in ("trecho.mp3", "..%2f..%2fwindows%2fwin.ini", "%2e%2e/%2e%2e/x", "C%3A%5Cwindows%5Cwin.ini",
                 str(audio).replace("\\", "/"), "", "../x", "a/b", "id-que-nao-existe-1234"):
        assert _pegar(pedir, ruim, tok).status == 404, ruim


def test_b1_nao_existe_listagem(pedir, tokens):
    tok, _ = tokens.emitir_arquivo("caso-1")
    for caminho in ("/arquivo/", "/arquivo", f"/arquivo/?t={tok}"):
        assert pedir("GET", caminho).status in (404,)


def test_b1_id_inexistente_404(pedir, tokens):
    tok, _ = tokens.emitir_arquivo("caso-1")
    assert _pegar(pedir, "nao_existe_nenhum_1234", tok).status == 404


def test_b1_arquivo_fora_da_pasta_e_recusado(indice, tmp_path):
    fora = tmp_path / "segredo.mp3"
    fora.write_bytes(b"x")
    with pytest.raises(ArquivoRecusado):
        indice.registrar(str(fora), "caso-1", "audio/mpeg")
    with pytest.raises(ArquivoRecusado):
        indice.registrar(str(fora.parent / "arquivos" / ".." / "segredo.mp3"), "caso-1", "audio/mpeg")


def test_b1_link_simbolico_ou_juncao_e_recusado(indice, pasta_arquivos, tmp_path):
    alvo = tmp_path / "fora"
    alvo.mkdir()
    (alvo / "x.mp3").write_bytes(b"x")
    # junção de diretório (não pede privilégio no Windows): arquivos/atalho -> fora
    r = subprocess.run(["cmd", "/c", "mklink", "/J", str(pasta_arquivos / "atalho"), str(alvo)], capture_output=True, text=True)
    if r.returncode != 0:
        pytest.skip("não deu para criar a junção neste ambiente")
    with pytest.raises(ArquivoRecusado):
        indice.registrar(str(pasta_arquivos / "atalho" / "x.mp3"), "caso-1", "audio/mpeg")


def test_b1_arquivo_trocado_por_link_depois_de_registrado_nao_e_servido(indice, pasta_arquivos, tmp_path, tokens, pedir):
    real = pasta_arquivos / "ok.mp3"
    real.write_bytes(b"ok")
    id_ = indice.registrar(str(real), "caso-1", "audio/mpeg")
    segredo = tmp_path / "segredo.txt"
    segredo.write_bytes(b"SEGREDO")
    real.unlink()
    try:
        os.symlink(str(segredo), str(real))
    except (OSError, NotImplementedError):
        pytest.skip("sem permissão para criar link simbólico")
    tok, _ = tokens.emitir_arquivo("caso-1")
    r = _pegar(pedir, id_, tok)
    assert r.status == 404 and b"SEGREDO" not in r.corpo


# ---------------------------------------------------------------------------------------------- B2
def test_b2_html_renomeado_para_mp3_sai_como_audio_sem_executar(indice, pasta_arquivos, tokens, pedir):
    f = pasta_arquivos / "falso.mp3"
    f.write_bytes(b"<html><script>alert(1)</script></html>")
    id_ = indice.registrar(str(f), "caso-1", "audio/mpeg")
    tok, _ = tokens.emitir_arquivo("caso-1")
    r = _pegar(pedir, id_, tok)
    assert r.status == 200 and r.cab["content-type"] == "audio/mpeg"
    assert r.cab["x-content-type-options"] == "nosniff"
    assert "sandbox" in r.cab["content-security-policy"] and "default-src 'none'" in r.cab["content-security-policy"]


def test_b2_tipo_e_decidido_por_quem_registra_nunca_pelo_nome(indice, pasta_arquivos, tokens, pedir):
    f = pasta_arquivos / "pagina.html"
    f.write_bytes(b"<h1>oi</h1>")
    id_ = indice.registrar(str(f), "caso-1")                      # padrão: octet-stream
    tok, _ = tokens.emitir_arquivo("caso-1")
    r = _pegar(pedir, id_, tok)
    assert r.cab["content-type"] == "application/octet-stream" and r.cab["content-disposition"] == "attachment"


@pytest.mark.parametrize("mime", ["text/html", "image/svg+xml", "text/javascript", "application/javascript", "application/xhtml+xml", ""])
def test_b2_tipos_executaveis_nao_sao_registraveis(indice, audio, mime):
    with pytest.raises(ArquivoRecusado):
        indice.registrar(str(audio), "caso-1", mime)


def test_b2_attachment_fora_de_audio_e_nenhum_attachment_em_audio(indice, pasta_arquivos, audio, tokens, pedir):
    video = pasta_arquivos / "demo.mp4"
    video.write_bytes(b"0" * 100)
    tok, _ = tokens.emitir_arquivo("caso-1")
    a = _pegar(pedir, indice.registrar(str(audio), "caso-1", "audio/mpeg"), tok)
    v = _pegar(pedir, indice.registrar(str(video), "caso-1", "video/mp4"), tok)
    assert "content-disposition" not in a.cab and v.cab["content-disposition"] == "attachment"


# ---------------------------------------------------------------------------------------------- B3
def test_b3_range_devolve_206_com_o_pedaco(indice, audio, tokens, pedir):
    id_ = indice.registrar(str(audio), "caso-1", "audio/mpeg")
    tok, _ = tokens.emitir_arquivo("caso-1")
    r = _pegar(pedir, id_, tok, cabecalhos={"Range": "bytes=10-19"})
    assert r.status == 206 and r.corpo == bytes(range(10, 20)) and r.cab["content-range"] == "bytes 10-19/10240"
    r = _pegar(pedir, id_, tok, cabecalhos={"Range": "bytes=-5"})
    assert r.status == 206 and len(r.corpo) == 5 and r.cab["content-range"].endswith("/10240")
    r = _pegar(pedir, id_, tok, cabecalhos={"Range": "bytes=10235-"})
    assert r.status == 206 and len(r.corpo) == 5
    assert _pegar(pedir, id_, tok, cabecalhos={"Range": "bytes=99999-"}).status == 416
    assert _pegar(pedir, id_, tok, cabecalhos={"Range": "bytes=1-2,5-6"}).status == 416
    assert _pegar(pedir, id_, tok, cabecalhos={"Range": "lixo"}).status == 416
    assert _pegar(pedir, id_, tok).cab["accept-ranges"] == "bytes"


def test_b3_intervalo_unitario():
    assert intervalo("bytes=0-0", 10) == (0, 0)
    assert intervalo("bytes=5-100", 10) == (5, 9)
    assert intervalo("bytes=-3", 10) == (7, 9)
    assert intervalo("bytes=9-5", 10) is None and intervalo("bytes=-0", 10) is None


def test_b3_token_de_outro_caso_403(indice, audio, tokens, pedir):
    id_ = indice.registrar(str(audio), "caso-1", "audio/mpeg")
    tok_outro, _ = tokens.emitir_arquivo("caso-2")
    assert _pegar(pedir, id_, tok_outro).status == 403


def test_b3_token_arquivo_vence_em_10_min_e_so_o_escopo_certo_vale(indice, audio, tokens, pedir, relogio, sessao):
    id_ = indice.registrar(str(audio), "caso-1", "audio/mpeg")
    tok, _ = tokens.emitir_arquivo("caso-1")
    assert _pegar(pedir, id_, tok).status == 200
    assert _pegar(pedir, id_, sessao).status == 403                 # `ler` não abre arquivo
    assert _pegar(pedir, id_, "inventado").status == 401
    assert pedir("GET", f"/arquivo/{id_}").status == 401
    relogio.avancar(601)
    assert _pegar(pedir, id_, tok).status == 401


def test_b3_arquivo_exige_host_exato(indice, audio, tokens, pedir):
    id_ = indice.registrar(str(audio), "caso-1", "audio/mpeg")
    tok, _ = tokens.emitir_arquivo("caso-1")
    assert _pegar(pedir, id_, tok, host="evil.test").status == 421
