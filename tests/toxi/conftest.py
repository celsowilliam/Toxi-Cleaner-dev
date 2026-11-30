"""Testes do Toxi nunca abrem navegador: a leitura real da página do membro fica desligada por padrão."""
import pytest


@pytest.fixture(autouse=True)
def _sem_leitura_real_do_membro(monkeypatch):
    from modulos.toxi import leitor_membro

    def _desligada(jid):
        raise leitor_membro.LeituraIndisponivel("leitura desligada nos testes")

    monkeypatch.setattr(leitor_membro, "buscar_real", leitor_membro.buscar, raising=False)   # para o teste do lock
    monkeypatch.setattr(leitor_membro, "buscar", _desligada)


@pytest.fixture(autouse=True)
def _sem_navegador_do_nick(monkeypatch):
    """O serviço de nick/antecedentes abriria o Edge de verdade: nos testes ele só responde "indisponível"."""
    from modulos.toxi import leitor_nick

    def _abrir_falso():
        raise leitor_nick.LeituraIndisponivel("navegador desligado nos testes")

    monkeypatch.setattr(leitor_nick, "_abrir_real", _abrir_falso)
    monkeypatch.setattr(leitor_nick.servico, "_abrir", _abrir_falso)


@pytest.fixture(autouse=True)
def _para_os_pollers_ao_fim_do_teste(monkeypatch):
    """Cada tela montada nos testes sobe duas threads que ficam rodando até o fim da suíte (centenas delas disputam a CPU e
    deixavam os testes de tempo instáveis). Ao fim de cada teste elas são paradas."""
    from modulos.toxi import rp_visoes, visoes

    paradores = []

    def _registrar(original):
        def _construir(*a, **k):
            r = original(*a, **k)
            if hasattr(r, "parar_poll"):
                paradores.append(r.parar_poll)
            return r
        return _construir

    monkeypatch.setattr(visoes, "construir", _registrar(visoes.construir))
    monkeypatch.setattr(rp_visoes, "construir_rp", _registrar(rp_visoes.construir_rp))
    yield
    for parar in paradores:
        parar()


@pytest.fixture(autouse=True)
def _dono_como_na_volta_de_emergencia(monkeypatch):
    """Estes testes cobrem o programa antigo AGINDO. O padrão (ações do app novo) tem teste próprio."""
    from toxigarga_core.acoes import registro
    monkeypatch.setattr(registro, "DO_APP_POR_PADRAO", frozenset())
