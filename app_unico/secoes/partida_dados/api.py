"""Rotas do módulo (contrato do passo 0: funções puras `rota_x(params) -> dict`).

Nenhuma é ação real na GC/EMAC. `ROTAS_LER` só lê o banco; `importar` ESCREVE no banco do app, então fica em `ROTAS_AGIR`
(token `acao`; até o passo 8 o servidor responde 501 e não chama a função, que continua testada direto).
"""

import os

from . import importador, leitura


def _banco():
    return os.environ.get("APP_UNICO_PARTIDA_DADOS_DB") or None


def rota_importar(params):
    try:
        return {"ok": True, **importador.importar(banco=_banco())}
    except importador.DestinoInvalido as e:
        return {"ok": False, "erro": str(e)}
    except Exception as e:      # E2: só o tipo do erro, nunca a mensagem
        return {"ok": False, "erro": type(e).__name__}


def rota_contagens(params):
    try:
        return {"ok": True, "contagens": leitura.contagens(_banco())}
    except Exception as e:
        return {"ok": False, "erro": type(e).__name__}


def rota_partida(params):
    ident = str((params or {}).get("partida", ""))
    if not ident.isdigit():
        return {"ok": False, "erro": "partida_invalida"}
    try:
        b = _banco()
        return {"ok": True, "vereditos": leitura.vereditos_da_partida(ident, b),
                "rascunhos": leitura.rascunhos_da_partida(ident, b), "quadro": leitura.quadro_da_partida(ident, b)}
    except Exception as e:
        return {"ok": False, "erro": type(e).__name__}


ROTAS_LER = {"contagens": rota_contagens, "partida": rota_partida}
ROTAS_AGIR = {"importar": rota_importar}
