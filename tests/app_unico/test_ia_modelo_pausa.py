"""Modelo da IA que falhou fica de lado por um tempo: o robô não espera o tempo limite em todo report."""
import types

from modulos.toxi.bot import ia_validator as ia


class _Cliente:
    chamadas = []

    def __init__(self, *a, **k):
        self.models = self

    def generate_content(self, model, contents, config):
        _Cliente.chamadas.append(model)
        if model == "ruim":
            raise RuntimeError("504 DEADLINE_EXCEEDED")
        return types.SimpleNamespace(text='{"decisao": "VALIDO_POR_TOXICIDADE", "motivo": "x"}')


def _prepara(monkeypatch):
    _Cliente.chamadas = []
    ia._fora_ate.clear()
    monkeypatch.setattr(ia, "GEMINI_API_KEY", "k")
    monkeypatch.setattr(ia, "MODELO", "ruim")
    monkeypatch.setattr(ia, "MODELOS_RESERVA", ("bom",))
    monkeypatch.setattr(ia.genai, "Client", _Cliente)


def test_modelo_com_erro_nao_e_tentado_de_novo_logo(monkeypatch):
    _prepara(monkeypatch)
    assert ia.audit_smurf_hack_report("Hack", "x")["decisao"] == "VALIDO_POR_TOXICIDADE"
    assert ia.audit_smurf_hack_report("Hack", "y")["decisao"] == "VALIDO_POR_TOXICIDADE"
    assert _Cliente.chamadas == ["ruim", "bom", "bom"]          # o segundo report foi direto ao reserva


def test_depois_da_pausa_tenta_o_principal_de_novo(monkeypatch):
    _prepara(monkeypatch)
    ia.audit_smurf_hack_report("Hack", "x")
    ia._fora_ate["ruim"] = 0
    ia.audit_smurf_hack_report("Hack", "y")
    assert _Cliente.chamadas == ["ruim", "bom", "ruim", "bom"]


def test_todos_de_lado_tenta_todos_e_nunca_fica_sem_tentar(monkeypatch):
    _prepara(monkeypatch)
    monkeypatch.setattr(ia, "MODELOS_RESERVA", ())
    r = ia.audit_smurf_hack_report("Hack", "x")
    r2 = ia.audit_smurf_hack_report("Hack", "y")
    assert r["decisao"] == r2["decisao"] == "INDISPONIVEL"
    assert _Cliente.chamadas == ["ruim", "ruim"]
