"""G3 na tela da Análise: report com ação "incerta" pede a conferência no site antes de aplicar qualquer coisa."""
from modulos.toxi import aplicar_punicoes as ap  # noqa: F401
from tests.toxi.test_aplicar_punicoes import _botao, _executar_falso, toxi  # noqa: F401  (fixtures e helpers da Análise)
from toxigarga_core.acoes import classico
from toxigarga_core.acoes.registro import RegistroAcoes


def test_incerta_no_report_pede_conferencia_e_so_depois_aplica(toxi, monkeypatch):
    chamadas = _executar_falso(monkeypatch)
    reg = RegistroAcoes()
    reg.marcar_incerta(reg.reservar("toxi.punir", "10", ["24467"], espaco="gc", origem="classico"))

    toxi.paineis[10].simular(None)
    assert chamadas == []                                            # nada aplicado antes da conferência
    dlg = toxi.pagina.abertos[-1]
    assert "sem resultado confirmado" in dlg.content.value

    _botao(dlg, "Conferi no site: foi aplicada").on_click(None)      # pede confirmação antes de gravar a decisão
    _botao(toxi.pagina.abertos[-1], "Confirmar").on_click(None)
    assert classico.incertas("10") == []
    assert reg.estado_de("toxi.punir", "10", ["24467"]) == "feito"

    toxi.paineis[10].simular(None)                                   # agora o Concluir aplica
    assert len(chamadas) == 1
