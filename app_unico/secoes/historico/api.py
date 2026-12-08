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
import json
import logging
import os
import re
from typing import Any, Callable, Dict, Optional

from app_unico.contrato import ErroDeRota
from modulos.toxi.bot import arquivo_reports, estatisticas
from toxigarga_core.history.equipe import LimiteExcedido
from toxigarga_core.history.leitura import SemPermissaoLeitura

log = logging.getLogger("app_unico.historico")

_DATA_BR = re.compile(r"^\d{2}/\d{2}/\d{4}$")
_DATA_ISO = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_PERIODOS = {p for p, _ in estatisticas.PERIODOS}
_ACOES = {"todos", "ban", "cartao", "observacao", "alerta"}
_MODULOS = {"todos", "garga", "toxi"}      # os mesmos da RPC ler_historico (migration 0003)

_fontes: Dict[str, Optional[Callable[..., Any]]] = {
    "base_gc": None,          # () -> estatisticas.Base
    "itens_gc": None,         # () -> lista de itens de reports_salvos (limpezas)
    "criar_leitor": None,     # () -> LeitorHistorico ou None (sem conexão com a equipe)
    "criar_cliente": None,    # () -> ClienteEquipe ou None (para o placar)
}


# ------------------------------------------------------------------ fontes reais (só leitura, dados locais do ToxiBot)
# Estes dois carregam o app antigo inteiro (flet, selenium, IA): cerca de 1 s. Entram no primeiro uso (ou no aquecimento
# em segundo plano do `__main__`), nunca antes de a janela aparecer.
def _equipe():
    from modulos.garga import historico_equipe
    return historico_equipe


def _limpezas():
    from modulos.toxi import limpezas_por_dia
    return limpezas_por_dia


def aquecer() -> None:
    try:
        _equipe()
        _limpezas()
    except Exception:                       # a tela que precisar mostra o erro dela
        pass


