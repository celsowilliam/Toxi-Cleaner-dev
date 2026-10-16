"""Arquivos e pastas que o atualizador NUNCA toca (dados e segredos do usuário)."""
from __future__ import annotations

import fnmatch
from pathlib import Path
from typing import Union

from .erros import ErroAtualizacao

PADROES_PROTEGIDOS = (
    ".env", ".env.*", "*.key", "credenciais.py", "credentials*.json",
    "preferencias_user.json", "browser_profile*", "PerfilGarga*",
    "logs", "resumos", "*.log", "*.csv", "*.db", "config.json",
)


def e_protegido(caminho: Union[str, Path]) -> bool:
    """True se qualquer parte do caminho casar com um padrão protegido."""
    return any(
        fnmatch.fnmatch(parte.lower(), padrao.lower())
        for parte in Path(caminho).parts
        for padrao in PADROES_PROTEGIDOS
    )


def exigir_nao_protegido(caminho: Union[str, Path]) -> None:
    # Só o nome final: a pasta onde o app mora pode ter qualquer nome.
    if e_protegido(Path(caminho).name):
        raise ErroAtualizacao(f"o atualizador não pode gravar em arquivo protegido: {Path(caminho).name}")
