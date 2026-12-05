"""Seção `nucleo`: estado do próprio app (só leitura). Serve de exemplo do contrato e de verificação da casca."""
from __future__ import annotations

from app_unico import VERSAO, config
from toxigarga_core.seguranca import login as login_do_staff


def estado(params: dict) -> dict:
    return {"versao": VERSAO, "acoes_reais_ligadas": config.ACOES_REAIS_LIGADAS}


def login(params: dict) -> dict:
    """Alguma leitura está parada esperando o staff entrar na janela do navegador? A tela consulta enquanto lê."""
    return {"aguardando": login_do_staff.aguardando()}


ROTAS_LER = {"estado": estado, "login": login}
ROTAS_AGIR = {}
