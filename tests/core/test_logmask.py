"""Segredos sintéticos: montados em pedaços para não parecerem chaves reais."""
import io
import logging

from toxigarga_core.seguranca import instalar_mascara, mascarar

JWT = "eyJ" + "a" * 20 + "." + "b" * 20 + "." + "c" * 20
GKEY = "AIza" + "x" * 30


def test_mascara_padroes():
    for entrada in (f"token {JWT}", f"chave {GKEY}", "Authorization: Bearer abcdefgh12345678",
                    "GET /rest?apikey=abc12345XYZ&x=1", '{"password": "minhasenha1"}',
                    "senha=123456", "Cookie: sessionid=abcdef; a=b"):
        saida = mascarar(entrada)
        assert "***" in saida
        for sensivel in (JWT, GKEY, "abcdefgh12345678", "abc12345XYZ", "minhasenha1", "123456", "sessionid=abcdef"):
            assert sensivel not in saida


def test_texto_comum_intacto():
    assert mascarar("Jogador 123456 punido por toxicidade") == "Jogador 123456 punido por toxicidade"


def test_handler_mascara_args_e_traceback():
    buf = io.StringIO()
    h = logging.StreamHandler(buf)
    log = logging.getLogger("teste.logmask")
    log.handlers = [h]
    log.propagate = False
    instalar_mascara(log)
    instalar_mascara(log)
    assert len(h.filters) == 1
    msg_erro = "falhou com apikey=" + GKEY[:12] + "z" * 8  # fora da linha do raise (o traceback imprime o código)
    try:
        raise RuntimeError(msg_erro)
    except RuntimeError:
        log.exception("erro %s", f"Bearer {JWT}")
    saida = buf.getvalue()
    assert JWT not in saida and "zzzzzzzz" not in saida and "***" in saida


def test_caminho_do_usuario_vira_til(monkeypatch):
    import os
    casa = os.path.expanduser("~")
    saida = mascarar(f'File "{casa}\\app\\x.py", line 3 e {casa.replace(chr(92), "/")}/y')
    assert casa not in saida and "~" in saida
