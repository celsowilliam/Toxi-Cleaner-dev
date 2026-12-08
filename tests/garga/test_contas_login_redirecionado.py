"""08/12, teste real: EMAC sem sessão cai no login da Steam, cuja URL não tem o alvo. Tem de virar "login"."""
import pytest

from modulos.garga import core
from modulos.garga.painel_smurf import contas


class Pagina:
    def __init__(self, url):
        self.url = url

    def goto(self, url, **_):
        pass

    def wait_for_timeout(self, _):
        pass


@pytest.mark.parametrize("url,login,esperado", [
    ("https://steamcommunity.com/openid/login", True, "login"),
    ("https://ac.gcsys.ws/panel/user/999", False, "pagina_de_outro_alvo"),
])
def test_fora_do_alvo(monkeypatch, url, login, esperado):
    monkeypatch.setattr(contas, "ESPERA_URL_ALVO_PASSOS", 1)
    monkeypatch.setattr(core, "_estado_sync", lambda p: ("", "", ""))
    monkeypatch.setattr(core, "_precisa_login", lambda titulo, u, texto: login)
    with pytest.raises(contas.Falha) as e:
        contas._abrir(Pagina(url), "https://ac.gcsys.ws/panel/user/123", "123")
    assert str(e.value) == esperado
