"""Falha ao abrir o navegador vira erro claro (não "'NoneType'.get"), o log guarda o traceback inteiro e
as Configurações abrem as pastas de logs do Toxi e do Garga. Sem navegador, sem Explorer, sem rede."""
import os
import queue

import flet as ft
import pytest

from modulos.toxi import caminhos, visoes
from modulos.toxi.bot import browser
from modulos.toxi.bot.runlog import linha_do_evento
from modulos.toxi.toxi_flet import BotWorker
from tests.toxi.test_analisar_ui import _achar, toxi  # noqa: F401  (fixture)

TB = ("❌ ERRO CRÍTICO DETALHADO NO BOT:\nTraceback (most recent call last):\n"
      '  File "toxi_flet.py", line 10, in run\n    driver.get(x)\nAttributeError: \'NoneType\' object has no attribute \'get\'\n')


def test_erro_critico_grava_o_traceback_inteiro_e_outros_logs_continuam_curtos():
    linha = linha_do_evento(("log", TB))
    assert "Traceback (most recent call last)" in linha and 'line 10, in run' in linha and "driver.get(x)" in linha
    assert linha.count("\n") >= 3
    assert "\n" not in linha_do_evento(("log", "linha 1\nlinha 2"))


@pytest.mark.parametrize("modo", ["limpar", "analisar"])
def test_navegador_que_nao_abre_vira_erro_claro_com_o_motivo(monkeypatch, tmp_path, modo):
    monkeypatch.setattr(browser, "abrir_navegador", lambda *a, **k: None)
    monkeypatch.setattr(browser, "ULTIMO_ERRO", "Traceback (most recent call last):\nSessionNotCreatedException: perfil em uso")
    fila = queue.Queue()
    w = BotWorker({"arquivo_log_csv": str(tmp_path / "logs" / "p.csv")}, "Celso", "Celso", "13/10/2026", "edge",
                  True, 0, fila, modo=modo)
    w.run()
    itens = [fila.get_nowait() for _ in range(fila.qsize())]
    textos = [i[1] for i in itens if i[0] == "log"]
    assert any("não foi possível abrir o navegador" in t and "perfil em uso" in t for t in textos)
    assert not any("NoneType" in t for t in textos)
    assert itens[-1] == ("fim", 0, 0, "erro")
    assert any(i[0] == "notificar" for i in itens)
    log = open(w._runlog.caminho, encoding="utf-8").read()
    assert "SessionNotCreatedException" in log           # o motivo completo chegou ao arquivo


def test_abrir_navegador_guarda_o_motivo_da_falha(monkeypatch, tmp_path):
    monkeypatch.setattr(browser.webdriver, "Edge", lambda **k: (_ for _ in ()).throw(RuntimeError("edge travado")))
    monkeypatch.setattr(browser, "_limpar_processos_trava", lambda *a: None)
    monkeypatch.setattr(browser, "_profile_path", lambda c: str(tmp_path))
    assert browser.abrir_navegador("edge", {}) is None
    assert "edge travado" in browser.ULTIMO_ERRO and "Traceback" in browser.ULTIMO_ERRO


def test_abrir_pasta_nunca_levanta(tmp_path, monkeypatch):
    aberta = []
    monkeypatch.setattr(os, "startfile", lambda p: aberta.append(p), raising=False)
    nova = tmp_path / "logs"
    assert caminhos.abrir_pasta(str(nova)) == (True, str(nova)) and aberta == [str(nova)] and nova.is_dir()
    monkeypatch.setattr(os, "startfile", lambda p: (_ for _ in ()).throw(OSError("x")), raising=False)
    ok, texto = caminhos.abrir_pasta(str(nova))
    assert ok is False and "OSError" in texto


def test_configuracoes_abrem_a_pasta_dos_logs_do_toxi_e_do_garga(toxi, monkeypatch):  # noqa: F811
    from modulos.garga import core
    abertas = []
    monkeypatch.setattr(caminhos, "abrir_pasta", lambda p: (abertas.append(p) or True, p))
    botoes = [b for b in _achar(toxi.pagina_config, ft.OutlinedButton) if b.text == "Abrir pasta"]
    assert len(botoes) == 2
    for b in botoes:
        b.on_click(None)
    assert abertas[0] == BotWorker._pasta_logs({}) and abertas[1] == os.path.dirname(core.LOG_PATH)


def test_log_de_execucao_mascara_segredos_inclusive_no_traceback(tmp_path):
    from modulos.toxi.bot.runlog import LogExecucao
    log = LogExecucao(str(tmp_path))
    log.abrir()
    log.evento(("log", TB + "RuntimeError: falhou com token=abcdef123456 e Authorization: Bearer ZZZZZZZZZZZZ\n"))
    texto = open(log.caminho, encoding="utf-8").read()
    assert "abcdef123456" not in texto and "ZZZZZZZZZZZZ" not in texto and "***" in texto
    assert "driver.get(x)" in texto   # o resto do traceback segue legível
