"""Isolamento global: nenhum teste lê o cofre DPAPI nem o servidor da equipe do PC de quem roda a suíte."""
import pytest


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
