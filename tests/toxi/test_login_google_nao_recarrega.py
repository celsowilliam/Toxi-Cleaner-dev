"""Regressão: o robô não pode navegar a janela enquanto o staff faz login no Google.

Bug: na tela "verifique no celular" não há campo de senha, e o laço de _aguardar_login chamava esta_logado
(driver.get da GC) a cada ~8 s, derrubando o login e voltando ao e-mail."""
import threading
from types import SimpleNamespace

import pytest

from modulos.toxi.bot import scraper
from modulos.toxi import toxi_flet

PENDENTES = "https://cx.gamersclub.com.br/admin/toxicidade/pendente"


@pytest.mark.parametrize("url", [
    "https://accounts.google.com/v3/signin/challenge/dp?x=1",   # aprovar no celular
    "https://accounts.google.com/signin/v2/identifier",
    "https://steamcommunity.com/openid/login",
    "https://cx.gamersclub.com.br/login",
    "https://cx.gamersclub.com.br/auth/callback",
])
def test_tela_de_login_nao_e_recarregada(url):
    assert scraper.login_em_andamento(url, PENDENTES) is True


@pytest.mark.parametrize("url", [
    "about:blank",
    "",
    None,
    "https://cx.gamersclub.com.br/admin/toxicidade/pendente",
    "https://cx.gamersclub.com.br/admin/",
])
def test_fora_do_login_pode_conferir_a_sessao(url):
    assert scraper.login_em_andamento(url, PENDENTES) is False


class _Driver:
    """Janela no Google (sem campo de senha) e depois de volta na GC, já logada."""
    def __init__(self):
        self.current_url = "https://accounts.google.com/v3/signin/challenge/dp"
        self.gets = []
        self.leituras = 0

    def find_elements(self, *_):
        return []   # sem campo de senha: tela do celular

    def get(self, url):
        self.gets.append(url)


def test_aguardar_login_nao_navega_na_tela_do_celular(monkeypatch):
    drv = _Driver()
    robo = toxi_flet.BotWorker.__new__(toxi_flet.BotWorker)
    robo.headless = False
    robo.config = {"url_pendentes": PENDENTES}
    robo._parar = threading.Event()
    robo.fila = SimpleNamespace(put=lambda *_: None)
    robo.log = lambda *_: None

    passos = {"n": 0}
    def dormir(_):
        passos["n"] += 1
        if passos["n"] == 4:           # depois de 3 voltas na tela do celular, o staff aprova e volta à GC
            drv.current_url = PENDENTES
    monkeypatch.setattr(toxi_flet.time, "sleep", dormir)
    chamadas = []
    monkeypatch.setattr(scraper, "esta_logado", lambda d, c, timeout=6: chamadas.append(d.current_url) or True)

    out = robo._aguardar_login(drv, None, scraper)
    assert out is drv
    assert drv.gets == []                                   # nunca navegou
    assert chamadas == [PENDENTES]                           # só conferiu a sessão depois de voltar à GC
