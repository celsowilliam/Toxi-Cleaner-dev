"""Comparação numérica de versões ("1.10" > "1.9")."""
from __future__ import annotations

import re
from typing import Tuple

_PADRAO = re.compile(r"^v?(\d+(?:\.\d+)*)$", re.IGNORECASE)


def parse_versao(texto: str) -> Tuple[int, ...]:
    """'1.10.2' -> (1, 10, 2). Aceita prefixo 'v'. Formato inválido -> ValueError."""
    m = _PADRAO.match(str(texto).strip())
    if not m:
        raise ValueError(f"versão inválida: {texto!r}")
    partes = [int(p) for p in m.group(1).split(".")]
    while len(partes) > 1 and partes[-1] == 0:  # 1.0 == 1.0.0
        partes.pop()
    return tuple(partes)


def e_mais_nova(candidata: str, atual: str) -> bool:
    """True só se `candidata` for estritamente maior que `atual`."""
    return parse_versao(candidata) > parse_versao(atual)
