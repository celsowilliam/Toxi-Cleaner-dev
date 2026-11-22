"""Regra E (logs): E1 nada de dado de jogador/segredo, E2 exceção só com o tipo."""
import logging

import pytest

from app_unico import logs

STEAM = "76561198000000001"
EMAIL = "fulano@exemplo.test"
IP = "203.0.113.7"
UUID = "123e4567-e89b-12d3-a456-426614174000"
LONGO_FALSO = "AbCdEfGhIjKlMnOpQrStUvWxYz0123456789_-AbCd"


@pytest.fixture
def arquivo_de_log(tmp_path):
    pasta = tmp_path / "logs"
    log = logs.configurar(str(pasta))
    yield pasta / "app_unico.log"
    logs.desinstalar()


def _ler(caminho):
    for h in logging.getLogger("app_unico").handlers:
        h.flush()
    return caminho.read_text(encoding="utf-8") if caminho.exists() else ""


# ------------------------------------------------------------------------------- o verificador (H2/E1)
@pytest.mark.parametrize("texto, tipo", [(f"jogador {STEAM}", "steam64"), (f"x {EMAIL}", "email"), (f"de {IP}", "ip"),
                                         (f"id {UUID}", "uuid"), (f"auth {LONGO_FALSO}", "token")])
def test_e1_o_verificador_acha_cada_tipo(texto, tipo):
    assert tipo in logs.achar_dado_proibido(texto)


def test_e1_o_verificador_deixa_passar_o_que_pode():
    assert logs.achar_dado_proibido("POST /api/smurf/pares -> 200 caso 186184 (RuntimeError) em 127.0.0.1") == []


# ------------------------------------------------------------------------------- o filtro apaga o que escapar
def test_e1_filtro_apaga_steam_email_ip_uuid_e_token(arquivo_de_log):
    log = logging.getLogger("app_unico.teste")
    log.info("vai %s %s %s %s Authorization: Bearer %s token=%s", STEAM, EMAIL, IP, UUID, LONGO_FALSO, LONGO_FALSO)
    log.warning(f"fstring {STEAM} {EMAIL} {IP} {UUID} {LONGO_FALSO}")
    texto = _ler(arquivo_de_log)
    assert texto and logs.achar_dado_proibido(texto) == []
    for segredo in (STEAM, EMAIL, IP, UUID, LONGO_FALSO):
        assert segredo not in texto


def test_e2_excecao_com_pagina_falsa_vai_so_com_o_tipo(arquivo_de_log):
    log = logging.getLogger("app_unico.teste")
    try:
        raise RuntimeError(f"<html>Steam {STEAM} nick Fulano {EMAIL}</html>")
    except RuntimeError:
        log.exception("falhou")
    texto = _ler(arquivo_de_log)
    assert "RuntimeError" in texto and "Fulano" not in texto and logs.achar_dado_proibido(texto) == []
    assert "Traceback" not in texto


# ------------------------------------------------------------------------------- o servidor de ponta a ponta
def test_e1_servidor_nao_loga_caminho_query_corpo_nem_token(arquivo_de_log, app, pedir, sessao, tokens, indice, pasta_arquivos):
    f = pasta_arquivos / "a.mp3"
    f.write_bytes(b"x")
    id_ = indice.registrar(str(f), "caso-1", "audio/mpeg")
    tok_arq, _ = tokens.emitir_arquivo("caso-1")
    pedir("POST", "/api/teste/eco", {"x": STEAM, "email": EMAIL}, token=sessao)
    pedir("POST", "/api/teste/quebra", {"jogador": STEAM}, token=sessao)            # a rota quebra com Steam e e-mail na mensagem
    pedir("POST", "/api/teste/eco", {}, token="inventado" + LONGO_FALSO)
    pedir("POST", "/api/sessao", {"chave": LONGO_FALSO})
    pedir("GET", f"/arquivo/{id_}?t={tok_arq}&jogador={STEAM}")
    pedir("GET", f"/%2e%2e/{STEAM}/{EMAIL}")
    pedir("POST", f"/api/{STEAM}/{EMAIL}", {}, token=sessao)
    texto = _ler(arquivo_de_log)
    assert texto, "o servidor não escreveu nada no log"
    assert logs.achar_dado_proibido(texto) == []
    for proibido in (STEAM, EMAIL, tok_arq, sessao, id_, "inventado", "jogador="):
        assert proibido not in texto
    assert "RuntimeError" in texto                         # o tipo da exceção sim (E2)
    assert "/api/teste/eco" in texto and "-> 200" in texto and "-> 401" in texto


# ------------------------------------------------------------------------------- loggers dos módulos que as seções importam
def test_e1_loggers_de_modulos_e_do_core_tambem_passam_pelo_filtro(arquivo_de_log):
    logging.getLogger("modulos.garga.painel_smurf.coletor").warning("leu %s de %s em %s", STEAM, EMAIL, IP)
    logging.getLogger("modulos.toxi.leitor_nick").error(f"token={LONGO_FALSO} nick Fulano {UUID}")
    logging.getLogger("toxigarga_core.history.equipe").info("Authorization: Bearer %s", LONGO_FALSO)
    try:
        raise ValueError(f"página com {STEAM}")
    except ValueError:
        logging.getLogger("toxigarga_core.cofre").exception("falhou")
    texto = _ler(arquivo_de_log)
    assert "modulos.garga.painel_smurf.coletor" in texto and "toxigarga_core.cofre" in texto     # chegaram ao arquivo
    assert logs.achar_dado_proibido(texto) == []
    for segredo in (STEAM, EMAIL, IP, UUID, LONGO_FALSO):
        assert segredo not in texto
    assert "ValueError" in texto and "Traceback" not in texto


def test_e1_handler_do_root_tambem_ganha_o_filtro(tmp_path):
    import io
    saida = io.StringIO()
    h = logging.StreamHandler(saida)
    raiz = logging.getLogger()
    raiz.addHandler(h)
    nivel = raiz.level
    raiz.setLevel(logging.INFO)
    try:
        logs.configurar(str(tmp_path / "l"))
        logging.getLogger("biblioteca.qualquer").info("vazou %s %s", STEAM, EMAIL)
        h.flush()
        assert STEAM not in saida.getvalue() and EMAIL not in saida.getvalue() and "vazou" in saida.getvalue()
    finally:
        raiz.removeHandler(h)
        raiz.setLevel(nivel)
        logs.desinstalar()


def test_e1_configurar_duas_vezes_nao_duplica_handler_nem_filtro(tmp_path):
    try:
        logs.configurar(str(tmp_path / "l"))
        logs.configurar(str(tmp_path / "l"))
        for nome in logs.NAMESPACES:
            hs = [h for h in logging.getLogger(nome).handlers if hasattr(h, "baseFilename")]
            assert len(hs) == 1 and len([f for f in hs[0].filters if isinstance(f, logs.FiltroApp)]) == 1
    finally:
        logs.desinstalar()


def test_e1_desinstalar_deixa_os_loggers_como_estavam(tmp_path):
    logs.configurar(str(tmp_path / "l"))
    logs.desinstalar()
    for nome in logs.NAMESPACES:
        assert not [h for h in logging.getLogger(nome).handlers if hasattr(h, "baseFilename")]
