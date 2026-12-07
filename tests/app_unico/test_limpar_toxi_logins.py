"""Configurações > Logins: o app só diz o que sabe do login do Google; consultar não abre nada."""
import pytest

from app_unico.contrato import ErroDeRota
from app_unico.secoes.limpar_toxi import api


class _Job:
    def __init__(self, sem_login):
        self.sem_login = sem_login

    def estado(self):
        return {"drive_sem_login": self.sem_login}


@pytest.fixture(autouse=True)
def limpo(monkeypatch):
    monkeypatch.setattr(api, "_estado", {"fabrica": None, "registro": None, "job": None, "pedidos": {}})
    monkeypatch.setattr(api, "_abrir_login_do_drive", lambda: pytest.fail("consultar não pode abrir janela"))


def test_sem_nada_ainda_nao_conferido():
    assert api.logins({}) == {"drive": "nao_conferido"}


def test_limpeza_sem_login_e_depois_de_entrar():
    job = _Job(True)
    api._estado["job"] = job
    assert api.logins({}) == {"drive": "sem_login"}
    api._estado.update(drive_logado=job, drive_entrou=True)
    assert api.logins({}) == {"drive": "entrou"}


def test_campo_extra_recusado():
    with pytest.raises(ErroDeRota):
        api.logins({"x": 1})
