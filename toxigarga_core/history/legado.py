"""Adaptador SOMENTE LEITURA do garga_history.json atual do Garga.

Formato antigo: lista de {id, tipo, status, data "dd/mm/AAAA HH:MM:SS"}.
Nunca grava no arquivo de origem (nem a copia .corrompido.bak).
Os ids dos registros convertidos sao deterministicos (uuid5), entao importar
duas vezes nao duplica.
"""
from __future__ import annotations

import logging
import os
import uuid
from datetime import datetime
from typing import Any, List

from ..secrets import Cofre
from .registro import Registro

log = logging.getLogger("toxigarga.history")

_NAMESPACE = uuid.UUID("6f1d4c7e-2b0a-4f43-9a55-0d5a4b1c7e10")
_FORMATOS_DATA = ("%d/%m/%Y %H:%M:%S", "%Y-%m-%d %H:%M:%S")


def _parse_data(texto: Any) -> datetime:
    for fmt in _FORMATOS_DATA:
        try:
            return datetime.strptime(str(texto), fmt)  # ingenuo = hora local
        except ValueError:
            continue
    return datetime.now()


def converter_item_garga(item: dict, admin_id: str = "", app_versao: str = "") -> Registro:
    chave = "|".join(str(item.get(k, "")) for k in ("id", "tipo", "status", "data"))
    return Registro(
        id=str(uuid.uuid5(_NAMESPACE, chave)),
        modulo="garga",
        tipo=str(item.get("tipo") or "registro"),
        admin_id=admin_id,
        alvo=str(item.get("id", "")),
        payload={"status": item.get("status", ""), "data_original": item.get("data", ""),
                 "origem": "garga_history.json"},
        criado_em=_parse_data(item.get("data")),
        app_versao=app_versao,
    )


def ler_historico_garga(caminho: os.PathLike, cofre: Cofre, admin_id: str = "",
                        app_versao: str = "") -> List[Registro]:
    """Le o garga_history.json (cifrado ou legado em claro) sem modificar nada."""
    dados = cofre.carregar_arquivo(caminho, [], copiar_se_corrompido=False)
    if not isinstance(dados, list):
        log.warning("garga_history.json com formato inesperado; ignorado")
        return []
    registros = []
    for item in dados:
        try:
            registros.append(converter_item_garga(item, admin_id, app_versao))
        except Exception:
            log.exception("Item de historico do Garga ignorado")
    return registros
