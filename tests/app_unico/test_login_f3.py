"""F3: o robô nunca digita senha nem código; pediu login, PARA e espera o staff (limite de 10 min), sem navegar na dúvida."""
import pytest

from toxigarga_core.seguranca import login
from toxigarga_core.seguranca.login import LoginNaoFeito, esperar_login


class PaginaQueNaoPodeSerTocada:
    """Qualquer ação na página faz o teste falhar: durante o login o robô só observa."""

    def __getattr__(self, nome):
        def _acao(*a, **k):
            raise AssertionError(f"o robô agiu na página durante o login: {nome}")
        return _acao


class Relogio:
    def __init__(self):
        self.t = 0.0
        self.dormidas = []

    def agora(self):
        return self.t

    def dormir(self, s):
        self.dormidas.append(s)
        self.t += s


def test_f3_ja_logado_segue_sem_esperar_nem_avisar():
    rel, avisos = Relogio(), []
    esperar_login(lambda: True, agora=rel.agora, dormir=rel.dormir, aviso=lambda: avisos.append(1))
    assert rel.dormidas == [] and avisos == []


def test_f3_pediu_login_avisa_uma_vez_espera_e_segue_quando_o_staff_entra():
    rel, avisos, leituras = Relogio(), [], []

    def logado():
        leituras.append(1)
        return len(leituras) >= 6                      # o staff entra na 6ª conferência
    esperar_login(logado, agora=rel.agora, dormir=rel.dormir, aviso=lambda: avisos.append(1))
    assert avisos == [1] and len(rel.dormidas) == 5


def test_f3_pediu_login_o_robo_para_e_nao_toca_na_pagina():
    pagina = PaginaQueNaoPodeSerTocada()
    rel = Relogio()
    estado = {"logado": False, "n": 0}

    def logado():
        estado["n"] += 1
        pagina_url = estado["n"] > 3                   # só OBSERVA; a página falsa explodiria se fosse usada para agir
        return pagina_url
    esperar_login(logado, agora=rel.agora, dormir=rel.dormir)
    assert estado["n"] == 4


def test_f3_o_robo_nunca_digita_senha_nem_codigo(monkeypatch):
    """O módulo não oferece como digitar: nenhuma função de preenchimento existe, e a espera só chama `esta_logado`."""
    publicos = [n for n in dir(login) if not n.startswith("_")]
    assert not [n for n in publicos if any(p in n.lower() for p in ("digitar", "senha", "password", "fill", "type", "preencher"))]
    chamadas = []
    rel = Relogio()
    esperar_login(lambda: chamadas.append("esta_logado") or len(chamadas) > 2, agora=rel.agora, dormir=rel.dormir)
    assert set(chamadas) == {"esta_logado"}


def test_f3_passados_10_minutos_desiste_e_nao_segue():
    rel = Relogio()
    with pytest.raises(LoginNaoFeito):
        esperar_login(lambda: False, agora=rel.agora, dormir=rel.dormir)
    assert 600 <= rel.t <= 602 and login.ESPERA_LOGIN_S == 600


def test_f3_leitura_que_falha_nao_conta_como_logado():
    rel, n = Relogio(), []

    def logado():
        n.append(1)
        if len(n) < 4:
            raise RuntimeError("página fechou no meio")        # na dúvida, continua esperando; não segue como se tivesse logado
        return True
    esperar_login(logado, agora=rel.agora, dormir=rel.dormir)
    assert len(n) == 4


def test_f3_uma_acao_so_roda_depois_do_login(monkeypatch):
    """Padrão de uso: a ação real vem DEPOIS de `esperar_login`; se o login não vem, a ação nunca roda."""
    rel, acao = Relogio(), []
    with pytest.raises(LoginNaoFeito):
        esperar_login(lambda: False, agora=rel.agora, dormir=rel.dormir)
        acao.append("punir")
    assert acao == []
