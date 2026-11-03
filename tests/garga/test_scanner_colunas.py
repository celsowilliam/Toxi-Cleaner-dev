"""Scanner: dá para arrastar uma coluna para o lado de outra (a ordem é guardada por conta)."""
import flet as ft

from modulos.garga import scanner_ui as ui


def _c(steam, nick):
    return {"steam_id": steam, "gc_id": "Não encontrado", "nick": nick, "hw": {}, "emac": {}, "partidas_lista": []}


CONTAS = [_c("7656119000000001", "A"), _c("7656119000000002", "B"), _c("7656119000000003", "C")]
K = [ui.chave_conta(p) for p in CONTAS]


def _com_tabela_de_baixo():
    """Três contas que dividem Windows: a tabela de baixo (onde se arrasta) aparece."""
    from modulos.garga import scanner_matriz as sm
    from tests.garga.test_scanner_matriz import _tres_contas
    return sm.unificar(_tres_contas())


def test_sem_ordem_escolhida_nada_muda():
    assert ui.ordenar_colunas(CONTAS, None) == CONTAS


def test_soltar_a_primeira_na_ultima_leva_ela_para_o_lugar_da_ultima():
    ordem = ui.mover_coluna(None, CONTAS, K[0], K[2])
    assert ordem == [K[1], K[2], K[0]]
    assert [p["nick"] for p in ui.ordenar_colunas(CONTAS, ordem)] == ["B", "C", "A"]


def test_soltar_a_ultima_na_primeira_e_conta_nova_fica_no_fim():
    ordem = ui.mover_coluna(None, CONTAS, K[2], K[0])
    assert ordem == [K[2], K[0], K[1]]
    nova = _c("7656119000000004", "D")
    assert [p["nick"] for p in ui.ordenar_colunas(CONTAS + [nova], ordem)] == ["C", "A", "B", "D"]


def test_soltar_em_si_mesma_ou_em_desconhecida_nao_muda():
    assert ui.mover_coluna(None, CONTAS, K[1], K[1]) == K
    assert ui.mover_coluna(None, CONTAS, K[1], "x") == K


def test_matriz_usa_a_ordem_e_o_cabecalho_arrasta():
    mudancas = []
    contas = _com_tabela_de_baixo()
    chaves = [ui.chave_conta(p) for p in contas]
    ctl = ui.construir(contas, {"colunas": [chaves[2], chaves[0], chaves[1]]}, lambda k, v: mudancas.append((k, v)))
    alvos = []

    def achar(c):
        if isinstance(c, ft.DragTarget):
            alvos.append(c)
        for f in ("content", "controls"):
            v = getattr(c, f, None)
            for x in (v if isinstance(v, list) else [v]):
                if x is not None and not isinstance(x, (str, int)):
                    achar(x)
    achar(ctl)
    assert len(alvos) == 3
    assert [a.content.data for a in alvos] == [chaves[2], chaves[0], chaves[1]]


def test_soltar_um_cartao_em_cima_de_outro_pede_a_nova_ordem():
    from types import SimpleNamespace
    mudancas = []
    contas = _com_tabela_de_baixo()
    chaves = [ui.chave_conta(p) for p in contas]
    ctl = ui.construir(contas, {}, lambda k, v: mudancas.append((k, v)))
    alvos = []

    def achar(c):
        if isinstance(c, ft.DragTarget):
            alvos.append(c)
        for f in ("content", "controls"):
            v = getattr(c, f, None)
            for x in (v if isinstance(v, list) else [v]):
                if x is not None and not isinstance(x, (str, int)):
                    achar(x)
    achar(ctl)
    assert len(alvos) == 3 and alvos[0].content.content.width == ui.COL_CONTA   # cartão inteiro da tabela de baixo
    origem = alvos[0].content                                      # arrastou a 1ª conta...
    e = SimpleNamespace(src_id="x", page=SimpleNamespace(get_control=lambda _id: origem))
    alvos[2].on_accept(e)                                          # ...e soltou na 3ª
    assert mudancas == [("colunas", [chaves[1], chaves[2], chaves[0]])]
