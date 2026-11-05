"""Aviso de versão nova: só com versão maior e link de release do próprio repositório; falha em silêncio."""
from types import SimpleNamespace

import pytest

from app import aviso_versao as av

LINK = av.PREFIXO_DOWNLOAD + "1.8/gc_toxicidade_bot.exe"


@pytest.mark.parametrize("dados, esperado", [
    ({"versao": "1.8", "url_exe": LINK}, ("1.8", LINK)),
    ({"versao": "1.10", "url_exe": LINK}, ("1.10", LINK)),
    ({"versao": "1.7", "url_exe": LINK}, None),
    ({"versao": "1.5", "url_exe": LINK}, None),
    ({"versao": "1.8", "url_exe": "https://malicioso.example/x.exe"}, None),
    ({"versao": "1.8", "url_exe": "https://github.com/outro/repo/releases/download/1.8/x.exe"}, None),
    ({"versao": "abc", "url_exe": LINK}, None),
    ({"versao": "1.8", "url_exe": av.PREFIXO_DOWNLOAD + "../../../../outro/repo/releases/download/9/x.exe"}, None),
    ({"versao": "1.8", "url_exe": av.PREFIXO_DOWNLOAD + "../x.exe"}, None),
    ({"versao": "1.8", "url_exe": LINK + "?x=1"}, None),
    ({"versao": "1.8", "url_exe": LINK + "#a"}, None),
    ({"versao": "1.8"}, None),
    ([], None),
])
def test_versao_nova(dados, esperado):
    assert av.versao_nova(dados, "1.7") == esperado


def _rodar(monkeypatch, resposta):
    import requests
    avisos = []
    monkeypatch.setattr(requests, "get", resposta)

    class ThreadDireta:
        def __init__(self, target, **_): self.target = target
        def start(self): self.target()

    monkeypatch.setattr(av.threading, "Thread", ThreadDireta)
    av.verificar("1.7", lambda v, l: avisos.append((v, l)))
    return avisos


def test_avisa_quando_ha_versao_nova(monkeypatch):
    r = SimpleNamespace(status_code=200, json=lambda: {"versao": "1.8", "url_exe": LINK})
    assert _rodar(monkeypatch, lambda *a, **k: r) == [("1.8", LINK)]


def test_sem_internet_fica_em_silencio(monkeypatch):
    def falha(*a, **k):
        raise OSError("sem rede")

    assert _rodar(monkeypatch, falha) == []


def test_resposta_de_erro_fica_em_silencio(monkeypatch):
    r = SimpleNamespace(status_code=404, json=lambda: {"versao": "9", "url_exe": LINK})
    assert _rodar(monkeypatch, lambda *a, **k: r) == []
