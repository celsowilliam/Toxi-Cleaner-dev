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


# Grupos do gráfico: (chave, rótulo, motivos que entram no grupo).
GRUPOS = [
    ("aprovados", "Aprovados", ["Válido"]),
    ("smurf", "Smurf", ["Smurf"]),
    ("sem_prova", "Sem prova", ["Sem provas"]),
    ("hack", "Hack", ["Hack", "Hack/Smurf"]),
    ("link", "Link inválido ou sem acesso", ["Link inválido", "Link sem acesso"]),
    ("outros", "Outros", ["Duplicado", "Inválido", "Revisão manual", "Cancelado"]),
]


def _grupo_do_motivo(motivo):
    for chave, _rotulo, motivos in GRUPOS:
        if motivo in motivos:
            return chave
    return "outros"


def serie_diaria(config, dias=30):
    """Lista de (data 'YYYY-MM-DD', {grupo: quantidade}) dos últimos `dias` dias, do mais antigo ao mais recente."""
    from datetime import timedelta

    hoje = datetime.now().date()
    datas = [(hoje - timedelta(days=i)).strftime("%Y-%m-%d") for i in range(dias - 1, -1, -1)]
    serie = {d: {g[0]: 0 for g in GRUPOS} for d in datas}
    for r in ler_registros(config):
        dia = r.get("timestamp", "")[:10]
        if dia in serie:
            serie[dia][_grupo_do_motivo(r.get("resultado", ""))] += 1
    return [(d, serie[d]) for d in datas]


# Períodos do dashboard: (chave, rótulo do botão).
PERIODOS = [
    ("dia", "Dia"),
    ("semana", "Semana"),
    ("mes", "Mês"),
    ("trimestre", "Últimos 3 meses"),
    ("ano", "Ano"),
]


def serie_periodo(config, periodo="mes"):
    """Lista de (rótulo, {grupo: quantidade}) para o período escolhido, do mais antigo ao mais recente."""
    from datetime import timedelta

    hoje = datetime.now().date()
    if periodo == "dia":
        chaves = [f"{h:02d}" for h in range(24)]
        rotulos = [f"{h:02d}h" for h in range(24)]
        hoje_txt = hoje.strftime("%Y-%m-%d")

        def chave(ts):
            return ts[11:13] if ts[:10] == hoje_txt else None
    elif periodo in ("semana", "mes"):
        dias = [hoje - timedelta(days=i) for i in range(6 if periodo == "semana" else 29, -1, -1)]
        chaves = [d.strftime("%Y-%m-%d") for d in dias]
        rotulos = [d.strftime("%d/%m") for d in dias]

        def chave(ts):
            return ts[:10]
    elif periodo == "trimestre":
        inicio = hoje - timedelta(days=89)
        chaves = list(range(13))
        rotulos = [(inicio + timedelta(days=7 * i)).strftime("%d/%m") for i in range(13)]

        def chave(ts):
            try:
                delta = (datetime.strptime(ts[:10], "%Y-%m-%d").date() - inicio).days
            except ValueError:
                return None
            return delta // 7 if 0 <= delta < 91 else None
    else:  # ano: últimos 12 meses do calendário
        meses = []
        ano, mes = hoje.year, hoje.month
        for _ in range(12):
            meses.append((ano, mes))
            mes -= 1
            if mes == 0:
                mes, ano = 12, ano - 1
        meses.reverse()
        chaves = [f"{a:04d}-{m:02d}" for a, m in meses]
        rotulos = [f"{m:02d}/{str(a)[2:]}" for a, m in meses]

        def chave(ts):
            return ts[:7]

    serie = {c: {g[0]: 0 for g in GRUPOS} for c in chaves}
    for r in ler_registros(config):
        c = chave(r.get("timestamp", ""))
        if c in serie:
            serie[c][_grupo_do_motivo(r.get("resultado", ""))] += 1
    return [(rot, serie[c]) for c, rot in zip(chaves, rotulos)]
