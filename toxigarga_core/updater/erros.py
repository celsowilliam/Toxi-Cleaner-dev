"""Erros do atualizador. Todos derivam de ErroAtualizacao: o app antigo fica intacto."""


class ErroAtualizacao(Exception):
    pass


class ErroManifesto(ErroAtualizacao):
    pass


class ErroFonte(ErroAtualizacao):
    pass


class ErroAssinatura(ErroAtualizacao):
    pass


class ErroIntegridade(ErroAtualizacao):
    """Tamanho ou SHA-256 do artefato diferente do manifesto (download truncado/adulterado)."""
