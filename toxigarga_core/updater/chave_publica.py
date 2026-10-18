"""Chave PÚBLICA Ed25519 do canal de atualização (pública por desenho; pode ir no executável).

A chave privada NUNCA entra no repositório nem no .exe: fica offline com o dono do projeto e é
usada por ``tools/assinar_manifesto.py``. Enquanto ``CHAVE_PUBLICA`` estiver vazia, o atualizador
só funciona se a chave for informada explicitamente (e recusa tudo por padrão).
"""
from __future__ import annotations

from typing import Optional

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

# 64 caracteres hexadecimais (32 bytes). Preenchida após gerar o par com tools/gerar_chaves_update.py.
CHAVE_PUBLICA = ""


def chave_embutida() -> Optional[Ed25519PublicKey]:
    if not CHAVE_PUBLICA.strip():
        return None
    from .assinatura import carregar_chave_publica
    return carregar_chave_publica(CHAVE_PUBLICA)
