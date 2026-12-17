"""O app diz ao Replay se o Modo Fantasma está ligado (a janela do Chrome dele abre fora da tela, salvo para entrar)."""
from app_unico import replay_servidor
from app_unico.secoes.config_garga import api as config_garga


def test_segue_a_configuracao(monkeypatch):
    monkeypatch.setattr(config_garga, "_prefs", lambda: {"invisivel": False})
    assert replay_servidor._modo_fantasma() is False
    monkeypatch.setattr(config_garga, "_prefs", lambda: {"invisivel": True})
    assert replay_servidor._modo_fantasma() is True


def test_sem_conseguir_ler_fica_ligado(monkeypatch):
    def quebra():
        raise OSError("sem acesso")
    monkeypatch.setattr(config_garga, "_prefs", quebra)
    assert replay_servidor._modo_fantasma() is True
