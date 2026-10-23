"""Isolamento global: nenhum teste lê o cofre DPAPI nem o servidor da equipe do PC de quem roda a suíte."""
import pytest


@pytest.fixture(autouse=True)
def _cofre_e_servidor_isolados(tmp_path_factory, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path_factory.mktemp("localappdata")))
    monkeypatch.delenv("TOXI_EQUIPE_URL", raising=False)
    monkeypatch.delenv("TOXI_EQUIPE_CHAVE", raising=False)
    from toxigarga_core.cofre import servidor_equipe as se

    monkeypatch.setattr(se, "_pasta_dados", lambda: str(tmp_path_factory.mktemp("dados")))
