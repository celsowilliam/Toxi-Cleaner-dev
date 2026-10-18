"""Testes do Toxi nunca abrem navegador: a leitura real da página do membro fica desligada por padrão."""
import pytest


@pytest.fixture(autouse=True)
def _sem_leitura_real_do_membro(monkeypatch):
    from modulos.toxi import leitor_membro

    def _desligada(jid):
        raise leitor_membro.LeituraIndisponivel("leitura desligada nos testes")

    monkeypatch.setattr(leitor_membro, "buscar_real", leitor_membro.buscar, raising=False)   # para o teste do lock
    monkeypatch.setattr(leitor_membro, "buscar", _desligada)
