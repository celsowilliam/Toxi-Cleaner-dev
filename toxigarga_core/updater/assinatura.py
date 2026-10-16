"""Verificação Ed25519 do manifesto. Só chave PÚBLICA; nenhuma privada vive aqui."""
from __future__ import annotations

import base64
import binascii
from typing import Union

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from .erros import ErroAssinatura
from .manifesto import Manifesto

ChavePublica = Union[bytes, str, Ed25519PublicKey]


def carregar_chave_publica(chave: ChavePublica) -> Ed25519PublicKey:
    """Aceita Ed25519PublicKey, 32 bytes brutos, ou texto em hexadecimal/base64."""
    if isinstance(chave, Ed25519PublicKey):
        return chave
    try:
        if isinstance(chave, str):
            texto = chave.strip()
            try:
                bruto = bytes.fromhex(texto)
            except ValueError:
                bruto = base64.b64decode(texto, validate=True)
        else:
            bruto = bytes(chave)
        return Ed25519PublicKey.from_public_bytes(bruto)
    except (ValueError, binascii.Error, TypeError) as e:
        raise ErroAssinatura(f"chave pública inválida: {e}") from None


def verificar_manifesto(manifesto: Manifesto, chave: ChavePublica) -> None:
    """Levanta ErroAssinatura se faltar assinatura ou se ela não bater com a chave."""
    if not manifesto.assinatura:
        raise ErroAssinatura("manifesto sem assinatura")
    publica = carregar_chave_publica(chave)
    try:
        sig = base64.b64decode(manifesto.assinatura, validate=True)
    except (binascii.Error, ValueError):
        raise ErroAssinatura("assinatura não é base64 válido") from None
    try:
        publica.verify(sig, manifesto.dados_assinados())
    except InvalidSignature:
        raise ErroAssinatura("assinatura inválida") from None