def _config_local():
    """config.json local (sem a busca na nuvem do Clássico, que espera a rede). Sem ele: 503 config_indisponivel."""
    from modulos.toxi.caminhos import recurso
    try:
        with open(recurso("config.json"), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        raise ErroDeRota(503, "config_indisponivel") from None


def _csv_lido(cfg):
    """CSV de histórico que existe e abre. Ausente ou ilegível = não lido (503), nunca lista vazia. Não cria o arquivo:
    `estatisticas.carregar` criaria (storage.garantir_arquivo), então a checagem vem antes."""
    from modulos.toxi import caminhos
    caminho = os.path.join(caminhos.raiz_dados(), cfg["arquivo_log_csv"])
    if not os.path.isfile(caminho):
        raise ErroDeRota(503, "nao_consegui_ler")
    try:
        with open(caminho, "rb"):
            pass
    except OSError:
        raise ErroDeRota(503, "nao_consegui_ler") from None
    return estatisticas.carregar(cfg)


def _base_gc_real():
    return _csv_lido(_config_local())


def _itens_gc_real():
    from modulos.toxi import caminhos
    cfg = _config_local()
    base = _csv_lido(cfg)
    csv_path = os.path.join(caminhos.raiz_dados(), cfg["arquivo_log_csv"])
    arquivo = os.path.join(os.path.dirname(csv_path), arquivo_reports.NOME_ARQUIVO)
    arquivados = {}
    if os.path.isfile(arquivo):                           # ausente = nenhum report arquivado (válido)
        try:
            with open(arquivo, "rb"):
                pass
        except OSError:
            raise ErroDeRota(503, "nao_consegui_ler") from None
        arquivados = arquivo_reports.carregar(cfg)
    return arquivo_reports.combinar(base.unicos, arquivados)


def _lido(fonte, nome):
    """Resultado de uma fonte, ou 503 `nao_consegui_ler` se ela falhou ou não devolveu nada. Vazio de verdade (lista ou
    Base sem reports) passa como está: o zero só aparece quando a leitura deu certo."""
    try:
        dado = fonte()
    except ErroDeRota:
        raise
    except Exception as e:                                # E2: só o tipo
        log.warning("leitura de %s falhou (%s)", nome, type(e).__name__)
        raise ErroDeRota(503, "nao_consegui_ler") from None
    if dado is None:
        raise ErroDeRota(503, "nao_consegui_ler")
    return dado


def _criar_leitor_real():
    try:
        from modulos.garga import historico_equipe
        return historico_equipe._criar_leitor_padrao()      # None se o PC não está conectado à equipe
    except Exception as e:
        log.warning("leitura da equipe indisponível (%s)", type(e).__name__)
        return None


def _criar_cliente_real():
    try:
        from toxigarga_core.history import conexao
        return conexao.cliente_equipe()                      # None se não conectado
    except Exception as e:
        log.warning("placar da equipe indisponível (%s)", type(e).__name__)
        return None


_REAIS: Dict[str, Callable[..., Any]] = {
    "base_gc": _base_gc_real, "itens_gc": _itens_gc_real,
    "criar_leitor": _criar_leitor_real, "criar_cliente": _criar_cliente_real,
}


def definir_fontes(**fontes: Callable[..., Any]) -> None:
    """Liga as fontes reais (no servidor) ou falsas (nos testes). Chaves desconhecidas são recusadas."""
    for chave, valor in fontes.items():
        if chave not in _fontes:
            raise ValueError("fonte desconhecida")
        _fontes[chave] = valor


def _fonte(nome: str) -> Callable[..., Any]:
    fn = _fontes.get(nome) or _REAIS.get(nome)     # sem fonte injetada, usa a real (dados locais)
    if fn is None:
        raise ErroDeRota(503, "fonte_indisponivel")
    return fn


# ------------------------------------------------------------------ Reports GC (contagens)
def reports_gc(params: dict) -> dict:
    periodo = str(params.get("periodo") or "mes")
    if periodo not in _PERIODOS:
        raise ErroDeRota(400, "periodo_invalido")
    grupos = [g for g, _r, _d in estatisticas.GRUPOS]
    base = _lido(_fonte("base_gc"), "base_gc")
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
    itens = _lido(_fonte("itens_gc"), "itens_gc")
    data = params.get("data")
    if data is None:
        return {"dias": [{"data": d, "quantidade": n} for d, n in _limpezas().dias(itens)]}
    if not isinstance(data, str) or not _DATA_BR.match(data):
        raise ErroDeRota(400, "data_invalida")
    saida = []
    for item in _limpezas().do_dia(itens, data):
        status, motivo = _limpezas().status_do_item(item)
        saida.append({"id": str(item.get("id", "")), "data_report": data, "status": status, "motivo": motivo})
    return {"data": data, "reports": saida}


def _ler_nuvem(chamar: Callable[[], Any]) -> Any:
    """Toda falha da leitura na nuvem vira 503 com código certo. Sem rede, timeout, 5xx ou resposta estranha é
    `nao_consegui_ler`; só o limite de leituras do servidor é `limite_de_leituras`; código recusado é 403.
    Só o tipo do erro é logado (nada de URL, chave, código nem texto da resposta)."""
    try:
        return chamar()
    except SemPermissaoLeitura:
        raise ErroDeRota(403, "codigo_recusado") from None
    except LimiteExcedido:
        raise ErroDeRota(503, "limite_de_leituras") from None
    except Exception as e:                                # E2: sem rede, timeout, HTTP, resposta quebrada...
        log.warning("leitura da nuvem falhou (%s)", type(e).__name__)
        raise ErroDeRota(503, "nao_consegui_ler") from None


# ------------------------------------------------------------------ Equipe (leitura)
def equipe(params: dict) -> dict:
    """Histórico da equipe. `modulo`: "todos" (padrão), "garga" (punições do Garga) ou "toxi". Filtro feito na nuvem."""
    acao = str(params.get("acao") or "todos")
    if acao not in _ACOES:
        raise ErroDeRota(400, "acao_invalida")
    modulo = str(params.get("modulo") or "todos")
    if modulo not in _MODULOS:
        raise ErroDeRota(400, "modulo_invalido")
    try:
        limite = int(params.get("limite", 300))
    except (TypeError, ValueError):
        raise ErroDeRota(400, "limite_invalido") from None
    if not 1 <= limite <= 1000:
        raise ErroDeRota(400, "limite_invalido")
    leitor = _fonte("criar_leitor")()
    if leitor is None:
        raise ErroDeRota(409, "equipe_nao_conectada")
    registros = _ler_nuvem(lambda: leitor.listar(limite=limite, modulo=None if modulo == "todos" else modulo))
    busca = str(params.get("busca") or "")
    saida = []
    for registro, d in _equipe().filtrar(registros, busca=busca, acao=acao):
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
    linhas = _ler_nuvem(lambda: cliente.placar_ler(desde, ate))
    return {"desde": desde, "ate": ate, "linhas": [l for l in linhas if isinstance(l, dict)]}


ROTAS_LER = {"reports_gc": reports_gc, "limpezas_dias": limpezas_dias, "equipe": equipe, "placar": placar}
ROTAS_AGIR = {}      # nada de ação real nesta seção (o placar só é lido; registrar e corrigir ficam fora)
