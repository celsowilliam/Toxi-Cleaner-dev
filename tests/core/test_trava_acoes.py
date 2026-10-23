import pytest

from toxigarga_core.seguranca import AcaoProibida, checar_elemento, checar_href_permitido, texto_proibido


class _El:
    def __init__(self, text="", **attrs):
        self.text, self._a = text, attrs

    def get_attribute(self, n):
        return self._a.get(n)


@pytest.mark.parametrize("texto", [
    "Remover Última Punição", "remover ultima punicao", "REMOVER ÚLTIMA PUNIÇÃO", "Excluir última punição",
    "Desfazer punição", "remover_ultima_punicao", "btn-remove-last-punishment", "Apagar Punicao", "Remover punição"])
def test_bloqueia_variantes(texto):
    assert texto_proibido(texto)
    with pytest.raises(AcaoProibida):
        checar_elemento(_El(texto))


def test_bloqueia_por_atributo():
    with pytest.raises(AcaoProibida):
        checar_elemento(_El("OK", onclick="removerUltimaPunicao(12)"))
    with pytest.raises(AcaoProibida):
        checar_elemento(_El("", id="btn-remover-ultima-punicao"))


@pytest.mark.parametrize("texto", ["Notificar Jogador", "Salvar", "Invalidar report", "Punições", "Observações",
                                   "Histórico de punições"])
def test_nao_bloqueia_fluxo_normal(texto):
    checar_elemento(_El(texto, **{"class": "btn btn-warning"}))


def test_href_lista_fechada():
    checar_href_permitido("#historicoPunicoes", ["#historicoPunicoes", "#historicoOBS"])
    with pytest.raises(AcaoProibida):
        checar_href_permitido("#outra", ["#historicoPunicoes"])


def test_actions_nao_clica_em_botao_proibido(monkeypatch):
    """O clique via execute_script nunca acontece quando o botão é o de remover punição."""
    from modulos.toxi.bot import actions
    cliques = []

    class Driver:
        def execute_script(self, js, *a):
            if "click" in js:
                cliques.append(a)

    monkeypatch.setattr(actions.time, "sleep", lambda *_: None)

    class Espera:
        def __init__(self, *_): pass
        def until(self, _): return _El("Remover Última Punição")

    monkeypatch.setattr(actions, "WebDriverWait", Espera)
    monkeypatch.setattr(actions, "EC", type("EC", (), {"presence_of_element_located": staticmethod(lambda x: x),
                                                       "element_to_be_clickable": staticmethod(lambda x: x)}))
    try:
        actions.marcar_como_invalido(Driver(), {}, "x", True)
    except Exception:
        pass  # outras etapas do formulário podem falhar com doubles; só o clique importa
    assert cliques == []
