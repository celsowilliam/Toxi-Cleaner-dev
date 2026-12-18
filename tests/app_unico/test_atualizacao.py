"""Atualização do app (release inventado, sem internet)."""
import pytest

from app_unico.contrato import ErroDeRota
from app_unico.secoes.atualizacao import api

SHA = "sha256:" + "a" * 64


def _release(n, **troca):
    link = f"{api.PREFIXO}unico-pre-10-12-{n}/ToxiUnico-v{n}.zip"
    return {"tag_name": f"unico-pre-10-12-{n}", "draft": False,
            "assets": [{"browser_download_url": link, "digest": SHA, "size": 10, **troca}]}


def test_avaliar_pega_o_maior_build_valido():
    assert api.avaliar([_release(13), _release(14), _release(11)], 12)["build"] == 14
    assert api.avaliar([_release(12), _release(11)], 12) is None
    assert api.avaliar([_release(13, digest="")], 12) is None                  # sem sha256 não instala
    assert api.avaliar([_release(13, browser_download_url="https://outro/x.zip")], 12) is None
    assert api.avaliar([{**_release(13), "draft": True}], 12) is None
    assert api.avaliar("lixo", 12) is None


def test_pelo_codigo_so_abre_o_link(monkeypatch):
    abertos = []
    monkeypatch.setattr(api.webbrowser, "open", abertos.append)
    monkeypatch.setattr(api, "_buscar", lambda: [_release(99)])
    api._ultimo.clear()
    with pytest.raises(ErroDeRota):
        api.atualizar({})
    assert api.verificar({}) == {"nova": True, "versao": "99", "automatico": False}
    assert api.atualizar({}) == {"automatico": False} and abertos == [api._ultimo["link"]]


def test_robo_trabalhando_nao_deixa_atualizar(monkeypatch):
    monkeypatch.setattr(api, "_automatico", lambda: True)
    monkeypatch.setattr(api, "_ocupado", lambda: True)
    monkeypatch.setattr(api, "_buscar", lambda: [_release(99)])
    api.verificar({})
    with pytest.raises(ErroDeRota) as e:
        api.atualizar({})
    assert e.value.codigo == "ja_rodando"


def test_arquivo_que_nao_confere_nao_instala(monkeypatch):
    chamados = []
    monkeypatch.setattr(api, "_baixar", lambda a, d: (_ for _ in ()).throw(ValueError("arquivo_nao_confere")))
    monkeypatch.setattr(api.subprocess, "Popen", lambda *a, **k: chamados.append(a))
    api._instalar({"build": 99})
    assert api._andamento["erro"] == "arquivo_nao_confere" and not chamados


def test_roteiro_preserva_as_configuracoes():
    s = api.roteiro(123, r"C:\t\novo", r"C:\app")
    assert "/XF config.json equipe_servidor.json" in s and "/MIR" not in s and "/PURGE" not in s


def test_rotas_recusam_parametros():
    for rota in (api.verificar, api.atualizar, api.andamento):
        with pytest.raises(ErroDeRota):
            rota({"link": "https://x"})
