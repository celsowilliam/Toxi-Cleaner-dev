"""Cifra local (Fernet) com chave existente do Garga ou chave nova protegida por DPAPI."""
from . import dpapi
from .segredos import CofreSegredos, ErroSegredos
from .cifra import CABECALHO_DPAPI, Cofre, ErroDecifrar, caminho_chave_garga

__all__ = ["CofreSegredos", "ErroSegredos", "CABECALHO_DPAPI", "Cofre", "ErroDecifrar", "caminho_chave_garga", "dpapi"]
