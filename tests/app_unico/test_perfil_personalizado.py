"""/player/ID vira /player/apelido: o alvo só é aceito se o próprio perfil mostrar o mesmo ID."""
from modulos.garga import core


class _Pagina:
    def __init__(self, url, textos):
        self.url, self._textos = url, textos

    def locator(self, seletor):
        assert seletor == ".gc-profile-user-id"
        textos = self._textos
        return type("L", (), {"all_inner_texts": lambda s: textos})()


URL = core.GC_BASE + "/player/apelido"


def test_aceita_o_id_escrito_no_perfil():
    assert core._id_do_perfil_aberto(_Pagina(URL, ["CS GCID: 2487615"])) == "2487615"


def test_na_duvida_nao_identifica():
    for textos in ([], ["CS GCID: 1", "CS GCID: 2"], ["GCID: abc"]):
        assert core._id_do_perfil_aberto(_Pagina(URL, textos)) is None
    assert core._id_do_perfil_aberto(_Pagina("https://exemplo.com/player/x", ["CS GCID: 1"])) is None
    assert core._id_do_perfil_aberto(_Pagina(core.GC_BASE + "/outra/x", ["CS GCID: 1"])) is None
