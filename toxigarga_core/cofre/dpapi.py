"""DPAPI do Windows via ctypes (sem dependencia externa).

Protege bytes para o usuario atual do Windows: so a mesma conta, na mesma
maquina, consegue desproteger. Fora do Windows, ``disponivel()`` e False.
"""
from __future__ import annotations

import ctypes
import os
from ctypes import wintypes
from typing import Optional

CRYPTPROTECT_UI_FORBIDDEN = 0x01


class ErroDPAPI(Exception):
    pass


def disponivel() -> bool:
    return os.name == "nt" and hasattr(ctypes, "windll")


class _BLOB(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]


def _para_blob(dados: bytes):
    buf = ctypes.create_string_buffer(dados, len(dados))
    return _BLOB(len(dados), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), buf


def _de_blob(blob: _BLOB) -> bytes:
    try:
        return ctypes.string_at(blob.pbData, blob.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(blob.pbData)


def proteger(dados: bytes, entropia: Optional[bytes] = None) -> bytes:
    if not disponivel():
        raise ErroDPAPI("DPAPI indisponivel neste sistema")
    entrada, _b1 = _para_blob(dados)
    saida = _BLOB()
    ent, _b2 = _para_blob(entropia) if entropia else (None, None)
    ok = ctypes.windll.crypt32.CryptProtectData(
        ctypes.byref(entrada), None, ctypes.byref(ent) if ent else None, None, None,
        CRYPTPROTECT_UI_FORBIDDEN, ctypes.byref(saida))
    if not ok:
        raise ErroDPAPI(f"CryptProtectData falhou (erro {ctypes.GetLastError()})")
    return _de_blob(saida)


def desproteger(dados: bytes, entropia: Optional[bytes] = None) -> bytes:
    if not disponivel():
        raise ErroDPAPI("DPAPI indisponivel neste sistema")
    entrada, _b1 = _para_blob(dados)
    saida = _BLOB()
    ent, _b2 = _para_blob(entropia) if entropia else (None, None)
    ok = ctypes.windll.crypt32.CryptUnprotectData(
        ctypes.byref(entrada), None, ctypes.byref(ent) if ent else None, None, None,
        CRYPTPROTECT_UI_FORBIDDEN, ctypes.byref(saida))
    if not ok:
        raise ErroDPAPI(f"CryptUnprotectData falhou (erro {ctypes.GetLastError()})")
    return _de_blob(saida)
