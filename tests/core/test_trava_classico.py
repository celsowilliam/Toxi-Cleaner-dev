"""G3: a trava do Clássico no registro compartilhado."""
from types import MappingProxyType

import pytest

from toxigarga_core.acoes import donos
from toxigarga_core.acoes.classico import CONTA_REPORT, TIPO_RESULTADO, Recusado, Trava, incertas, resolver
from toxigarga_core.acoes.registro import RegistroAcoes, RegistroIndisponivel

TIPO = "toxi.punir"


@pytest.fixture
def reg(tmp_path):
    caminho = str(tmp_path / "r.db")
    return lambda: RegistroAcoes(caminho)


def trava(reg, contas=("11", "22"), report="100"):
    return Trava(report, contas, registro=reg)


def estado(reg, conta, report="100"):
    return reg().estado_de(TIPO, report, [conta])


def test_reserva_antes_marca_depois_e_deixa_o_classico_repetir(reg):
    t = trava(reg).reservar()
    assert estado(reg, "11") == "em_andamento"
    t.feita("11")
    t.feita("22")
    trava(reg).reservar().feita("11")                       # repetir de propósito, como hoje
    assert estado(reg, "11") == "feito"


def test_repeticao_que_falha_nao_apaga_o_feito_e_duvida_vira_incerta(reg):
    trava(reg, ("11",)).reservar().feita("11")
    trava(reg, ("11",)).reservar().nao_aplicada("11")
    assert estado(reg, "11") == "feito"
    assert not reg().reservar(TIPO, "100", ["11"], espaco="gc").ok         # o app novo continua barrado
    trava(reg, ("11",)).reservar().incerta("11")
    assert estado(reg, "11") == "incerto"


@pytest.mark.parametrize("como", ["em_andamento", "incerto", "feito"])
def test_nunca_passa_por_cima_do_app_novo(reg, como):
    r = reg().reservar(TIPO, "100", ["22", CONTA_REPORT], espaco="gc")
    if como == "incerto":
        reg().marcar_incerta(r)
    if como == "feito":
        reg().concluir(r, True)
    with pytest.raises(Recusado):
        trava(reg).reservar()
    assert estado(reg, "11") == "falhou"                     # a que tinha sido reservada foi liberada
    with pytest.raises(Recusado):
        trava(reg, (CONTA_REPORT,)).reservar()


@pytest.mark.parametrize("como", ["em_andamento", "incerto"])
def test_nao_passa_por_cima_do_proprio_em_andamento_ou_incerto(reg, como):
    t = trava(reg, ("11",)).reservar()
    if como == "incerto":
        t.incerta("11")
    with pytest.raises(Recusado):
        trava(reg, ("11",)).reservar()


@pytest.mark.parametrize("onde", ["registro", "codigo"])
def test_dono_novo_recusa(reg, monkeypatch, onde):
    if onde == "registro":
        reg().definir_dono(TIPO, donos.NOVO)
    else:
        monkeypatch.setattr(donos, "DONOS", MappingProxyType({**donos.DONOS, TIPO: donos.NOVO}))
    with pytest.raises(Recusado, match="app novo"):
        trava(reg).reservar()
    assert estado(reg, "11") is None


def test_registro_ilegivel_nao_pune(tmp_path):
    def quebrado():
        raise RegistroIndisponivel("x")

    with pytest.raises(Recusado, match="registro"):
        trava(quebrado).reservar()
    with pytest.raises(Recusado):
        incertas("100", quebrado)
    with pytest.raises(Recusado):
        resolver("100", 1, True, quebrado)


@pytest.mark.parametrize("report,contas", [("", ("11",)), ("abc", ("11",)), ("100", ("nick",))])
def test_entrada_ruim_recusa(reg, report, contas):
    with pytest.raises(Recusado):
        trava(reg, contas, report).reservar()


def test_encerrar_separa_tocadas_das_nao_tocadas(reg):
    trava(reg).reservar().encerrar({"11"})
    assert (estado(reg, "11"), estado(reg, "22")) == ("incerto", "falhou")


