"""Seção `nucleo`: estado do próprio app (só leitura). Serve de exemplo do contrato e de verificação da casca."""
from __future__ import annotations

from app_unico import VERSAO, config


def estado(params: dict) -> dict:
    return {"versao": VERSAO, "acoes_reais_ligadas": config.ACOES_REAIS_LIGADAS}


ROTAS_LER = {"estado": estado}
ROTAS_AGIR = {}
