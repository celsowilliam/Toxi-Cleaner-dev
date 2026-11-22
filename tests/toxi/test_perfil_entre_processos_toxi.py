"""Leitores do Toxi (nick e antecedentes) usam a reserva ENTRE processos do perfil do Garga, sem espera.

Sem a proteção: o leitor só checava o `threading.Lock` do processo; outro processo (Painel Clássico, app novo) com o
PerfilGarga aberto não era visto e o Playwright abria o mesmo perfil. Aqui outra thread segura o mutex do perfil (é o
que um processo vizinho faria) e o leitor tem que falhar fechado, sem abrir o navegador e sem esperar.
Sem navegador real: o Playwright é trocado por um que quebra se for chamado.
"""
import importlib.util
import sys
import threading
import time

import pytest

from modulos.garga import core
from modulos.toxi import leitor_membro as lm
from modulos.toxi import leitor_nick as ln

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="mutex nomeado do Windows")


class _OutroProcessoComOPerfil:
    """Uma thread segura o mutex do perfil até `soltar` ser sinalizado (o que o Painel Clássico faria)."""

    def __enter__(self):
        from toxigarga_core.seguranca.perfil_lock import ReservaPerfil
        self._pronto, self._soltar = threading.Event(), threading.Event()

        def segurar():
            reserva = ReservaPerfil(core.SESSAO_PATH)
            assert reserva.adquirir(5)
            self._pronto.set()
            self._soltar.wait(10)
            reserva.liberar()

        self._t = threading.Thread(target=segurar, daemon=True)
        self._t.start()
        assert self._pronto.wait(5)
        return self

    def __exit__(self, *_):
        self._soltar.set()
        self._t.join(5)


def _nick_real():
    """Cópia nova do módulo SEM a troca do conftest (que desliga `_abrir_real` nos testes)."""
    spec = importlib.util.spec_from_file_location("leitor_nick_real", ln.__file__)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture
def playwright_proibido(monkeypatch):
    def nao_pode(*_a, **_k):
        raise AssertionError("o navegador NÃO deveria ser aberto com o perfil em uso")
    import playwright.sync_api as psa
    monkeypatch.setattr(psa, "sync_playwright", nao_pode)


def test_nick_com_perfil_de_outro_processo_falha_sem_abrir_nem_esperar(playwright_proibido):
    with _OutroProcessoComOPerfil():
        inicio = time.monotonic()
        with pytest.raises(lm.LeituraIndisponivel, match="em uso"):
            _nick_real()._abrir_real()
        assert time.monotonic() - inicio < 2.0


def test_antecedentes_com_perfil_de_outro_processo_viram_erro_nao_sem_antecedentes(playwright_proibido):
    recebidos = []
    real = _nick_real()
    servico = real.ServicoNick(abrir=real._abrir_real)
    feito = threading.Event()

    def entregar(resultado):
        recebidos.append(resultado)
        feito.set()

    with _OutroProcessoComOPerfil():
        servico.pedir_antecedentes("555", entregar)
        assert feito.wait(10)
    servico.encerrar()
    assert "erro" in recebidos[0] and "punicoes" not in recebidos[0] and "em uso" in recebidos[0]["detalhe"]


def test_membro_com_perfil_de_outro_processo_nao_le(playwright_proibido):
    with _OutroProcessoComOPerfil():
        inicio = time.monotonic()
        with pytest.raises(lm.LeituraIndisponivel, match="em uso"):
            lm.buscar_real("555")
        assert time.monotonic() - inicio < 2.0
