import pytest

from app_unico.contrato import ErroDeRota
from app_unico.secoes.atualizacao import api

LINK = "https://github.com/celsowilliam/Toxi-Cleaner/releases/download/2.0/ToxiUnico.zip"


def test_avaliar_so_aceita_versao_maior_com_link_do_repositorio():
    ok = {"versao": "2.0", "url_exe": LINK, "novidades": ["a"]}
    assert api.avaliar(ok, "1.9") == ("2.0", LINK, ["a"])
    assert api.avaliar(ok, "2.0") is None and api.avaliar(ok, "2.1") is None
    assert api.avaliar({**ok, "url_exe": "https://outro.site/x.zip"}, "1.9") is None
    assert api.avaliar({**ok, "url_exe": LINK.replace("2.0/", "../")}, "1.9") is None
    assert api.avaliar({"versao": "2.0"}, "1.9") is None and api.avaliar("lixo", "1.9") is None


def test_verificar_sem_internet_fica_em_silencio(monkeypatch):
    monkeypatch.setattr(api, "_buscar", lambda: (_ for _ in ()).throw(OSError("sem rede")))
    assert api.verificar({}) == {"nova": False, "atual": api.config.VERSAO_APP}


def test_verificar_acha_versao_nova_e_so_entao_abre_o_link(monkeypatch):
    abertos = []
    monkeypatch.setattr(api.webbrowser, "open", abertos.append)
    monkeypatch.setattr(api, "_buscar", lambda: {"versao": "99.0", "url_exe": LINK, "novidades": []})
    with pytest.raises(ErroDeRota):
        api._ultimo["link"] = ""; api.abrir_download({})              # nada achado ainda: não abre nada
    assert api.verificar({})["nova"] is True
    assert api.abrir_download({}) == {"aberto": True} and abertos == [LINK]


def test_rotas_recusam_parametros():
    with pytest.raises(ErroDeRota):
        api.verificar({"link": "https://x"})
    with pytest.raises(ErroDeRota):
        api.abrir_download({"link": "https://x"})
