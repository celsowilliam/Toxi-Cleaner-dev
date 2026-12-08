from app_unico import pedido_veredito as pv
from app_unico.secoes.replay import api


def test_pedido_e_entregue_a_tela_uma_vez(monkeypatch):
    frente = []
    monkeypatch.setattr(pv, "perguntar", lambda: {"acao": "abrir", "alvo": "100001:200002"})
    monkeypatch.setattr(pv, "trazer_para_frente", lambda: frente.append(1))
    assert pv.uma_volta() and frente == [1]
    p = api.ROTAS_LER["pedido_veredito"]({})["pedido"]
    assert p["alvo"] == "100001:200002" and p["n"] > 0
    assert api.ROTAS_LER["pedido_veredito"]({})["pedido"] is None


def test_sem_pedido_a_janela_nao_se_mexe(monkeypatch):
    frente = []
    monkeypatch.setattr(pv, "perguntar", lambda: None)
    monkeypatch.setattr(pv, "trazer_para_frente", lambda: frente.append(1))
    assert not pv.uma_volta() and not frente and pv.tirar() is None


def test_replay_fechado_nao_levanta(monkeypatch):
    monkeypatch.setattr(pv.motor, "porta", lambda: 1)
    assert pv.perguntar() is None
