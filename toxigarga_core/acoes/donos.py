"""Quem aplica cada tipo de ação real: o Clássico OU o app novo, nunca os dois (REPAGINACAO_PROPOSTA.md, seção 4).

`DONOS` é o padrão (todos do Clássico). Um tipo em `PODE_SER_DO_APP` muda de dono POR PC, no registro; só entra nessa
lista depois que o caminho antigo daquele tipo consulta a trava (`classico.Trava`).
"""
from types import MappingProxyType

CLASSICO, NOVO = "classico", "novo"

DONOS = MappingProxyType({
    "toxi.punir": CLASSICO,
    "toxi.resultado": CLASSICO,        # a Limpeza (Inválido automático) tem dono próprio
    "toxi.devolver_rp": CLASSICO,
    "garga.punir": CLASSICO,
    "smurf.punir": CLASSICO,
    "garga.placar": CLASSICO,          # Corrigir número do placar (local e nuvem)
    "garga.planilha": CLASSICO,        # Enviar para a planilha
    "emac.marcar": CLASSICO,           # Sim/Não do par no EMAC
    "replay.planilha": CLASSICO,       # gravar a semana na planilha
    "replay.drive": CLASSICO,          # provas e áudio no Drive
    "replay.apagar": CLASSICO,         # excluir demos, áudio e comparação
})


# Passo 8c: tipos que o app novo PODE assumir. Quem decide em cada PC é o `registro.db` (`RegistroAcoes.definir_dono`):
# sem "novo" gravado lá, continua do Clássico. `DONOS` segue "classico" para o Clássico consultar o registro, e não
# recusar em todo PC.
# Ligados no código em 30/11/2026 (ordem do Celso): punição do Garga e do Smurf, escritas do Garga, Marcar no EMAC e
# Replay; depois o Resultado do report (decisão 19). `toxi.devolver_rp` segue fora.
PODE_SER_DO_APP = frozenset({
    "toxi.punir", "toxi.resultado", "garga.punir", "smurf.punir", "garga.placar", "garga.planilha", "emac.marcar",
    "replay.planilha", "replay.drive", "replay.apagar",
})


# Passam ao app SÓ pelo nome (`--chave toxi.devolver_rp app`): "todos" não os leva, e não usam o fluxo de /api/acao
# (o Devolver RP tem as rotas próprias, secoes/devolver_rp). "todos classico" os traz de volta.
SO_PELO_NOME = frozenset({"toxi.devolver_rp"})


def quem_aplica(tipo: str) -> str:
    """Tipo desconhecido é do Clássico: o app novo nunca assume o que não foi declarado."""
    return DONOS.get(tipo, CLASSICO)
