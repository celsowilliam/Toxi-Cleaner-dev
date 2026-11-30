import pytest


@pytest.fixture(autouse=True)
def _dono_como_na_volta_de_emergencia(monkeypatch):
    """Estes testes cobrem o programa antigo AGINDO. O padrão (ações do app novo) tem teste próprio."""
    from toxigarga_core.acoes import registro
    monkeypatch.setattr(registro, "DO_APP_POR_PADRAO", frozenset())
