import json
import pytest

from app_unico.contrato import ErroDeRota
from app_unico.secoes.replay import racismo


@pytest.fixture
def arq(tmp_path, monkeypatch):
    f = tmp_path / "racismo_sem_prova.json"
    monkeypatch.setattr(racismo, "_arquivo", lambda: str(f))
    f.write_text(json.dumps([{"numero": "188200", "partida": "28442655", "reportado": "747026", "checado": False},
                             {"numero": "x1", "partida": "1"}, {"numero": "188201", "partida": ""}]), encoding="utf-8")
    return f


def test_lista_ignora_linha_estranha(arq):
    assert [x["numero"] for x in racismo.rota_racismo_lista({})["itens"]] == ["188200", "188201"]


def test_marcar_checado_grava(arq):
    racismo.rota_racismo_marcar({"numero": "188200", "checado": True})
    assert json.loads(arq.read_text(encoding="utf-8"))[0]["checado"] is True


def test_baixar_chama_o_gerar_sem_transcrever(arq, monkeypatch):
    visto = []
    monkeypatch.setattr(racismo.motor, "mandar", lambda nome, corpo: visto.append((nome, corpo)))
    racismo.rota_racismo_baixar({"numero": "188200"})
    assert visto == [("gerar", {"ids": "28442655", "alvo": "747026", "modelo": "large-v3-turbo", "abrir": False, "so_alvo": True})]
    assert racismo.rota_racismo_lista({})["itens"][0]["baixada"] is True


def test_baixar_sem_partida_recusa(arq, monkeypatch):
    monkeypatch.setattr(racismo.motor, "mandar", lambda *a: pytest.fail("não podia chamar"))
    with pytest.raises(ErroDeRota):
        racismo.rota_racismo_baixar({"numero": "188201"})


def test_numero_fora_da_lista_e_campo_extra(arq):
    with pytest.raises(ErroDeRota):
        racismo.rota_racismo_marcar({"numero": "999", "checado": True})
    with pytest.raises(ErroDeRota):
        racismo.rota_racismo_marcar({"numero": "188200", "checado": True, "x": 1})
