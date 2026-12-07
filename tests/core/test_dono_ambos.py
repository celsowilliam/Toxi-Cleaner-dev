"""Modo "ambos": o app novo e o programa antigo aceitam, e a reserva por conta impede repetir de um lado para o outro."""
import pytest

from toxigarga_core.acoes import classico
from toxigarga_core.acoes.registro import RegistroAcoes

TIPOS = ["toxi.punir", "toxi.resultado", "garga.punir", "smurf.punir"]


@pytest.fixture
def reg(tmp_path):
    return RegistroAcoes(str(tmp_path / "registro.db"))


def trava(reg, tipo="toxi.punir"):
    reg.definir_dono(tipo, "ambos")
    return classico.Trava("900", ["11"], tipo=tipo, registro=lambda: reg)


@pytest.mark.parametrize("tipo", TIPOS)
def test_o_antigo_aceita_em_ambos(reg, tipo):
    trava(reg, tipo).reservar().feita("11")
    assert reg.dono(tipo) == "ambos"


@pytest.mark.parametrize("fim", ["feita", "incerta", None])
def test_depois_do_antigo_o_app_nao_repete(reg, fim):
    t = trava(reg).reservar()
    if fim:
        getattr(t, fim)("11")
    assert not reg.reservar("toxi.punir", "900", ["11"], espaco="gc").ok


@pytest.mark.parametrize("como", ["feito", "incerto", "andamento"])
def test_depois_do_app_o_antigo_recusa(reg, como):
    r = reg.reservar("toxi.punir", "900", ["11"], espaco="gc")
    if como == "feito":
        reg.concluir(r, True)
    if como == "incerto":
        reg.marcar_incerta(r)
    with pytest.raises(classico.Recusado):
        trava(reg).reservar()


def test_a_chave_ambos_nao_leva_o_devolver_rp(monkeypatch, tmp_path):
    from app_unico import __main__ as principal
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    assert principal.chave("toxi.devolver_rp", "ambos", str(tmp_path)) == 1
    assert principal.chave("todos", "ambos", str(tmp_path)) == 0
    assert RegistroAcoes().dono("toxi.punir") == "ambos" and RegistroAcoes().dono("toxi.devolver_rp") == "classico"
