"""Isolamento global: nenhum teste lê o cofre DPAPI nem o servidor da equipe do PC de quem roda a suíte."""
import os

import pytest

from tests import guarda_pasta_real

if not os.environ.get("TOXI_TESTE_SEM_DESVIO"):      # só para achar quem escreveria: o gancho continua recusando
    guarda_pasta_real.desviar()                       # antes de qualquer módulo calcular caminhos a partir de `~`


@pytest.fixture(autouse=True)
def _nunca_a_pasta_real():
    """Falha o teste mesmo quando o código engole o erro da escrita recusada."""
    antes = len(guarda_pasta_real.tentativas)
    yield
    novas = guarda_pasta_real.tentativas[antes:]
    assert not novas, f"o teste tentou escrever na pasta real do PC: {sorted(set(novas))}"


@pytest.fixture(autouse=True)
def _cofre_e_servidor_isolados(tmp_path_factory, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path_factory.mktemp("localappdata")))
    monkeypatch.delenv("TOXI_EQUIPE_URL", raising=False)
    monkeypatch.delenv("TOXI_EQUIPE_CHAVE", raising=False)
    from toxigarga_core.cofre import servidor_equipe as se

    monkeypatch.setattr(se, "_pasta_dados", lambda: str(tmp_path_factory.mktemp("dados")))


@pytest.fixture(autouse=True)
def _punicoes_aplicadas_isoladas(tmp_path_factory, monkeypatch):
    """O registro de punições aplicadas é gravado ao lado do app: nenhum teste escreve no do projeto."""
    from modulos.toxi import punicoes_aplicadas

    arquivo = str(tmp_path_factory.mktemp("punicoes") / "punicoes_aplicadas.json")
    monkeypatch.setattr(punicoes_aplicadas, "_caminho", lambda: arquivo)


@pytest.fixture(autouse=True)
def _log_do_garga_nao_toca_no_do_pc(monkeypatch):
    """configurar_logs() não pode ligar o garga_system.log real durante os testes."""
    try:
        from modulos.garga import core
    except Exception:
        return
    monkeypatch.setattr(core, "_logs_configurados", True)
