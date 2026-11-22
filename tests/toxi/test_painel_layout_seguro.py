"""Regressão do retângulo cinza vazio no painel de detalhes: Row com wrap=True NUNCA pode ter filho com expand
(o Flutter responde com a caixa de erro cinza), o painel sempre devolve controles com o fundo do tema e, se a
montagem falhar, aparece uma mensagem de erro legível em vez de área vazia. Também: botão "Em andamento" inteiro."""
import flet as ft
import pytest

from app import tema
from modulos.toxi import analise_painel, visoes
from tests.toxi.test_analisar_ui import DADOS, _esperar, toxi  # noqa: F401  (fixture)


def _filhos(c):
    saida = list(getattr(c, "controls", None) or [])
    f = getattr(c, "content", None)
    if f is not None and not isinstance(f, str):
        saida.append(f)
    return saida


def _percorrer(c, acc=None):
    acc = [] if acc is None else acc
    acc.append(c)
    for f in _filhos(c):
        _percorrer(f, acc)
    return acc


def _expande(c):
    e = getattr(c, "expand", None)
    return bool(e) and e is not False


def violacoes_wrap_expand(raiz):
    """Linhas/colunas com wrap=True que contêm filho com expand (causa do erro de layout do Flutter)."""
    ruins = []
    for c in _percorrer(raiz):
        if isinstance(c, (ft.Row, ft.Column)) and getattr(c, "wrap", False) is True:
            for f in _filhos(c):
                if _expande(f):
                    ruins.append((type(c).__name__, type(f).__name__))
    return ruins


@pytest.mark.parametrize("n", [1, 3, 6])
def test_painel_sem_expand_dentro_de_wrap_em_todos_os_estados(n):
    dados = dict(DADOS, descricao="y" * 400, jogadores=[{"id": str(2000 + i), "nick": f"N{i}"} for i in range(n)])
    p = analise_painel.construir_painel(9, dados, lambda: "Celso", {}, lambda x: None)
    assert violacoes_wrap_expand(p.controle) == []
    for j in p.jogadores:
        p.definir_acao(j["id"], "3")
        p.aplicar_antecedentes(j["id"], {"nick": "Fulano", "punicoes": [], "observacoes": []})
    p.simular(None)                      # com erro de validação (faixa de erro visível)
    p.definir_acao(p.jogadores[0]["id"], "5")
    p.recolher(p.jogadores[0]["id"], True)
    assert violacoes_wrap_expand(p.controle) == []


def test_tela_inteira_sem_wrap_com_expand_com_robo_rodando_e_em_repouso(toxi):  # noqa: F811
    assert violacoes_wrap_expand(toxi.pagina_triagem) == []                       # em repouso
    toxi.val_nome.value = "Celso"
    toxi.iniciar_triagem(None)                                                    # robô rodando
    toxi.fila_eventos.put(("total_encontrado", 2, 2))
    toxi.fila_eventos.put(("dados_report", 10, dict(DADOS)))
    toxi.fila_eventos.put(("processando", 11))
    toxi.fila_eventos.put(("resultado", 10, "Para analisar", "link", "", "55", "x", None))
    assert _esperar(lambda: toxi.resultados_globais)
    toxi.parar_poll()        # o poller ainda terminava o lote (montava/renderizava o painel) enquanto o teste mexia na tela
    for recolhido in (False, True):
        toxi.recolher_cabecalho(recolhido, salvar=False)
        toxi.selecao["id"] = 10
        toxi.renderizar_detalhe()
        assert violacoes_wrap_expand(toxi.pagina_triagem) == [], f"recolhido={recolhido}"
        assert toxi.painel_detalhe.bgcolor == tema.BG_SURFACE
        assert toxi.detalhe_corpo.controls and toxi.topo_slot.visible and toxi.rodape_slot.visible


def test_erro_ao_montar_o_painel_mostra_mensagem_legivel(toxi, monkeypatch):  # noqa: F811
    toxi.fila_eventos.put(("dados_report", 10, dict(DADOS)))
    toxi.fila_eventos.put(("resultado", 10, "Para analisar", "link", "", "55", "x", None))
    assert _esperar(lambda: toxi.resultados_globais)
    toxi.parar_poll()        # sem o poller montando o painel em paralelo com o `_quebra` do teste

    def _quebra(*a, **k):
        raise RuntimeError("falha de teste")

    monkeypatch.setattr(analise_painel, "construir_painel", _quebra)
    toxi.paineis.clear()
    toxi.selecao["id"] = 10
    toxi.renderizar_detalhe()
    textos = [t.value for c in toxi.detalhe_corpo.controls for t in _percorrer(c) if isinstance(t, ft.Text)]
    assert any("Não foi possível montar a análise" in t for t in textos)
    assert any("RuntimeError: falha de teste" in t for t in textos)
    assert not toxi.topo_slot.visible and not toxi.rodape_slot.visible           # nada de topo/rodapé vazios
    assert 10 not in toxi.paineis                                                 # tenta de novo na próxima seleção


@pytest.mark.parametrize("recolhido", [False, True])
def test_botao_em_andamento_cabe_inteiro(toxi, recolhido):  # noqa: F811
    toxi.val_nome.value = "Celso"
    toxi.iniciar_triagem(None)
    toxi.recolher_cabecalho(recolhido, salvar=False)
    assert toxi.btn_init.text == "Em andamento"
    assert toxi.btn_init.width >= 160                                              # "Em andamento" + ícone não trunca


def test_mensagem_de_erro_do_painel_nao_vaza_token_email_nem_caminho_e_tem_no_maximo_200_caracteres(toxi, monkeypatch):  # noqa: F811
    toxi.fila_eventos.put(("dados_report", 10, dict(DADOS)))
    toxi.fila_eventos.put(("resultado", 10, "Para analisar", "link", "", "55", "x", None))
    assert _esperar(lambda: toxi.resultados_globais)
    toxi.parar_poll()
    segredo = "Bearer ABCDEFGHIJKLMNOP token=abc123segredo jogador@exemplo.com C:" + chr(92) + "Users" + chr(92) + "celso" + chr(92) + "arquivo.py " + "z" * 500

    def _quebra(*a, **k):
        raise RuntimeError(segredo)

    monkeypatch.setattr(analise_painel, "construir_painel", _quebra)
    toxi.paineis.clear()
    toxi.selecao["id"] = 10
    toxi.renderizar_detalhe()
    textos = [t.value for c in toxi.detalhe_corpo.controls for t in _percorrer(c) if isinstance(t, ft.Text)]
    tela = " ".join(textos)
    assert "ABCDEFGHIJKLMNOP" not in tela and "abc123segredo" not in tela and "jogador@exemplo.com" not in tela
    assert "***" in tela and "RuntimeError" in tela
    detalhe = next(t for t in textos if t.startswith("RuntimeError"))
    assert len(detalhe.split(". Selecione")[0]) <= 200
