"""G3 na tela da Análise: ação "incerta" pede a conferência no site, UMA por vez, antes de aplicar qualquer coisa."""
import flet as ft

from modulos.toxi import aplicar_punicoes as ap
from modulos.toxi import punicoes_aplicadas
from tests.toxi.test_aplicar_punicoes import _botao, _executar_falso, toxi  # noqa: F401  (fixtures e helpers da Análise)
from toxigarga_core.acoes import classico
from toxigarga_core.acoes.registro import RegistroAcoes

TIPO = "toxi.punir"


def _linhas(dlg):
    return [c for c in dlg.content.controls if isinstance(c, ft.Row)]


def _decidir(toxi, linha, texto_botao):
    """Clica numa linha (uma ação), confirma essa ação e nenhuma outra."""
    next(c for c in linha.controls if getattr(c, "text", "") == texto_botao).on_click(None)
    _botao(toxi.pagina.abertos[-1], "Confirmar").on_click(None)


def test_uma_linha_por_acao_e_a_punida_nao_repete(toxi, monkeypatch):
    chamadas = _executar_falso(monkeypatch)
    reg = RegistroAcoes()
    reg.marcar_incerta(reg.reservar(TIPO, "10", ["24467"], espaco="gc", origem="classico"))
    reg.marcar_incerta(reg.reservar(TIPO, "10", ["235312"], espaco="gc", origem="classico"))

    toxi.paineis[10].simular(None)
    assert chamadas == []                                            # nada aplicado antes da conferência
    dlg = toxi.pagina.abertos[-1]
    assert len(_linhas(dlg)) == 2                                    # uma linha por ação, nenhum botão que libera todas

    _decidir(toxi, _linhas(dlg)[0], "foi aplicada")                  # a 1ª (punida) foi aplicada
    dlg = toxi.pagina.abertos[-1]                                    # o diálogo reabre só com o que falta
    assert len(_linhas(dlg)) == 1
    _decidir(toxi, _linhas(dlg)[0], "não foi")                       # a 2ª não foi

    assert reg.estado_de(TIPO, "10", ["24467"]) == "feito"
    assert reg.estado_de(TIPO, "10", ["235312"]) == "falhou"
    assert "24467" in punicoes_aplicadas.consultar(10) and "235312" not in punicoes_aplicadas.consultar(10)

    toxi.paineis[10].simular(None)                                   # o Concluir aplica, mas só a que faltou
    assert len(chamadas) == 1
    pendentes = [j["id"] for j in chamadas[0][0]["jogadores"] if not j.get("ja_aplicado")]
    assert pendentes == ["235312"]


def test_acao_do_app_novo_so_mostra_texto_e_nao_tem_botao(toxi, monkeypatch):
    chamadas = _executar_falso(monkeypatch)
    reg = RegistroAcoes()
    reg.marcar_incerta(reg.reservar(TIPO, "10", ["24467"], espaco="gc", origem="novo"))

    toxi.paineis[10].simular(None)
    dlg = toxi.pagina.abertos[-1]
    assert chamadas == [] and _linhas(dlg) == []
    assert any(isinstance(c, ft.Text) and "resolva no app novo" in str(c.value) for c in dlg.content.controls)

