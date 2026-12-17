"""Os nicks da análise são lidos antes de o staff abrir o report (dados inventados, sem navegador)."""
from app_unico import guardados, leitura_report
from app_unico.secoes.limpar_toxi import api


def test_le_de_dois_em_dois_e_guarda(monkeypatch):
    guardado, pedidos = {}, []
    monkeypatch.setattr(api.time, "sleep", lambda s: None)
    monkeypatch.setattr(guardados, "nicks", lambda ids: {i: guardado[i] for i in ids if i in guardado})
    monkeypatch.setattr(guardados, "guardar_nicks", guardado.update)
    monkeypatch.setattr(leitura_report, "ler_nicks", lambda ids: pedidos.append(list(ids)) or {i: "n" + i for i in ids})
    api._ler_nomes({"1": {"registro": {"jogadores": [{"id": "11"}, {"id": "22"}], "reportante": "33"}},
                    "2": {"registro": {"jogadores": [{"id": "11"}], "reportante": ""}}})
    assert pedidos == [["11", "22"], ["33"]] and set(guardado) == {"11", "22", "33"}
