"""Rota de TESTE que desfaz no site uma observação ou um cartão C1 aplicados pelo próprio teste (conta do Celso).

- `preparar` (ROTAS_LER, token `ler`): valida tipo e texto, confere a chave `config.REMOCAO_DE_TESTE_LIGADA` e que há
  `admin_id` salvo; guarda um pedido de uso único. O servidor troca o `pedido` por um token `acao` (ROTAS_QUE_EMITEM_ACAO).
  Não abre navegador nem lê a GC.
- `executar` (ROTAS_AGIR, token `acao`, config.ROTAS_AGIR_LIBERADAS): mesmos campos + confirmação exata. Só então abre o
  navegador, confere a linha (texto, "Por" = o admin salvo, hoje) e clica uma vez. Ver `app_unico/remocao_teste.py`.

Ban fora. Chave desligada: 501 `acao_real_desligada` e nada é aberto. Nada de dado de jogador em log.
"""
import secrets
import threading
import time

from app_unico import config, remocao_teste
from app_unico.contrato import ErroDeRota

CONFIRMACAO = "Entendo que não pode ser desfeita"
_CAMPOS = {"tipo", "texto"}
_trava = threading.Lock()
_pedidos = {}


def _so_campos(params, campos: set) -> dict:
    if not isinstance(params, dict) or set(params) != campos:
        raise ErroDeRota(400, "campos_invalidos")
    return params


def _validar(params):
    tipo, texto = params["tipo"], params["texto"]
    if tipo not in remocao_teste.TIPOS:
        raise ErroDeRota(400, "tipo_invalido")
    return tipo, remocao_teste.validar_texto(texto)


def _ligada() -> None:
    if not (config.ACOES_REAIS_LIGADAS and config.REMOCAO_DE_TESTE_LIGADA):
        raise ErroDeRota(501, "acao_real_desligada")


def preparar(params: dict) -> dict:
    tipo, texto = _validar(_so_campos(params, _CAMPOS))
    _ligada()
    remocao_teste._admin_salvo()                       # sem admin salvo não há de quem remover
    ident = secrets.token_hex(12)
    agora = time.time()
    with _trava:
        for k in [k for k, v in _pedidos.items() if v["vence"] < agora]:
            del _pedidos[k]
        _pedidos[ident] = {"tipo": tipo, "texto": texto, "vence": agora + config.VALIDADE_S["acao"]}
    return {"pedido": ident, "tipo": tipo, "confirmacao_exigida": CONFIRMACAO}


def executar(params: dict, pedido=None) -> dict:
    _so_campos(params, _CAMPOS | {"confirmacao"})
    tipo, texto = _validar(params)
    _ligada()
    with _trava:
        guardado = _pedidos.get(str(pedido)) if pedido else None
        if guardado is None or guardado["vence"] < time.time():
            raise ErroDeRota(401, "pedido_vencido")
        if (guardado["tipo"], guardado["texto"]) != (tipo, texto):
            raise ErroDeRota(403, "pedido_diferente")
    if params["confirmacao"] != CONFIRMACAO:
        raise ErroDeRota(400, "confirmacao_ausente")
    with _trava:
        _pedidos.pop(str(pedido), None)                # uso único: nunca serve para outra remoção
    return remocao_teste.remover(tipo, texto)


ROTAS_LER = {"preparar": preparar}
ROTAS_AGIR = {"executar": executar}
