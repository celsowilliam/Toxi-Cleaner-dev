"""Falha dentro do andamento (resposta 200) ganha o aviso central; escrita nunca afirma que não gravou."""
import importlib
import inspect

from app_unico import falhas_fundo, servidor


def _falha(secao, rota, resposta):
    return falhas_fundo.anexar(secao, rota, resposta).get("falha")


def test_cada_rota_da_tabela_existe():
    for secao, rota in falhas_fundo.LEITORES:
        api = importlib.import_module(f"app_unico.secoes.{secao}.api")
        assert rota in {**api.ROTAS_LER, **getattr(api, "ROTAS_LOCAIS", {})}, (secao, rota)


def test_leituras_com_erro():
    casos = (("ferramentas_scanner", "estado", {"estado": "erro", "codigo": "navegador_fechado", "mensagem": "fechou"}),
             ("smurf", "pares_estado", {"estado": "erro", "mensagem": "EMAC fora"}),
             ("smurf", "par_estado", {"estado": "erro"}), ("smurf", "jogo_estado", {"estado": "erro"}),
             ("partida_dados", "importacao", {"ok": True, "situacao": "falhou"}),
             ("replay", "estado", {"atual": None, "feitas": [{"id": "123456", "erro": "Falhou."}]}),
             ("replay", "chat_partida", {"estado": "erro", "msg": "x"}),
             ("replay", "smurf_estado", {"comparacoes": [{"perfis": [{"letra": "A", "estado": "erro"}]}]}),
             ("smurf_voz", "estado", {"comparacao": {"perfis": [{"letra": "B", "partidas": [{"lobby": "9", "estado": "erro"}]}]}}),
             ("devolver_rp", "estado", {"fase": "erro", "erro": "Partida não encontrada na GC."}))
    for secao, rota, resposta in casos:
        falha = _falha(secao, rota, resposta)
        assert falha and falha["gravou"] is False and falha["por_que"] and falha["fazer"], (secao, rota)


def test_escrita_nunca_jura_que_nao_gravou():
    for secao, rota, resposta in (("punir", "andamento", {"estado": "erro"}), ("replay", "andamento", {"estado": "erro"}),
                                  ("devolver_rp", "estado", {"fase": "incerta", "erro": "x"})):
        assert _falha(secao, rota, resposta)["gravou"] is None


def test_sem_erro_ou_formato_estranho_nao_muda_a_resposta():
    for secao, rota, resposta in (("punir", "andamento", {"estado": "feito"}), ("replay", "estado", {"feitas": ["x"]}),
                                  ("outra", "estado", {"estado": "erro"})):
        assert falhas_fundo.anexar(secao, rota, resposta) is resposta


def test_o_servidor_usa_o_anexo():
    assert "falhas_fundo.anexar(secao, nome" in inspect.getsource(servidor)
