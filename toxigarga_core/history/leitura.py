"""Leitura do histórico compartilhado da equipe, para a tela Histórico > Equipe.

A tabela ``historico`` continua FECHADA para a chave anon: a leitura é pela RPC ``ler_historico`` com o código da equipe
(enviado no corpo, nunca na URL). Código inválido/rotacionado vira ``SemPermissaoLeitura``; a tela explica e pede para
reconectar. Transporte injetável (testes sem rede); chave e código nunca aparecem em exceções nem no ``repr``.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from .equipe import AcessoNegado, ClienteEquipe, LimiteExcedido
from .erros import ErroPermanente, ErroTemporario
from .nuvem import Transporte

LIMITE_MAXIMO = 1000


class SemPermissaoLeitura(ErroPermanente):
    """O servidor não aceitou o código da equipe deste PC (inválido ou já rotacionado)."""


class LeitorHistorico:
    def __init__(self, url: str, chave: str, codigo: str, transporte: Optional[Transporte] = None,
                 timeout: float = 20.0) -> None:
        if not codigo:
            raise ValueError("o código da equipe é obrigatório")
        self._cliente = ClienteEquipe(url, chave, codigo, transporte=transporte, timeout=timeout)

    def __repr__(self) -> str:  # sem chave nem código
        return f"LeitorHistorico({self._cliente!r})"

    def listar(self, limite: int = 300, modulo: Optional[str] = None, desde: Optional[str] = None) -> List[Dict[str, Any]]:
        """Registros mais recentes primeiro. `desde` = instante ISO (inclusive). Cada item: dict com os campos da linha."""
        try:
            linhas = self._cliente.ler_historico(max(1, min(int(limite), LIMITE_MAXIMO)), modulo, desde)
        except AcessoNegado:
            try:
                from . import conexao
                conexao.notificar_revogado()
            except Exception:
                pass
            raise SemPermissaoLeitura("o código da equipe não foi aceito pelo servidor") from None
        except LimiteExcedido:
            raise ErroTemporario("limite de leituras do servidor; tente de novo em instantes") from None
        return [l for l in linhas if isinstance(l, dict)]
