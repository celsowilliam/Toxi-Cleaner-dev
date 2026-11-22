"""Perfil do navegador do app (F1): o `PerfilApp` nasce de uma COPIA do `PerfilGarga`, em %LOCALAPPDATA%, nunca no projeto.

O original fica intocado (só leitura). Esta função NÃO é chamada na abertura do app (a cópia pode ser grande): quem precisa do
perfil a chama de forma explícita. Login continua sendo do staff (F3): copiar o perfil não digita senha nem código.
"""
from __future__ import annotations

import os
import shutil

from . import config

_IGNORAR = shutil.ignore_patterns("Singleton*", "lockfile", "*.lock", "Crashpad", "Cache", "Code Cache", "GPUCache")


def pasta_perfil_app() -> str:
    """%LOCALAPPDATA%\\ToxiGarga\\PerfilApp (validada: fora do OneDrive e do repositório)."""
    return config.recusa_onedrive_ou_repo(os.path.join(config.pasta_dados(), "PerfilApp"))


def criar_do_garga(origem: str, destino: str = None) -> str:
    """Copia `origem` (PerfilGarga) para `destino` (padrão: pasta_perfil_app()). Se o destino já existe, não copia de novo.
    Recusa destino no OneDrive ou dentro do repositório, e destino igual/dentro da origem."""
    destino = config.recusa_onedrive_ou_repo(destino or pasta_perfil_app())
    origem_real = os.path.realpath(origem)
    if not os.path.isdir(origem_real):
        raise FileNotFoundError("perfil de origem não encontrado")
    if destino == origem_real or destino.startswith(origem_real + os.sep):
        raise config.PastaInvalida("destino dentro da origem")
    if os.path.exists(destino):
        return destino
    os.makedirs(os.path.dirname(destino), exist_ok=True)
    shutil.copytree(origem_real, destino, ignore=_IGNORAR)
    return destino
