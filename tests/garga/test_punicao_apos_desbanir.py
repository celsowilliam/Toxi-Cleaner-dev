"""Inversão: depois de desbanir, a aba de punições precisa abrir mesmo se a página foi interrompida pelo recarregamento."""
import pytest

from modulos.garga import core


class _Pagina:
    def __init__(self, falhas):
        self.falhas = falhas      # quantas aberturas da tabela falham antes de funcionar
        self.visitas = 0
        self.esperas = []

    def wait_for_timeout(self, ms):
        self.esperas.append(ms)


def _motor(monkeypatch, falhas):
    pagina = _Pagina(falhas)
    motor = core.GargaEnforcer.__new__(core.GargaEnforcer)
    monkeypatch.setattr(motor, "_ir_para", lambda pg, url: setattr(pg, "visitas", pg.visitas + 1), raising=False)

    def abrir(pg):
        if pg.falhas > 0:
            pg.falhas -= 1
            raise TimeoutError("Page.wait_for_selector: Timeout 8000ms exceeded.")

    monkeypatch.setattr(core, "_abrir_punicoes", abrir)
    return motor, pagina


def test_recarrega_e_tenta_de_novo_quando_a_tabela_nao_aparece(monkeypatch):
    motor, pagina = _motor(monkeypatch, falhas=1)
    motor._abrir_punicoes_do_membro(pagina, "1272658")
    assert pagina.visitas == 2


def test_desiste_depois_de_tres_tentativas(monkeypatch):
    motor, pagina = _motor(monkeypatch, falhas=5)
    with pytest.raises(TimeoutError):
        motor._abrir_punicoes_do_membro(pagina, "1272658")
    assert pagina.visitas == 3


def test_abre_de_primeira_sem_recarregar(monkeypatch):
    motor, pagina = _motor(monkeypatch, falhas=0)
    motor._abrir_punicoes_do_membro(pagina, "1272658")
    assert pagina.visitas == 1
