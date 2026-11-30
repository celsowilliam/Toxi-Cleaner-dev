"""Limpar em lote (B4) e Quantidade máxima (F2). Ver CONTRATO_TOXI_F2_B4.md, seção "Limpar em lote".

- `planejar` (ler, só leitura): a fila que a tela vai percorrer. Não age, não grava, não lê o site ao vivo.
  Quantidade ausente/vazia = todos; inteiro 1..1000; fora disso 400 `quantidade_invalida`.
- `rodar` (ação, DESLIGADA): reservada. Responde 501 `acao_real_desligada` até a revisão do Cyber e a chave por PC.
  A execução real é feita pela tela, um report por vez, com `/api/acao/preparar` e `/api/acao/confirmar` (toxi.punir).
  Por isso o lote nunca confirma vários reports de uma vez: cada report tem a sua confirmação do staff.

Nada aqui fala com a GC, o EMAC ou a nuvem. Nenhum log leva caso, número ou dado de jogador.
"""
import logging

from app_unico.contrato import ErroDeRota
from app_unico.lote_limpar import validar_quantidade
from app_unico.secoes.caso_aberto import api as caso_aberto

log = logging.getLogger("app_unico.limpar_lote")


def _so_campos(params, campos: set) -> dict:
    if not isinstance(params, dict) or set(params) != campos:
        raise ErroDeRota(400, "campos_invalidos")
    return params


def planejar(params: dict) -> dict:
    _so_campos(params, {"quantidade_maxima"})
    quantidade = validar_quantidade(params["quantidade_maxima"])
    todos = caso_aberto.casos({})["casos"]
    abertos = [c for c in todos if c["estado"] == "ok"]
    nao_lidos = len(todos) - len(abertos)
    fila = abertos if quantidade is None else abertos[:quantidade]
    return {"quantidade_maxima": quantidade, "total": len(abertos), "nao_consegui_ler": nao_lidos,
            "fila": [{"caso": c["caso"], "numero": c["numero"], "letras": c["letras"]} for c in fila]}


def rodar(params: dict) -> dict:
    """Reservada. Valida o corpo, mas NUNCA age: a rota fica em 501 até a liberação do Cyber e a chave por PC."""
    _so_campos(params, {"quantidade_maxima"})
    validar_quantidade(params["quantidade_maxima"])
    raise ErroDeRota(501, "acao_real_desligada")


ROTAS_LER = {"planejar": planejar}
ROTAS_AGIR = {"rodar": rodar}
