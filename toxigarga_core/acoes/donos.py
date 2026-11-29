"""Quem aplica cada tipo de ação real: o Clássico OU o app novo, nunca os dois (REPAGINACAO_PROPOSTA.md, seção 4).

Um valor só por tipo. Hoje TODOS são do Clássico. Antes de trocar um para "novo" (passo 8c, depois da revisão do Cyber),
o caminho antigo daquele tipo tem de passar a consultar `quem_aplica` e recusar: o Clássico ainda NÃO consulta este módulo.
"""
from types import MappingProxyType

CLASSICO, NOVO = "classico", "novo"

DONOS = MappingProxyType({
    "toxi.punir": CLASSICO,
    "toxi.resultado": CLASSICO,        # a Limpeza (Inválido automático) tem dono próprio
    "toxi.devolver_rp": CLASSICO,
    "garga.punir": CLASSICO,
    "smurf.punir": CLASSICO,
})


def quem_aplica(tipo: str) -> str:
    """Tipo desconhecido é do Clássico: o app novo nunca assume o que não foi declarado."""
    return DONOS.get(tipo, CLASSICO)
