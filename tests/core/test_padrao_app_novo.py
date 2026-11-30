"""PC novo, sem configurar nada: o app novo é o dono e o programa antigo recusa (ordem do Celso, 30/11/2026)."""
import pytest

from toxigarga_core.acoes import classico, donos, registro as reg

PADRAO = reg.DO_APP_POR_PADRAO          # lido antes de a fixture de emergência esvaziar


@pytest.fixture
def pc_novo(monkeypatch, tmp_path):
    monkeypatch.setattr(reg, "DO_APP_POR_PADRAO", PADRAO)
    return lambda: reg.RegistroAcoes(str(tmp_path / "registro.db"))


def test_a_lista_do_padrao_e_a_dos_tipos_que_o_app_aplica():
    assert PADRAO == donos.PODE_SER_DO_APP


@pytest.mark.parametrize("tipo", sorted(PADRAO))
def test_pc_novo_o_dono_e_o_app_e_o_antigo_recusa(pc_novo, tipo):
    assert pc_novo().dono(tipo) == "novo"
    with pytest.raises(classico.Recusado, match="Use o app novo"):
        classico.Trava("100", ["111"], tipo=tipo, registro=pc_novo).reservar()


@pytest.mark.parametrize("tipo", ["toxi.resultado", "toxi.devolver_rp", "inventado"])
def test_o_que_o_app_nao_faz_continua_do_antigo(pc_novo, tipo):
    assert pc_novo().dono(tipo) == "classico"


def test_volta_de_emergencia_libera_o_antigo(pc_novo):
    pc_novo().definir_dono("toxi.punir", "classico")
    classico.Trava("100", ["111"], registro=pc_novo).reservar().encerrar(())
