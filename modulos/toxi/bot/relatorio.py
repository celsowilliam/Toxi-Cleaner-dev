"""
Contagem das invalidações a partir do histórico (logs/processed_reports.csv).

Cada linha do CSV tem o motivo final em "resultado" (ver CATEGORIAS abaixo).
"""
import csv
from datetime import datetime

from modulos.toxi.bot import storage

# Motivos na ordem em que aparecem no painel de estatísticas.
CATEGORIAS = [
    "Hack",
    "Smurf",
    "Hack/Smurf",
    "Sem provas",
    "Link inválido",
    "Link sem acesso",
    "Duplicado",
    "Inválido",
    "Válido",
    "Revisão manual",
    "Cancelado",
]


def ler_registros(config):
    path = storage.garantir_arquivo(config)
    with open(path, "r", newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def resumo(config, hoje_only=True, staff=None):
    """Devolve (total, contagem_por_motivo). Por padrão só conta os registros de hoje."""
    hoje = datetime.now().strftime("%Y-%m-%d")
    contagem = {}
    total = 0
    for r in ler_registros(config):
        if hoje_only and not r.get("timestamp", "").startswith(hoje):
            continue
        if staff and r.get("staff") != staff:
            continue
        motivo = r.get("resultado", "")
        contagem[motivo] = contagem.get(motivo, 0) + 1
        total += 1
    return total, contagem


# O gráfico (grupos, períodos e séries) passou para bot/estatisticas.py, que conta cada REPORT uma vez.
# Estes nomes continuam aqui só por compatibilidade.
from modulos.toxi.bot import estatisticas as _est

GRUPOS = _est.GRUPOS
PERIODOS = _est.PERIODOS


def serie_periodo(config, periodo="mes"):
    """[(rótulo, {grupo: quantidade})] do período, sem duplicar reports repetidos entre rodadas."""
    return _est.serie_periodo(_est.carregar(config).unicos, periodo)
