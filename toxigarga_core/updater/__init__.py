"""Atualizador do núcleo compartilhado (manifesto, SHA-256, assinatura Ed25519 opcional)."""
from .aplicar import aplicar_pendente, limpar_antigo
from .assinatura import carregar_chave_publica, verificar_manifesto
from .atualizador import EVENTO_UPDATE_DISPONIVEL, Atualizador, montar_evento_update
from .erros import (
    ErroAssinatura, ErroAtualizacao, ErroFonte, ErroIntegridade, ErroManifesto,
)
from .fontes import Fonte, FonteArquivo, FonteHttp
from .manifesto import Manifesto
from .protegidos import e_protegido
from .versao import e_mais_nova, parse_versao

__all__ = [
    "Atualizador", "EVENTO_UPDATE_DISPONIVEL", "montar_evento_update",
    "aplicar_pendente", "limpar_antigo",
    "Manifesto", "Fonte", "FonteArquivo", "FonteHttp",
    "carregar_chave_publica", "verificar_manifesto",
    "e_protegido", "e_mais_nova", "parse_versao",
    "ErroAtualizacao", "ErroManifesto", "ErroFonte", "ErroAssinatura", "ErroIntegridade",
]
