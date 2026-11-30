"""Teste cruzado: a trava do programa antigo (o ARQUIVO REAL dele) e o fluxo do app novo disputam o mesmo registro.

Procura `toxigarga_core/acoes/escritas_classico.py` na pasta `ToxiBot` e, antes do merge, no worktree `ToxiBot-trava3`.
Sem nenhum dos dois, pula (a chave por PC também recusa nesse caso). Nada real: planilha, EMAC e nuvem são falsos."""
import importlib.util
import os

import pytest

from app_unico import __main__ as principal
from modulos.garga import core
from toxigarga_core.acoes import classico, donos
from toxigarga_core.acoes.registro import RegistroAcoes

from tests.app_unico.test_caminho_escritas import executar, mundo, pedir, recusa  # noqa: F401  (`mundo` é fixture)

_TRABALHO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
PASTAS = [os.path.join(_TRABALHO, n) for n in ("ToxiBot", "ToxiBot-trava3")]
ARQUIVO = os.path.join("toxigarga_core", "acoes", "escritas_classico.py")
PASTA = next((p for p in PASTAS if os.path.isfile(os.path.join(p, ARQUIVO))), None)
pytestmark = pytest.mark.skipif(PASTA is None, reason="o programa antigo com a trava das escritas não está neste PC")


@pytest.fixture
def antigo():
    spec = importlib.util.spec_from_file_location("toxigarga_core.acoes._escritas_do_antigo",
                                                  os.path.join(PASTA, ARQUIVO))
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def do_antigo(antigo, acao):
    from app_unico.secoes.punir import registros
    return {"placar": lambda: antigo.placar("42", 5),
            "planilha": lambda: antigo.planilha("42", registros.PLANILHAS.index("Gui"), 7),
            "emac": lambda: antigo.emac(55)}[acao]()


TIPOS = {"placar": "garga.placar", "planilha": "garga.planilha", "emac": "emac.marcar"}


def com_o_antigo(acao, funcao):
    """O dono no antigo, como no PC que ainda não virou a chave."""
    RegistroAcoes().definir_dono(TIPOS[acao], donos.CLASSICO)
    try:
        return funcao()
    finally:
        RegistroAcoes().definir_dono(TIPOS[acao], donos.NOVO)


@pytest.mark.parametrize("acao", TIPOS)
@pytest.mark.parametrize("fim", ["feita", "incerta", None])
def test_o_que_o_antigo_reservou_o_app_nao_repete(mundo, antigo, acao, fim):  # noqa: F811
    saida = pedir(acao)

    def reservar():
        r = do_antigo(antigo, acao)
        if fim:
            getattr(r, fim)()

    com_o_antigo(acao, reservar)
    resposta = executar(saida)
    assert resposta["executada"] is False
    assert resposta["estado"] == {"feita": "feito", "incerta": "incerto", None: "em_andamento"}[fim]
    assert mundo.envios == [] and mundo.marcas == []


@pytest.mark.parametrize("acao", TIPOS)
def test_o_que_o_app_fez_o_antigo_recusa(mundo, antigo, acao):  # noqa: F811
    assert executar(pedir(acao))["executada"] is True
    with pytest.raises(classico.Recusado, match="app novo"):
        do_antigo(antigo, acao)                                      # dono no app
    with pytest.raises(classico.Recusado, match="gravado pelo app novo"):
        com_o_antigo(acao, lambda: do_antigo(antigo, acao))          # chave devolvida: a mesma gravação já foi feita


@pytest.mark.parametrize("acao", TIPOS)
def test_incerta_do_app_barra_o_antigo(mundo, antigo, monkeypatch, acao):  # noqa: F811
    if acao == "planilha":
        mundo.planilha.falha = True
    elif acao == "emac":
        mundo.resposta["ok"] = False
    else:
        def quebrar(*a, **k):
            raise RuntimeError("x")

        monkeypatch.setattr(core, "corrigir_placar", quebrar)
    recusa("resultado_incerto", lambda: executar(pedir(acao)))
    with pytest.raises(classico.Recusado, match="sem resultado confirmado"):
        com_o_antigo(acao, lambda: do_antigo(antigo, acao))


def test_o_fonte_deste_pc_passa_na_conferencia_da_chave(monkeypatch):
    monkeypatch.setattr(principal, "GARGA_CLASSICO", os.path.join(PASTA, "modulos", "garga", "main.py"))
    assert all(principal.programa_antigo_tem_trava(t) for t in TIPOS.values())
