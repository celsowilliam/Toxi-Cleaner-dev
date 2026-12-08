"""Fim de envio à planilha: sucesso só quando confirmado; falha diz onde e por quê. Nenhuma janela de verdade."""
import pytest

from app_unico import avisos_planilha as av


@pytest.fixture
def vistos(monkeypatch):
    lista = []
    monkeypatch.setattr(av, "avisar", lambda titulo, texto, icone: lista.append((titulo, texto, icone)))
    monkeypatch.setattr(av.escritas, "semana_do_report", lambda nome: {"jogadores": [1, 2, 3]})
    return lista


def job(**k):
    return {"id": "Semana 98", "inicio": 1.0, "etapa": "Concluído", "erro": None, "log": [], **k}


def rodar(vistos, fim, durante="Preenchendo os jogadores", tipo=None):
    estados = [{"atual": None, "feitas": []},
               {"atual": job(etapa="Abrindo a planilha"), "feitas": []},
               {"atual": job(etapa=durante, tipo=tipo), "feitas": []},
               {"atual": None, "feitas": [fim]}, {"atual": None, "feitas": [fim]}]
    vigia = av.Vigia(lambda: estados.pop(0))
    for _ in range(5):
        vigia.passo()
    return vistos


def test_sucesso_diz_quantos_e_avisa_uma_vez(vistos):
    [(titulo, texto, icone)] = rodar(vistos, job())
    assert titulo == "Planilha: enviado" and "3 jogadores" in texto and icone == av.OK


def test_falha_diz_onde_por_que_e_que_pode_estar_pela_metade(vistos):
    [(titulo, texto, icone)] = rodar(vistos, job(etapa="Parou com erro", erro="A aba ativa mudou"))
    assert "FALHOU" in titulo and "Preenchendo os jogadores" in texto and "aba ativa mudou" in texto.lower()
    assert "pela metade" in texto and icone == av.ERRO


def test_avisos_viram_parcial(vistos):
    [(titulo, texto, _)] = rodar(vistos, job(log=["10:00:00  Atenção: não consegui ajustar as cores"]))
    assert titulo == "Planilha: enviado com avisos" and "cores" in texto


@pytest.mark.parametrize("etapa", ["Parado por você", "Começando"])
def test_sem_concluido_nunca_diz_enviado(vistos, etapa):
    [(titulo, _, _)] = rodar(vistos, job(etapa=etapa))
    assert "enviado" not in titulo


def test_extracao_e_o_que_ja_estava_pronto_nao_avisam(vistos):
    estados = [{"atual": None, "feitas": [job()]}, {"atual": job(inicio=2.0, etapa="Lendo o Redash"), "feitas": [job()]},
               {"atual": None, "feitas": [job(inicio=2.0), job()]}]
    vigia = av.Vigia(lambda: estados.pop(0))
    for _ in range(3):
        vigia.passo()
    assert vistos == []


def test_replay_sumiu_no_meio(vistos):
    estados = [{"atual": job(etapa="Abrindo a planilha"), "feitas": []}]
    vigia = av.Vigia(lambda: estados.pop(0))
    vigia.passo()
    vigia.passo()
    assert vistos[0][0] == "Planilha: sem confirmação"
