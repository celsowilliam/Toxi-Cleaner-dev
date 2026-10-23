"""Erros do envio do historico. As mensagens nunca incluem chaves nem cabecalhos."""


class ErroEnvio(Exception):
    """Falha ao enviar; os registros continuam pendentes na fila local."""


class ErroTemporario(ErroEnvio):
    """Rede fora, timeout, 408/425/429 ou 5xx: vale tentar de novo depois."""


class ErroPermanente(ErroEnvio):
    """Credencial/politica recusada (401/403/404...): nao adianta repetir agora."""
