"""Monta o alvo de uma ação a partir de um caso salvo, aprovado ou em Revisão manual (G1). Fica fora de `secoes/`: a seção é só leitura e não
importa o fluxo de ações. Nenhum fluxo do app usa isto ainda (só os testes).

Recusa: caso que a limpeza já encerrou (nem aprovado, nem em "Revisão manual"), letra que o caso não tem, jogador sem ID numérico e ID repetido. A ficha salva
não vale como leitura ao vivo: sem `lida_em` de uma leitura do site, o fluxo recusa por `ficha_velha`.
"""
from __future__ import annotations

import re
from typing import Tuple

from .acoes_fluxo import Pedido
from .contrato import ErroDeRota
from .secoes.caso_aberto import api as casos
from .secoes.report_vivo import api as vivo

_NUMERO = re.compile(r"[0-9]+")


def montar_do_caso(caso: str, decisao: str, letras: Tuple[str, ...], lida_em: float = 0.0) -> Pedido:
    item = vivo.achar(caso)                                     # 404 se a limpeza já encerrou o report
    numero = str(item.get("id", ""))
    jogadores = casos._jogadores(item)
    if not _NUMERO.fullmatch(numero) or not 1 <= len(jogadores) <= len(casos.LETRAS):
        raise ErroDeRota(409, "caso_nao_consegui_ler")
    todos = [str(j.get("id") or "").strip() for j in jogadores]
    contas = {}
    for letra in letras:
        posicao = casos.LETRAS.find(letra) if len(letra) == 1 else -1
        if not 0 <= posicao < len(jogadores):
            raise ErroDeRota(400, "letra_invalida")
        if not _NUMERO.fullmatch(todos[posicao]):
            raise ErroDeRota(409, "jogador_sem_id")
        if todos.count(todos[posicao]) > 1:                     # duas letras com a mesma conta: a ficha está errada
            raise ErroDeRota(409, "jogador_repetido")
        contas[letra] = todos[posicao]
    return Pedido(numero, contas, {"numero": numero, "letras": sorted(contas)}, lida_em)
