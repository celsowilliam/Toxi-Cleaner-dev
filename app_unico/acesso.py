"""O portão por pessoa deste app. DESLIGADO (`config.BLOQUEIO_POR_PESSOA_LIGADO`): sem a chave, nada é consultado.

Ligado: cada rota de uma função exige a permissão da pessoa logada. Ação real consulta o servidor na hora (sem rede,
nega); leitura aceita a resposta guardada por até 12 h. A regra dos DADOS vale no servidor (0009); aqui é a do que roda
neste PC.
"""
from __future__ import annotations

from app_unico import config
from app_unico.contrato import ErroDeRota
from toxigarga_core.acoes.registro import pendencias
from toxigarga_core.history import conta as contas

# seção -> função que ela exige ("" = livre: o próprio login, configurações e leitura do estado do app)
SECOES = {
    "nucleo": "", "atualizacao": "", "conta": "", "config_toxi": "", "config_garga": "", "historico": "", "acoes_pendentes": "",
    "limpar_toxi": "limpar_toxi", "limpar_lote": "limpar_toxi", "toxicidade_dia": "limpar_toxi", "report_vivo": "limpar_toxi",
    "caso_aberto": "limpar_toxi", "punir": "punir", "remocao_teste": "punir", "devolver_rp": "devolver_rp",
    "replay": "replay_gc", "partida": "replay_gc", "partida_dados": "replay_gc", "historico_replay": "replay_gc",
    "ferramentas_replay": "replay_gc", "reports_semana": "report_jogo",
    "smurf": "emac", "smurf_voz": "emac", "ferramentas_scanner": "emac",
}
# o começo do tipo de `/api/acao/*` -> função
TIPOS = {"toxi.punir": "punir", "toxi.resultado": "limpar_toxi", "toxi.devolver_rp": "devolver_rp", "garga.": "punir",
         "smurf.": "punir", "emac.": "emac", "replay.": "replay_gc"}


def _do_tipo(tipo: str):
    return next((f for comeco, f in TIPOS.items() if tipo.startswith(comeco)), None)


def _tipo_da_pendencia(ident) -> str:
    """O tipo da ação "incerta" que se quer resolver; "" se não achar (negado)."""
    try:
        return next((str(p["tipo"]) for p in pendencias() if p["id"] == ident), "")
    except Exception:
        return ""


def funcao_da_rota(secao: str, corpo: dict):
    """A função exigida, "" se livre, None se desconhecida (negada)."""
    if secao == "acao":
        tipo = str(corpo.get("tipo") or "")
        if tipo == "registro.resolver":            # resolver libera repetir: pede a mesma função da ação original
            tipo = _tipo_da_pendencia(corpo.get("id"))
        return _do_tipo(tipo)
    return SECOES.get(secao)


def exigir(secao: str, nome: str, corpo: dict, escopo: str, conta=None) -> None:
    if not config.BLOQUEIO_POR_PESSOA_LIGADO:
        return
    funcao = funcao_da_rota(secao, corpo)
    if funcao == "":
        return
    real = secao == "acao" or escopo in ("agir", "local") or (secao, nome) in config.ROTAS_QUE_EMITEM_ACAO
    conta = conta or contas._ativa
    visto = conta.acesso(ao_vivo=real) if conta else None
    if funcao is None or not visto or funcao not in (visto.get("funcoes") or []):
        raise ErroDeRota(403, "sem_permissao")
