"""Cliente da equipe: ultimo_dia_limpo (migration 0007). Transporte FALSO: nenhuma rede."""
import json

from toxigarga_core.history.equipe import ClienteEquipe

URL = "https://exemplo.invalid/rest/v1/"


def _cliente(resposta):
    chamadas = []

    def transporte(metodo, url, cabecalhos, corpo, timeout):
        chamadas.append((metodo, url, json.loads(corpo.decode("utf-8"))))
        return 200, json.dumps(resposta)

    cliente = ClienteEquipe(URL, "CHAVE-FALSA", "CODIGO-FALSO", transporte=transporte)
    return cliente, chamadas


def test_chama_a_rpc_so_com_o_codigo_da_equipe_e_devolve_o_resultado():
    cliente, chamadas = _cliente({"ok": True, "limpo": True, "dia": "2026-11-29", "por": "Celso", "quando": None})
    r = cliente.ultimo_dia_limpo()
    assert r == {"limpo": True, "dia": "2026-11-29", "por": "Celso", "quando": None}
    metodo, url, corpo = chamadas[0]
    assert metodo == "POST" and url.endswith("ultimo_dia_limpo")
    assert corpo == {"p_codigo": "CODIGO-FALSO"}, "sem gcid e sem nome: a leitura é só da equipe"


def test_sem_limpeza_completa_a_nuvem_responde_limpo_falso():
    cliente, _ = _cliente({"ok": True, "limpo": False})
    assert cliente.ultimo_dia_limpo() == {"limpo": False}
