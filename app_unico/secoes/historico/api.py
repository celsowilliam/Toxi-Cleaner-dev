"""Seção Histórico do app único (passo 3): SÓ LEITURA, sem ação real.

Reaproveita por import (sem reescrever regra):
- Reports GC (contagens por período): `modulos/toxi/bot/estatisticas.py` (serie_periodo, resumo_serie).
- Limpezas por dia: `modulos/toxi/limpezas_por_dia.py` (dias, do_dia, status_do_item).
- Equipe: `modulos/garga/historico_equipe.py` (descrever, filtrar) sobre o `LeitorHistorico` do toxigarga_core.
- Placar: só a leitura do cliente da equipe. A escrita do placar fica fora desta seção.

Nada sobe para o Supabase. A tabela segue fechada: a leitura é pela RPC com o código da equipe, que vem do cofre.
As fontes (base dos reports, itens das limpezas, leitor e cliente da equipe) são injetadas por `definir_fontes`,
o que deixa os testes com dados falsos e mantém o caminho real fora deste módulo. Sem fonte: 503 `fonte_indisponivel`.

Regra de privacidade: a resposta só leva o que a tela mostra, e nada disso vai para log (só o tipo do erro).
O KPI de "Revisão manual" do passo 3 NÃO está aqui: espera a decisão do Celso.
"""
import logging
import re
from typing import Any, Callable, Dict, Optional

from app_unico.contrato import ErroDeRota
from modulos.garga import historico_equipe
from modulos.toxi import limpezas_por_dia
from modulos.toxi.bot import estatisticas
from toxigarga_core.history.erros import ErroTemporario
from toxigarga_core.history.leitura import SemPermissaoLeitura

log = logging.getLogger("app_unico.historico")

_DATA_BR = re.compile(r"^\d{2}/\d{2}/\d{4}$")
_DATA_ISO = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_PERIODOS = {p for p, _ in estatisticas.PERIODOS}
_ACOES = {"todos", "ban", "cartao", "observacao", "alerta"}

_fontes: Dict[str, Optional[Callable[..., Any]]] = {
    "base_gc": None,          # () -> estatisticas.Base
    "itens_gc": None,         # () -> lista de itens de reports_salvos (limpezas)
    "criar_leitor": None,     # () -> LeitorHistorico ou None (sem conexão com a equipe)
    "criar_cliente": None,    # () -> ClienteEquipe ou None (para o placar)
}


def definir_fontes(**fontes: Callable[..., Any]) -> None:
    """Liga as fontes reais (no servidor) ou falsas (nos testes). Chaves desconhecidas são recusadas."""
    for chave, valor in fontes.items():
        if chave not in _fontes:
            raise ValueError("fonte desconhecida")
        _fontes[chave] = valor


def _fonte(nome: str) -> Callable[..., Any]:
    fn = _fontes.get(nome)
    if fn is None:
        raise ErroDeRota(503, "fonte_indisponivel")
    return fn


# ------------------------------------------------------------------ Reports GC (contagens)
def reports_gc(params: dict) -> dict:
    periodo = str(params.get("periodo") or "mes")
    if periodo not in _PERIODOS:
        raise ErroDeRota(400, "periodo_invalido")
    grupos = [g for g, _r, _d in estatisticas.GRUPOS]
    base = _fonte("base_gc")()
    serie = estatisticas.serie_periodo(base.unicos, periodo)
    resumo = estatisticas.resumo_serie(serie, set(grupos))
    return {
        "periodo": periodo,
        "grupos": [{"chave": g, "rotulo": r} for g, r, _d in estatisticas.GRUPOS],
        "kpis": {k: resumo[k] for k in ("total", "media", "pico_valor", "pico_rotulo", "aprovados", "por_grupo")},
        "barras": [{"rotulo": rotulo, "grupos": {g: int(grupos_.get(g, 0)) for g in grupos}} for rotulo, grupos_ in serie],
    }


# ------------------------------------------------------------------ Limpezas por dia
def limpezas_dias(params: dict) -> dict:
    itens = _fonte("itens_gc")() or []
    data = params.get("data")
    if data is None:
        return {"dias": [{"data": d, "quantidade": n} for d, n in limpezas_por_dia.dias(itens)]}
    if not isinstance(data, str) or not _DATA_BR.match(data):
        raise ErroDeRota(400, "data_invalida")
    saida = []
    for item in limpezas_por_dia.do_dia(itens, data):
        status, motivo = limpezas_por_dia.status_do_item(item)
        saida.append({"id": str(item.get("id", "")), "data_report": data, "status": status, "motivo": motivo})
    return {"data": data, "reports": saida}


# ------------------------------------------------------------------ Equipe (leitura)
def equipe(params: dict) -> dict:
    acao = str(params.get("acao") or "todos")
    if acao not in _ACOES:
        raise ErroDeRota(400, "acao_invalida")
    try:
        limite = int(params.get("limite", 300))
    except (TypeError, ValueError):
        raise ErroDeRota(400, "limite_invalido") from None
    if not 1 <= limite <= 1000:
        raise ErroDeRota(400, "limite_invalido")
    leitor = _fonte("criar_leitor")()
    if leitor is None:
        raise ErroDeRota(409, "equipe_nao_conectada")
    try:
        registros = leitor.listar(limite=limite)
    except SemPermissaoLeitura:
        raise ErroDeRota(403, "codigo_recusado") from None
    except ErroTemporario:
        raise ErroDeRota(503, "limite_de_leituras") from None
    busca = str(params.get("busca") or "")
    saida = []
    for registro, d in historico_equipe.filtrar(registros, busca=busca, acao=acao):
        saida.append({"id": str(registro.get("id", "")), **d})
    return {"registros": saida}


# ------------------------------------------------------------------ Placar (leitura)
def placar(params: dict) -> dict:
    desde, ate = str(params.get("desde") or ""), str(params.get("ate") or "")
    if not (_DATA_ISO.match(desde) and _DATA_ISO.match(ate)) or desde > ate:
        raise ErroDeRota(400, "periodo_invalido")
    cliente = _fonte("criar_cliente")()
    if cliente is None:
        raise ErroDeRota(409, "equipe_nao_conectada")
    try:
        linhas = cliente.placar_ler(desde, ate)
    except SemPermissaoLeitura:
        raise ErroDeRota(403, "codigo_recusado") from None
    except ErroTemporario:
        raise ErroDeRota(503, "limite_de_leituras") from None
    return {"desde": desde, "ate": ate, "linhas": [l for l in linhas if isinstance(l, dict)]}


ROTAS_LER = {"reports_gc": reports_gc, "limpezas_dias": limpezas_dias, "equipe": equipe, "placar": placar}
ROTAS_AGIR = {}      # nada de ação real nesta seção (o placar só é lido; registrar e corrigir ficam fora)
