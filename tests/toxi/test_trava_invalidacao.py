"""G3: a invalidação do Clássico entra no registro (conta '0') antes do 1º clique que grava. Usa o driver falso do teste
de Salvar (contagem de cliques reais) e o registro de verdade, em pasta temporária."""
import pytest

from modulos.toxi.bot import actions
from tests.toxi.test_salvar_confere_gravacao import CONFIG, _Driver, _ambiente  # noqa: F401  (ambiente falso do Salvar)
from toxigarga_core.acoes import classico
from toxigarga_core.acoes.registro import RegistroAcoes

REPORT = "186196"


@pytest.fixture(autouse=True)
def _pagina_confere(monkeypatch):
    """A página falsa sempre é o report da trava: o cabeçalho e a conferência de página não são o que está em teste."""
    monkeypatch.setattr(actions, "_conferir_alvo", lambda driver, report_id: None)
    monkeypatch.setattr(actions, "numero_do_report_aberto", lambda driver: REPORT)


def estado():
    return RegistroAcoes().estado_de(classico.TIPO_RESULTADO, REPORT, ["0"])


def invalidar(driver, modo_automatico=True, **k):
    return actions.marcar_como_invalido(driver, CONFIG, "C", modo_automatico, eh_hack=True, motivo="Link inválido",
                                        report_id=REPORT, **k)


def test_gravou_no_primeiro_salvar_fica_feito_e_salva_uma_vez():
    d = _Driver(grava_no_clique=1)
    invalidar(d)
    assert d.cliques_salvar == 1 and estado() == "feito"


def test_salvar_que_a_gc_nao_confirma_depois_de_clicar_fica_incerta():
    d = _Driver(grava_no_clique=0)
    with pytest.raises(RuntimeError, match="não gravou"):
        invalidar(d)
    assert d.cliques_salvar >= 1 and estado() == "incerto"    # clicou em Salvar: pode ter gravado


class _SalvarQueQuebra(_Driver):
    """O clique em Salvar começa e quebra (o navegador cai no meio): a GC pode ter gravado."""

    def execute_script(self, script, *args):
        if "click" in script and args and getattr(args[0], "nome", "") == "salvar":
            self.cliques_salvar += 1
            raise RuntimeError("navegador caiu no clique")


def test_clique_que_quebra_no_meio_ainda_conta_como_tocado_e_fica_incerta():
    d = _SalvarQueQuebra(grava_no_clique=0)
    with pytest.raises(RuntimeError, match="não gravou"):
        invalidar(d)
    assert d.cliques_salvar >= 1 and estado() == "incerto"


def test_erro_antes_de_qualquer_clique_nao_aplicada(monkeypatch):
    d = _Driver(grava_no_clique=1)

    def pagina_trocada(driver, report_id):
        raise RuntimeError("página trocada")
    monkeypatch.setattr(actions, "_conferir_alvo", pagina_trocada)
    with pytest.raises(RuntimeError, match="página trocada"):
        invalidar(d)
    assert d.cliques_salvar == 0 and estado() == "falhou"     # nada clicado: a ação fica livre


def test_app_novo_ja_fez_o_resultado_e_o_clássico_nao_clica_em_nada():
    reg = RegistroAcoes()
    r = reg.reservar(classico.TIPO_RESULTADO, REPORT, ["0"], espaco="gc", origem="novo")
    reg.concluir(r, True)
    d = _Driver(grava_no_clique=1)
    with pytest.raises(classico.Recusado, match="app novo"):
        invalidar(d)
    assert d.cliques_salvar == 0 and estado() == "feito"


def test_manual_cancelado_depois_da_conferencia_fica_incerta():
    d = _Driver(grava_no_clique=0)
    with pytest.raises(RuntimeError, match="cancelada"):
        invalidar(d, modo_automatico=False, callback_aguardar_manual=lambda: False)
    assert estado() == "incerto"


def test_sem_report_id_para_antes_de_tudo_e_nao_toca_no_registro():
    """Ação de report sem o número: nada é recarregado, lido, preenchido nem clicado, e o registro fica intocado."""
    d = _Driver(grava_no_clique=1)
    with pytest.raises(actions.SemNumeroDoReport):
        actions.marcar_como_invalido(d, CONFIG, "C", True, eh_hack=True, motivo="Link inválido")
    assert d.cliques_salvar == 0 and d.gets == 0 and estado() is None