@pytest.mark.parametrize("aplicada,fica", [(True, "feito"), (False, "falhou")])
def test_staff_resolve_uma_conta_de_cada_vez(reg, aplicada, fica):
    trava(reg).reservar().encerrar({"11", "22"})
    trava(reg, ("11",), "200").reservar().incerta("11")
    achadas = incertas("100", reg)
    assert [(x["conta"], x["do_classico"]) for x in achadas] == [("11", True), ("22", True)]
    resolver("100", achadas[0]["id"], aplicada, reg)
    assert (estado(reg, "11"), estado(reg, "22"), estado(reg, "11", "200")) == (fica, "incerto", "incerto")
    with pytest.raises(Recusado):
        trava(reg).reservar()                                # a outra continua pendente
    with pytest.raises(Recusado):
        resolver("100", achadas[0]["id"], not aplicada, reg)       # já resolvida
    outro = incertas("200", reg)[0]["id"]
    with pytest.raises(Recusado):
        resolver("100", outro, True, reg)                    # de outro report
    assert estado(reg, "11", "200") == "incerto"


def test_classico_nao_resolve_acao_do_app_novo(reg):
    r = reg().reservar(TIPO, "100", ["11"], espaco="gc")
    reg().marcar_incerta(r)
    achada = incertas("100", reg)[0]
    assert achada["do_classico"] is False
    with pytest.raises(Recusado):
        resolver("100", achada["id"], False, reg)
    assert estado(reg, "11") == "incerto"


def test_resultado_da_limpeza_tem_dono_proprio_e_disputa_a_mesma_conta(reg):
    reg().definir_dono(TIPO, donos.NOVO)                      # punir virou do app novo: a Limpeza continua
    Trava("100", [CONTA_REPORT], tipo=TIPO_RESULTADO, registro=reg).reservar().feita(CONTA_REPORT)
    assert not reg().reservar(TIPO, "100", ["11", CONTA_REPORT], espaco="gc").ok      # mesmo report: barrado
    reg().definir_dono(TIPO_RESULTADO, donos.NOVO)
    with pytest.raises(Recusado, match="app novo"):
        Trava("101", [CONTA_REPORT], tipo=TIPO_RESULTADO, registro=reg).reservar()
    r = reg().reservar(TIPO, "102", [CONTA_REPORT], espaco="gc")
    assert r.ok
    reg().definir_dono(TIPO_RESULTADO, donos.CLASSICO)
    with pytest.raises(Recusado):
        Trava("102", [CONTA_REPORT], tipo=TIPO_RESULTADO, registro=reg).reservar()


def test_dono_so_aceita_valores_conhecidos(reg):
    assert reg().dono(TIPO) == "classico"
    with pytest.raises(ValueError):
        reg().definir_dono(TIPO, "outro")
    with pytest.raises(ValueError):
        reg().reservar(TIPO, "1", ["1"], origem="x")


def test_o_que_o_classico_fez_continua_barrando_o_app_novo_em_outro_conjunto(reg):
    trava(reg, ("11",)).reservar().feita("11")
    barrada = reg().reservar(TIPO, "100", ["11", "22"], espaco="gc")
    assert (barrada.ok, barrada.estado) == (False, "feito")


@pytest.mark.parametrize("como", ["em_andamento", "incerto"])
def test_classico_nao_passa_por_cima_de_conta_em_outro_conjunto_sem_resultado(reg, como):
    r = reg().reservar(TIPO, "100", ["11", "22"], espaco="gc", origem="classico")
    if como == "incerto":
        reg().marcar_incerta(r)
    outra = reg().reservar(TIPO, "100", ["11"], espaco="gc", origem="classico")
    assert (outra.ok, outra.estado) == (False, como)


@pytest.mark.parametrize("ok", [True, False])
def test_concluir_uma_repeticao_nao_falha_nem_muda_o_feito(reg, ok):
    r = reg().reservar(TIPO, "100", ["11"], espaco="gc", origem="classico")
    reg().concluir(r, True)
    repetida = reg().reservar(TIPO, "100", ["11"], espaco="gc", origem="classico")
    assert repetida.ok and repetida.repetida
    reg().concluir(repetida, ok)
    assert estado(reg, "11") == "feito"
