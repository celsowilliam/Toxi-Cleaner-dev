"""O login do Google acha o servidor que a conexão da equipe guardou no cofre (dados inventados)."""
from toxigarga_core.history import conta


class Cofre:
    def __init__(self, dados):
        self.dados = dados

    def ler(self, nome):
        return self.dados.get(nome)


def test_sem_endereco_no_programa_vale_o_do_cofre(monkeypatch):
    monkeypatch.setattr(conta, "servidor_equipe", lambda: None)
    cheio = Cofre({"SUPABASE_URL": "https://exemplo.invalid/", "SUPABASE_KEY": "publica"})
    assert conta.Conta(cofre=cheio, servidor=conta.servidor_equipe)._endereco() == ("https://exemplo.invalid", "publica")
    assert conta.Conta(cofre=Cofre({}), servidor=conta.servidor_equipe).configurado() is False
    inseguro = Cofre({"SUPABASE_URL": "http://exemplo.invalid", "SUPABASE_KEY": "publica"})
    assert conta.Conta(cofre=inseguro, servidor=conta.servidor_equipe).configurado() is False
    assert conta.Conta(cofre=cheio, servidor=lambda: None).configurado() is False      # servidor injetado manda
